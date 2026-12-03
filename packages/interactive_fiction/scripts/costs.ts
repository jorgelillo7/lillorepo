/**
 * What each story and chapter has cost in paid APIs, from the cost ledger
 * (`scripts/ledger.ts`).
 *
 *   npm run costs [-- --story S] [--chapter NN] [--month YYYY-MM]
 *   npm run costs -- --reconcile     the Gemini rows against Google's meter and the bill
 *   npm run costs -- --import        the ledgers kept before this one, once (`--dry-run` to look first)
 *
 * Totals are by story, chapter and provider, with what was measured, what
 * was taken from Google's meter and what was estimated in separate columns.
 * `--reconcile` exits 1 when the ledger and Google disagree.
 */

import { join } from "node:path";
import { type Basis, type LedgerRow, appendRows, ledgerPath, readLedger, readPrices } from "./ledger.ts";
import { fetchBill, fetchMeter, findExport, HISTORY_PROJECT, NO_EXPORT, projectOf, type Reconciled, reconcileBill, reconcileMeter } from "./costs-reconcile.ts";
import { HISTORY_FROM, historyRows, newRows } from "./costs-import.ts";
import { STORIES_DIR } from "./series.ts";
import { worldsDir } from "./worlds.ts";

export interface Filters {
  story?: string;
  chapter?: string;
  /** A UTC month, `YYYY-MM`. */
  month?: string;
}

export function select(rows: LedgerRow[], filters: Filters): LedgerRow[] {
  return rows.filter(
    (row) =>
      (!filters.story || row.story === filters.story) &&
      (!filters.chapter || row.chapter === filters.chapter.padStart(2, "0")) &&
      (!filters.month || row.time.startsWith(filters.month)),
  );
}

export interface Total {
  story: string;
  chapter: string | null;
  provider: string;
  calls: number;
  measured: number;
  metered: number;
  estimated: number;
}

const BASES: Basis[] = ["measured", "metered", "estimated"];

/** The rows summed by story, chapter and provider, in that order. */
export function totals(rows: LedgerRow[]): Total[] {
  const sums = new Map<string, Total>();
  for (const row of rows) {
    const key = [row.story, row.chapter ?? "", row.provider].join("|");
    const total = sums.get(key) ?? { story: row.story, chapter: row.chapter, provider: row.provider, calls: 0, measured: 0, metered: 0, estimated: 0 };
    total.calls += row.calls ?? 1;
    total[row.basis] += row.usd;
    sums.set(key, total);
  }
  return [...sums.entries()].sort(([a], [b]) => a.localeCompare(b)).map(([, total]) => total);
}

/** The totals as a table: a line per story, chapter and provider, a line per chapter, and the whole. */
export function report(rows: LedgerRow[]): string {
  if (!rows.length) return "No paid call in the ledger for that.";
  const lines = totals(rows);
  const usd = (n: number) => (n ? n.toFixed(2) : "—");
  const cells = (label: string[], of: Total[]) => {
    const sum = (field: "calls" | Basis) => of.reduce((all, t) => all + t[field], 0);
    return [...label, String(sum("calls")), ...BASES.map((basis) => usd(sum(basis))), usd(BASES.reduce((all, basis) => all + sum(basis), 0))];
  };
  const table: string[][] = [["story", "chapter", "provider", "calls", ...BASES, "total US$"]];
  const chapters = [...new Set(lines.map((t) => `${t.story}|${t.chapter ?? ""}`))];
  for (const chapter of chapters) {
    const of = lines.filter((t) => `${t.story}|${t.chapter ?? ""}` === chapter);
    for (const t of of) table.push(cells([t.story, t.chapter ?? "—", t.provider], [t]));
    if (of.length > 1) table.push(cells([of[0].story, of[0].chapter ?? "—", "all"], of));
  }
  table.push(cells(["total", "", ""], lines));
  const widths = table[0].map((_, i) => Math.max(...table.map((line) => line[i].length)));
  return table.map((line) => line.map((cell, i) => (i < 3 ? cell.padEnd(widths[i]) : cell.padStart(widths[i]))).join("  ").trimEnd()).join("\n");
}

function printed(title: string, result: Reconciled): boolean {
  console.log(`\n${title}`);
  for (const line of result.lines) console.log(`  ${line}`);
  if (result.others.length) console.log(`  Other users of the key (not in this ledger, not a failure):\n${result.others.map((line) => `    ${line}`).join("\n")}`);
  for (const problem of result.problems) console.log(`  ✗ ${problem}`);
  if (!result.problems.length) console.log("  ✓ agrees");
  return !result.problems.length;
}

async function reconcile(rows: LedgerRow[]): Promise<number> {
  const gemini = rows.filter((row) => row.provider === "google");
  if (!gemini.length) {
    console.log("No Gemini call in the ledger for that: nothing to reconcile.");
    return 0;
  }
  const prices = readPrices();
  const projects = [...new Set(gemini.map(projectOf))].sort();
  const table = findExport();
  const bill = table ? fetchBill(table, projects) : null;
  let agrees = true;
  for (const project of projects) {
    const rows = gemini.filter((row) => projectOf(row) === project);
    const months = new Set(rows.map((row) => row.time.slice(0, 7)));
    const meter = (await fetchMeter(project, `${[...months].sort()[0]}-01`)).filter((day) => months.has(day.day.slice(0, 7)));
    agrees = printed(`${project} against Google's usage meter (per model and UTC day; it counts calls and tokens, it is not the bill):`, reconcileMeter(rows, meter, prices)) && agrees;
    if (bill) {
      const lines = bill.filter((line) => line.project === project);
      agrees = printed(`${project} against the bill (per model and month, before credits, in US$):`, reconcileBill(rows, lines, meter, prices)) && agrees;
    }
  }
  if (!bill) console.log(`\n${NO_EXPORT}`);
  if (rows.some((row) => row.provider === "worldlabs")) console.log("\nWorld Labs has no record to read past spend from: its rows are not reconciled.");
  return agrees ? 0 : 1;
}

async function main(): Promise<number> {
  const args = process.argv.slice(2);
  const option = (name: string) => (args.includes(name) ? args[args.indexOf(name) + 1] : undefined);
  const path = ledgerPath();
  if (args.includes("--import")) {
    const ledger = readLedger(path);
    const rows = newRows(ledger, historyRows(worldsDir()!, join(STORIES_DIR, "samantha"), readPrices(), await fetchMeter(HISTORY_PROJECT, HISTORY_FROM), ledger));
    console.log(report(rows));
    if (args.includes("--dry-run")) console.log(`\n${rows.length} row(s) would be added to ${path}.`);
    else {
      appendRows(rows, path);
      console.log(`\n${rows.length} row(s) added to ${path}.`);
    }
    return 0;
  }
  const ledger = readLedger(path);
  console.log(report(select(ledger, { story: option("--story"), chapter: option("--chapter"), month: option("--month") })));
  // The bill and the meter know no story or chapter: every row of the month is reconciled.
  return args.includes("--reconcile") ? reconcile(select(ledger, { month: option("--month") })) : 0;
}

if (import.meta.url === `file://${process.argv[1]}`) process.exit(await main());
