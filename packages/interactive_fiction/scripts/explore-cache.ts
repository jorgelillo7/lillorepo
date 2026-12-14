/**
 * `exploreSeries` remembered on disk, for the scripts that only read its reports. A long chapter
 * takes minutes to explore; the result changes only with the chapters, the code carry, the Game
 * Over rule or the engine, which together are the cache key. The cache lives in
 * `node_modules/.cache/`, where tools keep theirs, and can be deleted at any time.
 */

import { createHash } from "node:crypto";
import { mkdirSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import type { Carry } from "../src/contract.ts";
import { exploreSeries, type ExploreReport } from "../src/engine/explore.ts";
import type { GameOverRule } from "../src/engine/runtime.ts";
import type { Story } from "../src/engine/source.ts";

const ROOT = new URL("../", import.meta.url).pathname;
const ENGINE = join(ROOT, "src/engine");
const CACHE = join(ROOT, "node_modules/.cache/interactive-fiction/explore");

let engineDigest: string | undefined;

/** A digest of every engine source file: a change to the explorer or the runtime is a new key. */
function engine(): string {
  if (!engineDigest) {
    const h = createHash("sha256");
    for (const name of readdirSync(ENGINE).sort()) h.update(name).update(readFileSync(join(ENGINE, name)));
    engineDigest = h.digest("hex");
  }
  return engineDigest;
}

export function exploreSeriesCached(stories: Story[], carry: Carry | undefined, gameOver?: GameOverRule, count = stories.length): ExploreReport[] {
  const passages = stories.slice(0, count).map((s) => ({ start: s.start, passages: s.passages.map((p) => [p.name, p.tags, p.text]) }));
  const key = createHash("sha256")
    .update(JSON.stringify({ passages, carry: carry ?? null, gameOver: gameOver ?? null, engine: engine() }))
    .digest("hex");
  const file = join(CACHE, `${key}.json`);
  try {
    return JSON.parse(readFileSync(file, "utf8")) as ExploreReport[];
  } catch {
    const reports = exploreSeries(stories, carry, undefined, gameOver, count);
    mkdirSync(CACHE, { recursive: true });
    writeFileSync(file, JSON.stringify(reports));
    return reports;
  }
}
