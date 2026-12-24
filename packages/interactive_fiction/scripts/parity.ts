/**
 * Compares the reader with real Harlowe, passage by passage: every distinct
 * page the explorer reaches is rendered by this reader and by the Harlowe
 * engine of a Twine build, in headless Chrome, and the visible text is
 * compared line by line — line breaks included, which a word-by-word check
 * misses. Fails on any difference.
 *
 *   npm run parity -- [series] [--harlowe <a Twine HTML build>] [--drafts] [--max N]
 *   npm run parity -- <series> --chapter NN [--code <a code of the previous chapter>] [--max N]
 *
 * `--chapter` compares the first pages of that chapter alone, draft or not, entered with one code:
 * a first look in a minute, not the gate.
 *
 * Any Harlowe 3 build works as the engine (the author's own `build/index.html`):
 * its story is replaced, for each page, by the chapter with a startup passage
 * that sets the page's state and starts on it. Without `--harlowe` the engine is
 * PARITY_HARLOWE, or the first `build/index.html` beside a chapter's sources;
 * without a series every series is compared. No engine, or nothing compared, fails.
 */

import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { explore, exploreSeries } from "../src/engine/explore.ts";
import { Runtime, VISITS, visitsOf, type Vars } from "../src/engine/runtime.ts";
import type { Story } from "../src/engine/source.ts";
import type { Value } from "../src/engine/values.ts";
import { sleep, withChrome, type Devtools } from "./chrome.ts";
import { loadSeries, seriesIds, type Series } from "./series.ts";

const CDP_PORT = 9398;
const SETUP = "__parity_setup";
/** How far `--chapter` explores: enough for its first pages. */
const FIRST_STATES = 20_000;

function arg(name: string): string | undefined {
  const i = process.argv.indexOf(name);
  return i === -1 ? undefined : process.argv[i + 1];
}

const escapeHtml = (s: string) =>
  s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;");

/** A Harlowe literal for a story value. */
export function harloweLiteral(v: Value): string {
  if (typeof v === "boolean" || typeof v === "number") return String(v);
  if (typeof v === "string") {
    if (!v.includes('"')) return `"${v}"`;
    if (!v.includes("'")) return `'${v}'`;
    throw new Error(`Cannot write a string with both quote kinds: ${v.slice(0, 40)}`);
  }
  if (Array.isArray(v)) return `(a:${v.map(harloweLiteral).join(",")})`;
  if (v.kind === "hook") return `[${v.src}]`;
  if (v.kind === "datamap") {
    return `(dm:${Object.entries(v.entries).flatMap(([k, x]) => [harloweLiteral(k), harloweLiteral(x)]).join(",")})`;
  }
  throw new Error(`Cannot write a ${v.kind} value as a literal.`);
}

/** The chapter as Twine story data that starts on `passage` with `vars` already set. */
function storyData(story: Story, open: string, passage: string, vars: Vars): string {
  const setup = `{${Object.entries(vars)
    .filter(([k]) => k !== VISITS)
    .map(([k, v]) => `(set:$${k} to ${harloweLiteral(v)})`)
    .join("")}}`;
  const passages = [
    ...story.passages.map((p) => ({ ...p, tags: p.tags.filter((t) => t !== "startup") })),
    { name: SETUP, tags: ["startup"], text: setup },
  ];
  const start = passages.findIndex((p) => p.name === passage) + 1;
  const head = open.replace(/startnode="\d+"/, `startnode="${start}"`);
  const body = passages
    .map((p, i) => `<tw-passagedata pid="${i + 1}" name="${escapeHtml(p.name)}" tags="${escapeHtml(p.tags.join(" "))}" position="0,0" size="100,100">${escapeHtml(p.text)}</tw-passagedata>`)
    .join("");
  return `${head}<style role="stylesheet" id="twine-user-stylesheet" type="text/twine-css"></style><script role="script" id="twine-user-script" type="text/twine-javascript"></script>${body}</tw-storydata>`;
}

/**
 * Visible text with one `\n` per line break; spaces collapsed, lines trimmed, and none kept beside
 * the edge of a `<div>` or a `<p>`, where a browser draws none. Runs in the page.
 */
const NORMALIZE = `(root) => {
  const out = [];
  const walk = (n) => {
    if (n.nodeType === 3) { out.push(n.textContent.replace(/\\n/g, " ")); return; }
    if (n.nodeType !== 1) return;
    const t = n.tagName;
    if (t === "TW-SIDEBAR" || t === "SCRIPT" || t === "STYLE") return;
    if (t === "BR" || t === "TW-CONSECUTIVE-BR") { out.push("\\n"); return; }
    const box = t === "DIV" || t === "P";
    if (box) out.push("\\u0001");
    for (const c of n.childNodes) walk(c);
    if (box) out.push("\\u0001");
  };
  walk(root);
  return out.join("").replace(/[ \\t\\u00a0\\r]+/g, " ").replace(/ ?\\u0001 ?/g, "").split("\\n").map((l) => l.trim()).join("\\n").trim();
}`;

async function harloweText(c: Devtools, file: string, n: number): Promise<string> {
  // Harlowe resumes the last session from storage on load; each page must start on its own.
  await c.ev(`try { sessionStorage.clear(); localStorage.clear(); } catch {} true`);
  await c.send("Page.navigate", { url: `file://${file}?${n}` });
  let last = "";
  for (let i = 0; i < 40; i++) {
    await sleep(100);
    const now = await c.ev<string | null>(`(() => { const p = document.querySelector("tw-passage");
      const e = document.querySelector("tw-error"); if (e) return "HARLOWE ERROR: " + e.textContent;
      return p ? (${NORMALIZE})(p) : null; })()`);
    if (now !== null && now === last) return now;
    last = now ?? "";
  }
  return last;
}

function firstDifference(a: string, b: string): string {
  const la = a.split("\n");
  const lb = b.split("\n");
  const i = la.findIndex((l, n) => l !== lb[n]);
  const at = i === -1 ? la.length : i;
  const show = (lines: string[]) => lines.slice(Math.max(0, at - 1), at + 2).map((l) => `      | ${l.slice(0, 110)}`).join("\n");
  return `    line ${at + 1}\n    Harlowe:\n${show(la)}\n    reader:\n${show(lb)}`;
}

/**
 * A Twine build to borrow Harlowe from, for a series whose author compiles his chapters: the first
 * `build/index.html` beside a chapter's sources (`<chapter folder>/fuente` → `<chapter folder>/build`).
 */
export function harloweBuildFor(series: Pick<Series, "sourceDir" | "manifest">, exists: (path: string) => boolean = existsSync): string | undefined {
  for (const chapter of series.manifest.chapters) {
    for (const source of [chapter.source].flat()) {
      const build = join(series.sourceDir, dirname(source), "build/index.html");
      if (exists(build)) return build;
    }
  }
  return undefined;
}

async function main(): Promise<number> {
  const first = process.argv[2];
  const ids = first && !first.startsWith("--") ? [first] : seriesIds();
  if (!ids.length) {
    console.error("✗ no series to compare");
    return 1;
  }
  let status = 0;
  let compared = 0;
  for (const id of ids) {
    const series = loadSeries(id);
    const engine = arg("--harlowe") ?? process.env.PARITY_HARLOWE ?? harloweBuildFor(series);
    if (!engine) {
      console.error(`✗ ${id}: no Harlowe build to compare with — pass --harlowe <a Twine HTML build> or set PARITY_HARLOWE`);
      status = 1;
      continue;
    }
    const result = await compareSeries(series, engine);
    compared += result.pages;
    if (result.differences) status = 1;
  }
  if (!status && !compared) {
    console.error("✗ no page was compared");
    return 1;
  }
  return status;
}

async function compareSeries(series: Series, engine: string): Promise<{ pages: number; differences: number }> {
  const id = series.id;
  const max = Number(arg("--max") ?? 2000);
  const template = readFileSync(engine, "utf8");
  const a = template.indexOf("<tw-storydata");
  const b = template.indexOf("</tw-storydata>") + "</tw-storydata>".length;
  const open = /<tw-storydata[^>]*>/.exec(template.slice(a))![0];

  // One page per distinct (shown passage, rendered text): states that render alike are compared once.
  const pages = series.stories.map(() => new Map<string, { passage: string; vars: Vars; html: string }>());
  const gameOver = series.game.gameOver;
  const runtimes = series.stories.map((s) => new Runtime(s, { gameOver }));
  const revisits = series.stories.map(() => 0);
  const only = arg("--chapter");
  const chapters = series.manifest.chapters;
  const onVisit = (ch: number, passage: string, vars: Vars): void => {
    if (pages[ch].size >= max) return;
    try {
      const page = runtimes[ch].visit(structuredClone(vars), passage);
      // Harlowe starts each page on a passage never visited; it cannot be told one was.
      if (visitsOf(vars, passage) > 0 || visitsOf(vars, page.passage) > 0) {
        revisits[ch]++;
        return;
      }
      const key = `${page.passage}\u0000${page.html}`;
      if (!pages[ch].has(key)) pages[ch].set(key, { passage, vars, html: page.html });
    } catch {
      // Runtime errors are the explorer's report, not this one.
    }
  };
  if (only) {
    const ch = chapters.findIndex((c) => c.id === only);
    if (ch === -1) throw new Error(`${id} has no chapter ${only}`);
    const { carry } = series.manifest;
    const code = arg("--code");
    explore(series.stories[ch], { gameOver, maxStates: FIRST_STATES, onVisit: (p, v) => onVisit(ch, p, v), ...(carry && code ? { inputs: { [carry.to]: [code] } } : {}) });
  } else {
    const count = process.argv.includes("--drafts") ? undefined : Math.max(0, ...chapters.map((c, i) => (c.draft ? 0 : i + 1)));
    exploreSeries(series.stories, series.manifest.carry, onVisit, gameOver, count, { progress: (i, line) => console.error(`  chapter ${i + 1}, ${line}`) });
  }

  const dir = mkdtempSync(join(tmpdir(), "if-parity-"));
  const file = join(dir, "page.html");
  let differences = 0;
  let compared = 0;
  let n = 0;
  try {
    await withChrome(CDP_PORT, async (c) => {
      for (const [i, entry] of series.manifest.chapters.entries()) {
        if (only ? entry.id !== only : entry.draft && !process.argv.includes("--drafts")) continue;
        let same = 0;
        const diffs: string[] = [];
        for (const { passage, vars, html } of pages[i].values()) {
          writeFileSync(file, template.slice(0, a) + storyData(series.stories[i], open, passage, vars) + template.slice(b));
          const harlowe = await harloweText(c, file, n++);
          const ours = await c.ev<string>(`(() => { const d = document.createElement("div"); d.innerHTML = ${JSON.stringify(html)}; return (${NORMALIZE})(d); })()`);
          if (harlowe === ours) same++;
          else diffs.push(`  ✗ [${passage}]\n${firstDifference(harlowe, ours)}`);
        }
        differences += diffs.length;
        compared += pages[i].size;
        console.log(`${diffs.length ? "✗" : "✓"} ${id}/${entry.id}: ${same} of ${pages[i].size} pages render as in Harlowe`);
        if (revisits[i]) console.log(`  · ${revisits[i]} states on a passage visited before, not compared: Harlowe cannot start on one.`);
        for (const d of diffs.slice(0, 10)) console.log(d);
        if (diffs.length > 10) console.log(`  … and ${diffs.length - 10} more`);
      }
    });
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
  return { pages: compared, differences };
}

if (import.meta.url === `file://${process.argv[1]}`) process.exit(await main());
