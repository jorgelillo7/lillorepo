/**
 * Paint a new view of a room for a world, when the scene's own picture does
 * not show what the room needs (a door to leave by), into the worlds folder's
 * `pictures/` (IF_WORLDS_DIR; outside git).
 *
 *   node view.ts <out-name> <prompt-file> <reference.jpg> [...] --chapter NN [--scene ID] [--aspect 1:1] [--dry-run]
 *
 * The references are attached in order; the series' art-bible style is added
 * to the prompt. Paid, with the package's Gemini key from the Keychain
 * (`geminiKey` in `scripts/ledger.ts`). The call is appended to the cost
 * ledger (`scripts/ledger.ts`) under `--chapter` and `--scene` (by default
 * the picture's name).
 */

import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { appendRows, geminiKey, geminiRow, type GeminiUsage, ledgerPath, pictureUsd, readPrices } from "../../scripts/ledger.ts";
import { picturesFolder } from "./kept.ts";

const MODEL = "gemini-3.1-flash-image";
const here = dirname(new URL(import.meta.url).pathname);
const VALUED = ["--aspect", "--chapter", "--scene"];
const option = (flag: string) => (process.argv.includes(flag) ? process.argv[process.argv.indexOf(flag) + 1] : undefined);
const aspect = option("--aspect") ?? "16:9";
const args = process.argv.slice(2).filter((a, i, all) => a !== "--dry-run" && !VALUED.includes(a) && !VALUED.includes(all[i - 1]));
const [name, promptFile, ...refs] = args;
const chapter = option("--chapter");
if (!name || !promptFile || !refs.length || !chapter) {
  throw new Error("Usage: node view.ts <out-name> <prompt-file> <reference.jpg> [...] --chapter NN [--scene ID] [--aspect 1:1] [--dry-run]");
}
const prices = readPrices();
const bible = JSON.parse(readFileSync(join(here, "../../stories/samantha/art-bible.json"), "utf8"));
const prompt = `${readFileSync(promptFile, "utf8").trim()}\n\nStyle: ${bible.style}`;
console.log(`${name}: ${refs.length} reference(s), ${MODEL}, about US$${pictureUsd(prices, MODEL).toFixed(2)}\n\n${prompt}`);
if (process.argv.includes("--dry-run")) process.exit(0);

const { key, project } = geminiKey();
const ledger = ledgerPath();
const tmp = mkdtempSync(join(tmpdir(), "view-"));
const attach = (path: string, i: number) => {
  const out = join(tmp, `${i}.jpg`);
  execFileSync("sips", ["-Z", "1600", "-s", "format", "jpeg", path, "--out", out], { stdio: "ignore" });
  return { inlineData: { mimeType: "image/jpeg", data: readFileSync(out).toString("base64") } };
};
const res = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${MODEL}:generateContent`, {
  method: "POST",
  headers: { "x-goog-api-key": key, "Content-Type": "application/json" },
  body: JSON.stringify({
    contents: [{ parts: [...refs.map(attach), { text: prompt }] }],
    generationConfig: { responseModalities: ["IMAGE"], imageConfig: { aspectRatio: aspect, imageSize: "2K" } },
  }),
});
const data = (await res.json()) as {
  error?: { message?: string };
  candidates?: { content?: { parts?: { inlineData?: { data: string } }[] } }[];
  usageMetadata?: GeminiUsage;
  responseId?: string;
};
if (res.ok) appendRows([geminiRow(prices, MODEL, { story: "samantha", chapter, scene: option("--scene") ?? name, tool: "view.ts", project }, data)], ledger);
const part = data.candidates?.[0]?.content?.parts?.find((p) => p.inlineData);
if (!res.ok || !part?.inlineData) throw new Error(`HTTP ${res.status}: ${data.error?.message ?? "no image"}`);
const raw = join(tmp, "raw");
writeFileSync(raw, Buffer.from(part.inlineData.data, "base64"));
const out = join(picturesFolder(), `${name}.jpg`);
execFileSync("sips", ["-s", "format", "jpeg", "-s", "formatOptions", "90", raw, "--out", out], { stdio: "ignore" });
console.log(`✓ ${out}`);
