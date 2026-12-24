/**
 * `exploreSeries` remembered on disk, for the scripts that only read its reports. A long chapter
 * takes minutes to explore, and one too large to explore exactly takes hours; the result changes
 * only with the chapters, the code carry, the Game Over rule or the engine, which together are
 * the cache key. Each exploration of a chapter (one per code it is entered with) is kept as soon
 * as it ends, under that chapter's own key, so a run cut short goes on from the last one. The
 * cache lives in `node_modules/.cache/`, where tools keep theirs, and can be deleted at any time.
 */

import { createHash } from "node:crypto";
import { mkdirSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import type { Carry } from "../src/contract.ts";
import { exploreSeries, type ExploreReport, type ExploreStore } from "../src/engine/explore.ts";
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

const sha = (text: string): string => createHash("sha256").update(text).digest("hex");

/** One file per exploration of a chapter, in a folder named by all its result depends on. */
function chapterStore(key: string): ExploreStore {
  const dir = join(CACHE, key);
  const file = (name: string) => join(dir, `${sha(name).slice(0, 32)}.json`);
  return {
    read: (name) => {
      try {
        return JSON.parse(readFileSync(file(name), "utf8"));
      } catch {
        return undefined;
      }
    },
    write: (name, value) => {
      mkdirSync(dir, { recursive: true });
      writeFileSync(file(name), JSON.stringify(value));
    },
  };
}

export function exploreSeriesCached(stories: Story[], carry: Carry | undefined, gameOver?: GameOverRule, count = stories.length): ExploreReport[] {
  const passages = stories.slice(0, count).map((s) => ({ start: s.start, passages: s.passages.map((p) => [p.name, p.tags, p.text]) }));
  const rules = { carry: carry ?? null, gameOver: gameOver ?? null, engine: engine() };
  const file = join(CACHE, `${sha(JSON.stringify({ passages, ...rules }))}.json`);
  try {
    return JSON.parse(readFileSync(file, "utf8")) as ExploreReport[];
  } catch {
    const reports = exploreSeries(stories, carry, undefined, gameOver, count, {
      store: (i) => chapterStore(sha(JSON.stringify({ chapter: passages[i], ...rules }))),
      progress: (i, line) => console.error(`  chapter ${i + 1}, ${line}`),
    });
    mkdirSync(CACHE, { recursive: true });
    writeFileSync(file, JSON.stringify(reports));
    return reports;
  }
}
