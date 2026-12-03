/**
 * The cost ledger: one JSON line per paid API call, in the worlds folder
 * (`costs/ledger.jsonl` under IF_WORLDS_DIR, by default the synced Drive
 * folder), never in git. Every paid tool of the package appends to it, priced
 * from `prices.json`; `tools/worlds/own/ledger.py` writes the same rows.
 */

import { execFileSync } from "node:child_process";
import { appendFileSync, existsSync, mkdirSync, readdirSync, readFileSync } from "node:fs";
import { userInfo } from "node:os";
import { basename, dirname, extname, join } from "node:path";
import { worldsDir } from "./worlds.ts";

/**
 * How a row's cost is known: `measured` from the counts the API returned for
 * that call, `metered` from Google's usage meter for the day, `estimated`
 * reconstructed from documents.
 */
export type Basis = "measured" | "metered" | "estimated";

export interface LedgerRow {
  /** When the call was made, UTC. */
  time: string;
  story: string;
  chapter: string | null;
  /** The scene or room the call was for. */
  scene: string | null;
  tool: string;
  provider: "google" | "worldlabs";
  model: string;
  /** The Google Cloud project the key bills to; Gemini rows only. */
  project?: string;
  /** How many calls the row stands for, when not one (imported history only). */
  calls?: number;
  input: { tokens?: number; images?: number };
  output: { imageTokens?: number; textTokens?: number; images?: number; credits?: number };
  /** The unit prices the cost was worked out with. */
  prices: Record<string, number>;
  usd: number;
  basis: Basis;
  requestId: string | null;
  note?: string;
  /** Where an imported row came from; an import skips a source the ledger already holds. */
  source?: string;
}

export interface GeminiPrice {
  provider: "google";
  usdPerMillionTokens: { input: number; outputText: number; outputImage: number };
  imageTokens: Record<string, number>;
  /** The model's name in the bill's SKU descriptions. */
  sku: string;
  source: string;
  checked: string;
}

export interface WorldLabsPrice {
  provider: "worldlabs";
  creditsPerUsd: number;
  credits: { world: number; panoramaFromImage: number; panoramaFromViews: number };
  source: string;
  checked: string;
}

export type Prices = Record<string, GeminiPrice | WorldLabsPrice>;

const PRICES = new URL("../prices.json", import.meta.url).pathname;

export function readPrices(): Prices {
  return JSON.parse(readFileSync(PRICES, "utf8"));
}

export function geminiPrice(prices: Prices, model: string): GeminiPrice {
  const price = prices[model];
  if (price?.provider !== "google") throw new Error(`No Gemini price for "${model}" in prices.json: add it from Google's pricing page first.`);
  return price;
}

export function worldLabsPrice(prices: Prices, model: string): WorldLabsPrice {
  const price = prices[model];
  if (price?.provider !== "worldlabs") throw new Error(`No World Labs price for "${model}" in prices.json.`);
  return price;
}

export const roundUsd = (usd: number) => Math.round(usd * 1e6) / 1e6;

export interface Tokens {
  input: number;
  outputImage: number;
  outputText: number;
}

export function tokensUsd(price: GeminiPrice, tokens: Tokens): number {
  const p = price.usdPerMillionTokens;
  return roundUsd((tokens.input * p.input + tokens.outputImage * p.outputImage + tokens.outputText * p.outputText) / 1e6);
}

/** What one picture of `size` costs before its input and thinking tokens, to show before a call. */
export function pictureUsd(prices: Prices, model: string, size = "2K"): number {
  const price = geminiPrice(prices, model);
  return (price.imageTokens[size] * price.usdPerMillionTokens.outputImage) / 1e6;
}

/** The `usageMetadata` of a Gemini answer, as far as the cost needs it. */
export interface GeminiUsage {
  promptTokenCount?: number;
  candidatesTokenCount?: number;
  thoughtsTokenCount?: number;
  candidatesTokensDetails?: { modality: string; tokenCount: number }[];
}

/** The billed token counts of an answer: whatever it wrote that is not image is text or thinking. */
export function usageTokens(usage: GeminiUsage): Tokens {
  const outputImage = (usage.candidatesTokensDetails ?? []).filter((d) => d.modality === "IMAGE").reduce((sum, d) => sum + d.tokenCount, 0);
  return {
    input: usage.promptTokenCount ?? 0,
    outputImage,
    outputText: Math.max(0, (usage.candidatesTokenCount ?? 0) - outputImage) + (usage.thoughtsTokenCount ?? 0),
  };
}

export interface CallContext {
  story: string;
  chapter: string | null;
  scene: string | null;
  tool: string;
  /** The Google Cloud project the key bills to. */
  project?: string;
}

/** The Google Cloud project of the package's own Gemini key. */
export const GEMINI_PROJECT = "lillo-historias";
const KEYCHAIN_SERVICE = "lillo-gemini-historias";

function keychainKey(): string {
  try {
    return execFileSync("security", ["find-generic-password", "-s", KEYCHAIN_SERVICE, "-a", userInfo().username, "-w"], { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }).trim();
  } catch {
    return "";
  }
}

/**
 * The paid Gemini key and the project it bills to: the package's own, from
 * the macOS Keychain, unless GEMINI_API_KEY names another — which must come
 * with GEMINI_PROJECT, or its calls could not be reconciled. The key is
 * returned to send, and never printed or written.
 */
export function geminiKey(env: Record<string, string | undefined> = process.env, keychain: () => string = keychainKey): { key: string; project: string } {
  if (env.GEMINI_API_KEY) {
    if (!env.GEMINI_PROJECT) throw new Error("GEMINI_API_KEY is set without GEMINI_PROJECT: name the Google Cloud project that key bills to, or unset it to use the package's key from the Keychain.");
    return { key: env.GEMINI_API_KEY, project: env.GEMINI_PROJECT };
  }
  const key = keychain();
  if (!key) throw new Error(`No Gemini key: none in the Keychain under "${KEYCHAIN_SERVICE}", and GEMINI_API_KEY is not set (see OPERATIONS.md, "Art for the scenes").`);
  return { key, project: GEMINI_PROJECT };
}

/** The row of one Gemini call from the answer's own counts. */
export function geminiRow(prices: Prices, model: string, context: CallContext, answer: { usageMetadata?: GeminiUsage; responseId?: string }, time = new Date()): LedgerRow {
  const price = geminiPrice(prices, model);
  const tokens = usageTokens(answer.usageMetadata ?? {});
  return {
    time: time.toISOString(),
    ...context,
    provider: "google",
    model,
    input: { tokens: tokens.input },
    output: { imageTokens: tokens.outputImage, textTokens: tokens.outputText, images: tokens.outputImage ? 1 : 0 },
    prices: { ...price.usdPerMillionTokens },
    usd: tokensUsd(price, tokens),
    basis: "measured",
    requestId: answer.responseId ?? null,
  };
}

/** The row of one World Labs world from the credits its operation reports. */
export function worldLabsRow(
  prices: Prices,
  model: string,
  context: CallContext,
  call: { credits: number; pictures: number; operationId: string | null },
  time = new Date(),
): LedgerRow {
  const { creditsPerUsd } = worldLabsPrice(prices, model);
  return {
    time: time.toISOString(),
    ...context,
    provider: "worldlabs",
    model,
    input: { images: call.pictures },
    output: { credits: call.credits },
    prices: { creditsPerUsd },
    usd: roundUsd(call.credits / creditsPerUsd),
    basis: "measured",
    requestId: call.operationId,
  };
}

/** The ledger's path in the worlds folder; throws when there is no worlds folder, so a tool stops before it pays. */
export function ledgerPath(dir: string | null = worldsDir()): string {
  if (!dir) throw new Error("No worlds folder to keep the cost ledger in: set IF_WORLDS_DIR, or sign in to Google Drive for desktop (see OPERATIONS.md).");
  return join(dir, "costs", "ledger.jsonl");
}

export function appendRows(rows: LedgerRow[], path = ledgerPath()): void {
  if (!rows.length) return;
  mkdirSync(dirname(path), { recursive: true });
  appendFileSync(path, rows.map((row) => `${JSON.stringify(row)}\n`).join(""));
}

export function readLedger(path = ledgerPath()): LedgerRow[] {
  if (!existsSync(path)) return [];
  return readFileSync(path, "utf8")
    .split("\n")
    .filter((line) => line.trim())
    .map((line) => JSON.parse(line) as LedgerRow);
}

/** The chapter whose scene file has a scene of this id, or one shown with a picture of this name; null when none has. */
export function chapterOf(seriesDir: string, id: string): string | null {
  if (!existsSync(seriesDir)) return null;
  const files = readdirSync(seriesDir).filter((name) => /^\d+-scenes\.json$/.test(name));
  for (const file of files.sort()) {
    const scenes = JSON.parse(readFileSync(join(seriesDir, file), "utf8")).scenes as Record<string, { image?: string }>;
    const pictures = Object.values(scenes).map((scene) => (scene.image ? basename(scene.image, extname(scene.image)) : ""));
    if (scenes[id] || pictures.includes(id)) return file.split("-")[0];
  }
  return null;
}
