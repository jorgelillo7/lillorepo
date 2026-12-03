/**
 * The ledger's Gemini rows against what Google counted: its usage meter (Cloud
 * Monitoring, per model and UTC day) and, when the billing account exports to
 * BigQuery, the bill (per model and month). Both are read with the owner's
 * `gcloud` login and change nothing.
 *
 * The Gemini key is shared with other repositories, so the check is made per
 * model and day: usage on a day the ledger has nothing for that model is
 * reported as other users of the key and is not a failure.
 */

import { execFileSync } from "node:child_process";
import { geminiPrice, type LedgerRow, type Prices, roundUsd, type Tokens, tokensUsd } from "./ledger.ts";

/** The Google Cloud project of the paid Gemini key (`be_water`'s OPERATIONS, "Two Gemini keys"). */
export const GEMINI_PROJECT = "gen-lang-client-0059905191";
/** The dataset OPERATIONS tells the owner to export the bill to, as `bq` names it. */
export const EXPORT_DATASET = "be-water-app:billing_export";
/** A day's cost may differ from the meter's by this share or this many US$, whichever is more: rounding only. */
export const DAY_TOLERANCE = { share: 0.01, usd: 0.01 };
/** A month's cost may differ from the bill's by this share or this many US$, whichever is more: the bill is in EUR, converted at the day's rate. */
export const MONTH_TOLERANCE = { share: 0.02, usd: 0.05 };

/** What Google's meter counted for one model on one UTC day. */
export interface MeterDay extends Tokens {
  model: string;
  day: string;
  requests: number;
}

interface Sum extends Tokens {
  calls: number;
  usd: number;
}

const within = (a: number, b: number, tolerance: { share: number; usd: number }) => Math.abs(a - b) <= Math.max(tolerance.usd, tolerance.share * Math.max(a, b));
const money = (usd: number) => `US$${usd.toFixed(2)}`;

/** The ledger's Gemini rows summed by `model|day` (UTC), or by `model|month` with `length` 7. */
export function ledgerSums(rows: LedgerRow[], length = 10): Map<string, Sum> {
  const sums = new Map<string, Sum>();
  for (const row of rows.filter((r) => r.provider === "google")) {
    const key = `${row.model}|${row.time.slice(0, length)}`;
    const sum = sums.get(key) ?? { calls: 0, usd: 0, input: 0, outputImage: 0, outputText: 0 };
    sum.calls += row.calls ?? 1;
    sum.usd += row.usd;
    sum.input += row.input.tokens ?? 0;
    sum.outputImage += row.output.imageTokens ?? 0;
    sum.outputText += row.output.textTokens ?? 0;
    sums.set(key, sum);
  }
  return sums;
}

/** A meter day at the table's prices; null for a model the table does not price. */
export function meterUsd(prices: Prices, day: MeterDay): number | null {
  return prices[day.model]?.provider === "google" ? tokensUsd(geminiPrice(prices, day.model), day) : null;
}

export interface Reconciled {
  /** One line per thing compared. */
  lines: string[];
  /** What does not agree; empty when the ledger reconciles. */
  problems: string[];
  /** Usage of the key the ledger holds nothing for. */
  others: string[];
}

/** The ledger against the meter, per model and UTC day. */
export function reconcileMeter(rows: LedgerRow[], meter: MeterDay[], prices: Prices): Reconciled {
  const result: Reconciled = { lines: [], problems: [], others: [] };
  const sums = ledgerSums(rows);
  const metered = new Map(meter.map((day) => [`${day.model}|${day.day}`, day]));
  for (const [key, sum] of [...sums].sort()) {
    const [model, day] = key.split("|");
    const google = metered.get(key);
    if (!google) {
      result.problems.push(`${day} ${model}: the ledger holds ${sum.calls} call(s), Google's meter none.`);
      continue;
    }
    const counted = meterUsd(prices, google)!;
    result.lines.push(
      `${day} ${model}: ledger ${sum.calls} call(s), ${sum.outputImage} image tokens, ${money(sum.usd)}; meter ${google.requests} request(s), ${google.outputImage} image tokens, ${money(counted)}`,
    );
    if (sum.calls > google.requests) result.problems.push(`${day} ${model}: the ledger holds ${sum.calls} call(s), the meter ${google.requests} request(s).`);
    if (sum.outputImage !== google.outputImage) {
      result.problems.push(
        `${day} ${model}: ${sum.outputImage} image tokens in the ledger, ${google.outputImage} on the meter — a call was not logged, or another user of the key painted with this model that day.`,
      );
    } else if (!within(sum.usd, counted, DAY_TOLERANCE)) {
      result.problems.push(`${day} ${model}: ${money(sum.usd)} in the ledger, ${money(counted)} on the meter at the table's prices.`);
    }
  }
  for (const day of meter.filter((d) => d.requests && !sums.has(`${d.model}|${d.day}`)).sort((a, b) => `${a.day}${a.model}`.localeCompare(`${b.day}${b.model}`))) {
    const usd = meterUsd(prices, day);
    result.others.push(`${day.day} ${day.model}: ${day.requests} request(s), ${usd === null ? "no price in prices.json" : money(usd)}`);
  }
  return result;
}

/** One SKU of the Gemini API in one month of the bill, before credits, in US$. */
export interface BillLine {
  month: string;
  sku: string;
  usd: number;
}

/**
 * The ledger against the bill, per model and month. What the meter counted on
 * days the ledger has nothing for is other users' spend, and is added to the
 * ledger's before comparing; a month the export does not hold is said so.
 */
export function reconcileBill(rows: LedgerRow[], bill: BillLine[], meter: MeterDay[], prices: Prices): Reconciled {
  const result: Reconciled = { lines: [], problems: [], others: [] };
  const models = Object.keys(prices).filter((model) => prices[model].provider === "google");
  const modelOf = (sku: string) => models.find((model) => sku.includes(geminiPrice(prices, model).sku));
  const billed = new Map<string, number>();
  const months = new Set<string>();
  for (const line of bill) {
    months.add(line.month);
    const model = modelOf(line.sku);
    if (model) billed.set(`${model}|${line.month}`, (billed.get(`${model}|${line.month}`) ?? 0) + line.usd);
    else result.others.push(`${line.month} ${line.sku}: ${money(line.usd)} billed`);
  }
  const days = ledgerSums(rows);
  const others = new Map<string, number>();
  for (const day of meter.filter((d) => !days.has(`${d.model}|${d.day}`))) {
    const key = `${day.model}|${day.day.slice(0, 7)}`;
    others.set(key, (others.get(key) ?? 0) + (meterUsd(prices, day) ?? 0));
  }
  const ours = ledgerSums(rows, 7);
  for (const key of [...new Set([...ours.keys(), ...billed.keys()])].sort()) {
    const [model, month] = key.split("|");
    if (!months.has(month)) {
      result.lines.push(`${month} ${model}: ${money(ours.get(key)!.usd)} in the ledger; the export holds nothing for this month, so it is not reconciled.`);
      continue;
    }
    const ledger = ours.get(key)?.usd ?? 0;
    const other = roundUsd(others.get(key) ?? 0);
    const invoice = billed.get(key) ?? 0;
    result.lines.push(`${month} ${model}: ledger ${money(ledger)} + other users ${money(other)} = ${money(ledger + other)}; billed ${money(invoice)}`);
    if (other) result.others.push(`${month} ${model}: ${money(other)} on the meter, on days the ledger has nothing`);
    if (!within(ledger + other, invoice, MONTH_TOLERANCE)) {
      result.problems.push(`${month} ${model}: ${money(ledger + other)} accounted for, ${money(invoice)} billed.`);
    }
  }
  return result;
}

const METRICS = {
  requests: "generativelanguage.googleapis.com/quota/generate_requests_per_model/usage",
  input: "generativelanguage.googleapis.com/quota/generate_content_paid_tier_input_token_count/usage",
  output: "generativelanguage.googleapis.com/generate_content_usage_output_token_count",
};
/** The input-token meter is kept once per quota limit; this is the project-wide one. */
const INPUT_LIMIT = "GenerateContentPaidTierInputTokensPerModelPerMinute";

interface Series {
  metric: { labels: Record<string, string> };
  points: { interval: { startTime: string }; value: { int64Value?: string } }[];
}

/** The meter's time series as days; `series` maps each of METRICS' names to what the API returned for it. */
export function meterDays(series: Record<keyof typeof METRICS, Series[]>): MeterDay[] {
  const days = new Map<string, MeterDay>();
  const add = (list: Series[], keep: (labels: Record<string, string>) => boolean, field: (labels: Record<string, string>) => keyof Tokens | "requests") => {
    for (const one of list.filter((s) => s.metric.labels.model && keep(s.metric.labels))) {
      for (const point of one.points) {
        const day = point.interval.startTime.slice(0, 10);
        const key = `${one.metric.labels.model}|${day}`;
        const sum = days.get(key) ?? { model: one.metric.labels.model, day, requests: 0, input: 0, outputImage: 0, outputText: 0 };
        sum[field(one.metric.labels)] += Number(point.value.int64Value ?? 0);
        days.set(key, sum);
      }
    }
  };
  add(series.requests, () => true, () => "requests");
  add(series.input, (labels) => labels.limit_name === INPUT_LIMIT, () => "input");
  add(series.output, (labels) => !!labels.output_modality, (labels) => (labels.output_modality === "image" ? "outputImage" : "outputText"));
  return [...days.values()].filter((day) => day.requests || day.input || day.outputImage || day.outputText);
}

const gcloud = (...args: string[]) => execFileSync("gcloud", args, { encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] }).trim();

/**
 * Google's meter for the Gemini project from `from` (a UTC day) to now. The
 * project has no Monitoring API of its own, so the call is counted against
 * `quotaProject`, which has.
 */
export async function fetchMeter(from: string, quotaProject = process.env.IF_METER_QUOTA_PROJECT ?? "be-water-app"): Promise<MeterDay[]> {
  const token = gcloud("auth", "print-access-token");
  // The day-long sums are aligned to the interval's end: ending at the next UTC midnight makes them UTC days.
  const end = `${new Date(Date.now() + 86_400_000).toISOString().slice(0, 10)}T00:00:00Z`;
  const read = async (metric: string): Promise<Series[]> => {
    const query = new URLSearchParams({
      filter: `metric.type="${metric}"`,
      "interval.startTime": `${from}T00:00:00Z`,
      "interval.endTime": end,
      "aggregation.alignmentPeriod": "86400s",
      "aggregation.perSeriesAligner": "ALIGN_SUM",
    });
    const res = await fetch(`https://monitoring.googleapis.com/v3/projects/${GEMINI_PROJECT}/timeSeries?${query}`, {
      headers: { Authorization: `Bearer ${token}`, "x-goog-user-project": quotaProject },
    });
    const data = (await res.json()) as { timeSeries?: Series[]; error?: { message?: string } };
    if (!res.ok) throw new Error(`Cloud Monitoring answered ${res.status}: ${data.error?.message}`);
    return data.timeSeries ?? [];
  };
  return meterDays({ requests: await read(METRICS.requests), input: await read(METRICS.input), output: await read(METRICS.output) });
}

/** The billing export's table as `project.dataset.table`: IF_BILLING_EXPORT, else the one in EXPORT_DATASET; null when there is none. */
export function findExport(env: Record<string, string | undefined> = process.env): string | null {
  if (env.IF_BILLING_EXPORT) return env.IF_BILLING_EXPORT;
  try {
    const tables = JSON.parse(execFileSync("bq", ["ls", "--format=json", EXPORT_DATASET], { encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] }) || "[]") as {
      tableReference: { projectId: string; datasetId: string; tableId: string };
    }[];
    const table = tables.map((t) => t.tableReference).find((t) => t.tableId.startsWith("gcp_billing_export_v1_"));
    return table ? `${table.projectId}.${table.datasetId}.${table.tableId}` : null;
  } catch {
    return null;
  }
}

/** The Gemini API's cost in the export, per month of use and SKU, before credits, converted to US$ at the export's own rate. */
export function billQuery(table: string): string {
  if (!/^[\w-]+\.\w+\.\w+$/.test(table)) throw new Error(`"${table}" is not a table: project.dataset.table.`);
  return [
    "SELECT FORMAT_TIMESTAMP('%Y-%m', usage_start_time) AS month, sku.description AS sku,",
    "  SUM(cost / currency_conversion_rate) AS usd",
    `FROM \`${table}\``,
    `WHERE project.id = '${GEMINI_PROJECT}' AND service.description = 'Gemini API'`,
    "GROUP BY month, sku HAVING usd > 0 ORDER BY month, sku",
  ].join("\n");
}

export function fetchBill(table: string): BillLine[] {
  const out = execFileSync("bq", ["query", "--use_legacy_sql=false", "--format=json", "--max_rows=10000", `--project_id=${table.split(".")[0]}`, billQuery(table)], {
    encoding: "utf8",
    stdio: ["ignore", "pipe", "pipe"],
  });
  return (JSON.parse(out || "[]") as { month: string; sku: string; usd: string }[]).map((line) => ({ ...line, usd: Number(line.usd) }));
}

export const NO_EXPORT = `No Cloud Billing export to BigQuery was found (${EXPORT_DATASET}, or IF_BILLING_EXPORT), so the ledger is NOT reconciled against the bill.
The owner enables it once, in the console: OPERATIONS.md, "Costs" → "Reconciling with the bill". A new export reaches back to the first day of the month before it was enabled, and no further.`;
