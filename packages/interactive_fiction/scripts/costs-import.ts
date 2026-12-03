/**
 * The spend from before the cost ledger, as ledger rows: the room ledgers
 * `tools/worlds/own` kept beside its views, the chapter-3 pictures' CSV, the
 * Gemini calls of chapters 1–2 that nothing logged, and the World Labs worlds
 * of chapters 1–2. Every row names its `source`, so importing twice adds
 * nothing.
 *
 * Calls that kept no token counts take them from Google's usage meter for
 * their day (`metered`); what was never logged at all is `estimated`.
 */

import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { HISTORY_PROJECT, type MeterDay } from "./costs-reconcile.ts";
import { type GeminiUsage, type LedgerRow, type Prices, type Tokens, chapterOf, geminiPrice, roundUsd, tokensUsd, usageTokens, worldLabsPrice } from "./ledger.ts";
import { MARBLE_WORLDS, OWN_WORLDS } from "./worlds.ts";

const STORY = "samantha";
const CHAPTER3_ART = "chapter3-art/ledger.csv";

/** Rows the ledger does not hold yet, by their `source`. */
export function newRows(ledger: LedgerRow[], rows: LedgerRow[]): LedgerRow[] {
  const held = new Set(ledger.map((row) => row.source).filter(Boolean));
  return rows.filter((row) => !held.has(row.source));
}

function geminiCalls(prices: Prices, model: string, tokens: Tokens, rest: Omit<LedgerRow, "provider" | "model" | "project" | "input" | "output" | "prices" | "usd" | "requestId">): LedgerRow {
  const price = geminiPrice(prices, model);
  return {
    ...rest,
    provider: "google",
    model,
    project: HISTORY_PROJECT,
    input: { tokens: tokens.input },
    output: { imageTokens: tokens.outputImage, textTokens: tokens.outputText, images: rest.calls ?? 1 },
    prices: { ...price.usdPerMillionTokens },
    usd: tokensUsd(price, tokens),
    requestId: null,
  };
}

/**
 * The calls a room's own `views/ledger.jsonl` kept, with Gemini's counts. It
 * kept no times: every row takes the file's, so the day is right and the
 * hour is not.
 */
export function roomLedgerRows(dir: string, seriesDir: string, prices: Prices): LedgerRow[] {
  const rooms = join(dir, OWN_WORLDS);
  if (!existsSync(rooms)) return [];
  return readdirSync(rooms).flatMap((scene) => {
    const file = join(rooms, scene, "views", "ledger.jsonl");
    if (!existsSync(file)) return [];
    const time = statSync(file).mtime.toISOString();
    const calls = readFileSync(file, "utf8").split("\n").filter((line) => line.trim());
    return calls.map((line, i) => {
      const call = JSON.parse(line) as { call: string; model: string; usage?: GeminiUsage };
      const context = { time, story: STORY, chapter: chapterOf(seriesDir, scene), scene, tool: "room.py", basis: "measured" as const };
      return geminiCalls(prices, call.model, usageTokens(call.usage ?? {}), {
        ...context,
        note: `${call.call}; time of day unknown`,
        source: `${OWN_WORLDS}/${scene}/views/ledger.jsonl#${i + 1}`,
      });
    });
  });
}

/** A day's meter less what the ledger rows of that model and day already count: what calls with no counts of their own used. */
function unaccounted(meter: MeterDay[], counted: LedgerRow[], model: string, day: string): Tokens | null {
  const google = meter.find((d) => d.model === model && d.day === day);
  if (!google) return null;
  const rest = { input: google.input, outputImage: google.outputImage, outputText: google.outputText };
  for (const row of counted.filter((r) => r.model === model && r.time.startsWith(day))) {
    rest.input -= row.input.tokens ?? 0;
    rest.outputImage -= row.output.imageTokens ?? 0;
    rest.outputText -= row.output.textTokens ?? 0;
  }
  return rest.input < 0 || rest.outputImage < 0 || rest.outputText < 0 ? null : rest;
}

/** `total` shared among `parts` weights in whole tokens that add up to it. */
function shares(total: number, parts: number[]): number[] {
  const all = parts.reduce((a, b) => a + b, 0);
  const out = parts.map((part) => Math.floor((total * part) / all));
  out[0] += total - out.reduce((a, b) => a + b, 0);
  return out;
}

function split(tokens: Tokens, parts: number[]): Tokens[] {
  const [input, outputImage, outputText] = [shares(tokens.input, parts), shares(tokens.outputImage, parts), shares(tokens.outputText, parts)];
  return parts.map((_, i) => ({ input: input[i], outputImage: outputImage[i], outputText: outputText[i] }));
}

/** The tokens of calls that kept none: their share of the meter's day when it has one, else the picture alone. */
function tokensFor(prices: Prices, meter: MeterDay[], counted: LedgerRow[], model: string, day: string, parts: number[]): { tokens: Tokens[]; metered: boolean } {
  const rest = unaccounted(meter, counted, model, day);
  if (rest) return { tokens: split(rest, parts), metered: true };
  const picture = geminiPrice(prices, model).imageTokens["2K"];
  return { tokens: parts.map((calls) => ({ input: 0, outputImage: picture * calls, outputText: 0 })), metered: false };
}

/**
 * The chapter-3 pictures' CSV (`time,room,file,model,…`, times in this Mac's
 * zone). It kept no token counts: each call takes an even share of what
 * Google's meter counted that day beyond `counted`, the rows that have their
 * own.
 */
export function chapter3Rows(dir: string, prices: Prices, meter: MeterDay[], counted: LedgerRow[]): LedgerRow[] {
  const file = join(dir, CHAPTER3_ART);
  if (!existsSync(file)) return [];
  const [header, ...lines] = readFileSync(file, "utf8").split("\n").filter((line) => line.trim());
  const columns = header.split(",");
  const calls = lines.map((line) => Object.fromEntries(line.split(",").map((cell, i) => [columns[i], cell])) as Record<string, string>);
  const groups = new Map<string, Record<string, string>[]>();
  for (const call of calls) {
    const key = `${call.model}|${new Date(call.time).toISOString().slice(0, 10)}`;
    groups.set(key, [...(groups.get(key) ?? []), call]);
  }
  return [...groups].flatMap(([key, group]) => {
    const [model, day] = key.split("|");
    const { tokens, metered } = tokensFor(prices, meter, counted, model, day, group.map(() => 1));
    return group.map((call, i) =>
      geminiCalls(prices, model, tokens[i], {
        time: new Date(call.time).toISOString(),
        story: STORY,
        chapter: "03",
        scene: call.room,
        tool: "view.ts",
        basis: metered ? "metered" : "estimated",
        note: metered ? `${call.file}; an even share of the day's tokens on Google's meter` : `${call.file}; no token counts kept: the picture at the table's price`,
        source: `${CHAPTER3_ART}#${call.file}`,
      }),
    );
  });
}

/**
 * The Gemini calls of chapters 1–2, which no tool logged. Google's meter has
 * the day's calls and tokens; which chapter they were for is worked out from
 * what was made: the pictures the art bible records as generated through the
 * API, and the pictures and edits the pull requests that made the worlds
 * report.
 */
const UNLOGGED = [
  { day: "2026-11-03", model: "gemini-3.1-flash-image", tool: "art.ts", calls: { "01": 3, "02": 18 }, why: "scene pictures; split as the pictures kept, 2 of chapter 1 and 13 of chapter 2" },
  { day: "2026-11-03", model: "gemini-3-pro-image", tool: "art.ts", calls: { "02": 1 }, why: "a scene picture tried on the other model" },
  { day: "2026-11-08", model: "gemini-3.1-flash-image", tool: "view.ts", calls: { "01": 16, "02": 22 }, why: "pictures and edits for the worlds; split as the PRs that made them report" },
];

export function unloggedRows(prices: Prices, meter: MeterDay[]): LedgerRow[] {
  return UNLOGGED.flatMap((day) => {
    const chapters = Object.entries(day.calls);
    const google = meter.find((d) => d.model === day.model && d.day === day.day);
    const agrees = google?.requests === chapters.reduce((sum, [, calls]) => sum + calls, 0);
    const { tokens } = tokensFor(prices, agrees ? meter : [], [], day.model, day.day, chapters.map(([, calls]) => calls));
    return chapters.map(([chapter, calls], i) =>
      geminiCalls(prices, day.model, tokens[i], {
        time: `${day.day}T12:00:00.000Z`,
        story: STORY,
        chapter,
        scene: null,
        tool: day.tool,
        calls,
        basis: "estimated",
        note: `Not logged when made: ${day.why}. ${agrees ? "The day's calls and tokens are Google's meter's" : "Priced as pictures alone: the meter did not confirm the day"}; the time of day is unknown.`,
        source: `unlogged#${day.day}|${day.model}|${chapter}`,
      }),
    );
  });
}

/** What World Labs charged for chapter 1's worlds that were not kept, in US$, as reported when they were made. */
const MARBLE_DISCARDED = { chapter: "01", usd: 6.5, model: "marble-1.1" };
const MARBLE_DAY = "2026-11-08T12:00:00.000Z";

/**
 * The World Labs worlds of chapters 1–2, estimated: each world the worlds
 * folder keeps at what a one-picture world of its model costs, plus the
 * worlds of chapter 1 that were thrown away. World Labs offers nothing to
 * read past spend from.
 */
export function marbleRows(dir: string, seriesDir: string, prices: Prices): LedgerRow[] {
  const file = join(dir, MARBLE_WORLDS, "worlds.json");
  if (!existsSync(file)) return [];
  const worlds = JSON.parse(readFileSync(file, "utf8")) as Record<string, { world?: string; model?: string }>;
  const seen = new Set<string>();
  const rows: LedgerRow[] = [];
  const row = (model: string, chapter: string | null, scene: string | null, credits: number, rest: Pick<LedgerRow, "note" | "source" | "calls">): LedgerRow => ({
    time: MARBLE_DAY,
    story: STORY,
    chapter,
    scene,
    tool: "generate.ts",
    provider: "worldlabs",
    model,
    input: {},
    output: { credits },
    prices: { creditsPerUsd: worldLabsPrice(prices, model).creditsPerUsd },
    usd: roundUsd(credits / worldLabsPrice(prices, model).creditsPerUsd),
    basis: "estimated",
    requestId: null,
    ...rest,
  });
  for (const [scene, world] of Object.entries(worlds)) {
    if (!world.world || seen.has(world.world)) continue;
    seen.add(world.world);
    const model = world.model ?? "marble-1.1";
    const { credits } = worldLabsPrice(prices, model);
    rows.push(
      row(model, chapterOf(seriesDir, scene), scene, credits.world + credits.panoramaFromImage, {
        note: `World ${world.world}, kept: the price of a one-picture world; the day is the chapter's, the time unknown.`,
        source: `${MARBLE_WORLDS}/worlds.json#${world.world}`,
      }),
    );
  }
  const discarded = MARBLE_DISCARDED;
  rows.push(
    row(discarded.model, discarded.chapter, null, Math.round(discarded.usd * worldLabsPrice(prices, discarded.model).creditsPerUsd), {
      calls: 0,
      note: "Chapter 1's worlds that were not kept (drafts, four-wall worlds), how many is not recorded: the figure lillorepo PR #685 reports.",
      source: `${MARBLE_WORLDS}#discarded-chapter-01`,
    }),
  );
  return rows;
}

/** Every row of the history, in the order it is priced: rows with their own counts first, then the ones that share the meter's rest. */
export function historyRows(dir: string, seriesDir: string, prices: Prices, meter: MeterDay[], ledger: LedgerRow[] = []): LedgerRow[] {
  const rooms = roomLedgerRows(dir, seriesDir, prices);
  const counted = [...ledger.filter((row) => !row.source?.startsWith(CHAPTER3_ART)), ...newRows(ledger, rooms)];
  return [...rooms, ...chapter3Rows(dir, prices, meter, counted), ...unloggedRows(prices, meter), ...marbleRows(dir, seriesDir, prices)];
}

/** The first day the history needs the meter for. */
export const HISTORY_FROM = "2026-11-01";
