/** Everything about a series that can be checked by reading it, in seconds: no exploring, no browser. */

import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { validateGame } from "../src/engine/game.ts";
import { validateScenes, type SceneFile } from "../src/engine/scenes.ts";
import type { Story } from "../src/engine/source.ts";
import { validate, variablesSet } from "../src/engine/validate.ts";
import { validateBible, type ArtBible } from "./art-bible.ts";
import { validateCredits, type Series } from "./series.ts";

export interface Checked {
  /** What stops a build, each with where it is. */
  problems: string[];
  /** What is worth reading and stops nothing. */
  notes: string[];
}

const readJson = <T>(path: string): T => JSON.parse(readFileSync(path, "utf8")) as T;

/** Every chapter's scene file, parsed; null for a chapter that names none or whose file is not there. */
export function loadScenes(series: Series): (SceneFile | null)[] {
  return series.manifest.chapters.map((c) => (c.scenes && existsSync(join(series.dir, c.scenes)) ? readJson<SceneFile>(join(series.dir, c.scenes)) : null));
}

export function loadBible(series: Series): ArtBible | null {
  const path = join(series.dir, "art-bible.json");
  return existsSync(path) ? readJson<ArtBible>(path) : null;
}

/** One chapter against the reader: syntax it cannot run, broken links, and a scene file that does not fit the text. */
export function checkChapter(series: Series, i: number, scenes: SceneFile | null, exists: (path: string) => boolean): Checked {
  const entry = series.manifest.chapters[i];
  const story = series.stories[i];
  const where = `${series.id}/${entry.id}`;
  const issues = validate(story);
  const said = (x: (typeof issues)[number]) => `${where}${x.passage ? ` [${x.passage}]` : ""} ${x.message}`;
  const problems = issues.filter((x) => x.level === "error").map(said);
  if (entry.scenes && !scenes) problems.push(`${where} [scenes] ${entry.scenes} not found.`);
  if (scenes) problems.push(...validateScenes(story, scenes, exists).map((m) => `${where} [scenes] ${m}`));
  return {
    problems,
    notes: [
      ...(story.scripts ?? []).map((name) => `${where} [${name}] is story JavaScript: the reader does not run it`),
      ...issues.filter((x) => x.level === "warning").map(said),
    ],
  };
}

/** What the chapters share: the art bible's quotes and images, the game layer, the credits. */
export function checkShared(series: Series, scenes: (SceneFile | null)[], exists: (path: string) => boolean): string[] {
  const chapters: Record<string, Story> = Object.fromEntries(series.manifest.chapters.map((c, i) => [c.id, series.stories[i]]));
  const bible = loadBible(series);
  const images = scenes.flatMap((f) => (f ? Object.values(f.scenes).map((s) => s.image) : []));
  const setAnywhere = new Set(series.stories.flatMap((st) => [...variablesSet(st)]));
  const under = (part: string, messages: string[]) => messages.map((m) => `${series.id} [${part}] ${m}`);
  return [
    ...(bible ? under("art bible", validateBible(bible, chapters, images, exists)) : []),
    ...under("game", validateGame(series.game, chapters, setAnywhere, exists)),
    ...under("credits", validateCredits(series.manifest.credits ?? [])),
  ];
}
