/**
 * Validates every series under stories/ and writes what the reader loads to
 * public/stories/ (the shapes in src/contract.ts). Exits non-zero on any
 * validation error, so a chapter the reader cannot run never reaches a build.
 *
 * Every published JPEG and PNG is also encoded as AVIF and WebP at several
 * widths (scripts/images.ts); the library lists them for the reader. A series'
 * 3D rooms are checked, baked and written beside its chapters (scripts/worlds.ts).
 *
 * What can be checked by reading (scripts/series-checks.ts) is checked first, for every chapter, and
 * stops the build there: exploring a long chapter takes minutes.
 *
 * Chapters marked `draft` are left out unless STORIES_DRAFTS=1: a draft the
 * author has not published must not reach a public upload by accident.
 *
 * With STORIES_PUBLISH=1 (what `npm run deploy` sets) it also refuses sources that are not their
 * repository's default branch as its origin holds it (scripts/source-guard.ts), unless
 * STORIES_ALLOW_UNPUBLISHED=1 asks for a deliberate preview.
 */

import { existsSync, mkdirSync, rmSync, writeFileSync } from "node:fs";
import { join, relative } from "node:path";
import { chapterFile, LIBRARY_FILE, PREVIEW_ROOMS, worldsFile, type ChapterData, type ChapterSummary, type SeriesEntry } from "../src/contract.ts";
import { discoveriesOf } from "../src/engine/discoveries.ts";
import { exploreSeriesCached } from "./explore-cache.ts";
import { copyMedia, encodeImages } from "./images.ts";
import type { SceneFile } from "../src/engine/scenes.ts";
import { variablesSet } from "../src/engine/validate.ts";
import { checkChapter, checkShared, loadScenes } from "./series-checks.ts";
import { loadSeries, publishedPictures, resourceFolders, seriesIds, servedGame, servedScenes, servedStory, storyVersion, type Series } from "./series.ts";
import { publishProblems } from "./source-guard.ts";
import { previewLockKey, publishWorlds, readLock } from "./worlds.ts";

const OUT = new URL("../public/stories/", import.meta.url).pathname;
const WITH_DRAFTS = process.env.STORIES_DRAFTS === "1";

let failed = false;

function report(problems: string[]): void {
  for (const p of problems) console.log(`✗ ${p}`);
  if (problems.length) failed = true;
}

function stopIfFailed(): void {
  if (!failed) return;
  console.error("Validation failed: fix the errors above.");
  process.exit(1);
}

function copySeriesMedia(series: Series, scenes: (SceneFile | null)[], outDir: string): void {
  const copies: [string, string][] = [
    ...["resources", "scenes"].map((f): [string, string] => [join(series.dir, f), f]),
    ...resourceFolders(series, WITH_DRAFTS).map((from): [string, string] => [from, "resources"]),
  ];
  const published = publishedPictures(series, scenes, WITH_DRAFTS);
  for (const [from, to] of copies) copyMedia(from, join(outDir, to), (src) => published(join(to, relative(from, src))));
}

/** Reads every check on a series that needs no exploring; what is wrong is printed and fails the build. */
function checkSeries(series: Series): void {
  const exists = (p: string) => existsSync(join(series.dir, p));
  const scenes = loadScenes(series);
  series.manifest.chapters.forEach((entry, i) => {
    if (entry.draft && !WITH_DRAFTS) return;
    const { problems, notes } = checkChapter(series, i, scenes[i], exists);
    for (const n of notes) console.log(`· ${n}`);
    report(problems);
  });
  report(checkShared(series, scenes, exists));
}

async function buildSeries(series: Series): Promise<SeriesEntry> {
  const { id } = series;
  const served = `stories/${id}/`;
  const outDir = join(OUT, id);
  mkdirSync(outDir, { recursive: true });
  const scenes = loadScenes(series);
  // Every chapter up to the last one built is explored, drafts among them too: a chapter
  // that asks for the previous one's code must be tried with every code that one can produce.
  const lastBuilt = series.manifest.chapters.map((c, i) => (WITH_DRAFTS || !c.draft ? i + 1 : 0));
  const reports = exploreSeriesCached(series.stories, series.manifest.carry, series.game.gameOver, Math.max(0, ...lastBuilt));

  const published: ChapterSummary[] = [];
  const built: { id: string; draft: boolean; data: ChapterData }[] = [];
  series.manifest.chapters.forEach((entry, i) => {
    if (entry.draft && !WITH_DRAFTS) {
      console.log(`· ${id}/${entry.id} is a draft — left out (STORIES_DRAFTS=1 to include it)`);
      return;
    }
    const own = scenes[i];
    const sceneFile = own && servedScenes(id, own);
    const story = servedStory(id, series.stories[i]);
    const data: ChapterData = {
      ...story,
      version: storyVersion(story),
      scenes: sceneFile,
      discoveries: discoveriesOf(reports[i]),
    };
    writeFileSync(join(OUT, chapterFile(id, entry.id)), JSON.stringify(data));
    built.push({ id: entry.id, draft: Boolean(entry.draft), data });
    const opening = sceneFile?.scenes[entry.cover ?? sceneFile.passages[series.stories[i].start]] ?? Object.values(sceneFile?.scenes ?? {})[0];
    published.push({ id: entry.id, title: series.stories[i].title, draft: Boolean(entry.draft), ...(opening ? { cover: opening.image } : {}) });
  });

  const game = servedGame(series, scenes, WITH_DRAFTS);
  if (game.title?.image) game.title.image = served + game.title.image;
  copySeriesMedia(series, scenes, outDir);
  const images = await encodeImages(outDir, served);
  // After the encoding, so a cut-out is served as the one file its world's texture loads.
  const knownScenes = new Set(scenes.flatMap((f) => Object.keys(f?.scenes ?? {})));
  const lock = readLock();
  const rooms = await publishWorlds(series.dir, outDir, served, built, knownScenes, lock[id], lock[previewLockKey(id)], {
    passages: new Set(series.stories.flatMap((s) => s.passages.map((p) => p.name))),
    variables: new Set(series.stories.flatMap((s) => [...variablesSet(s)])),
  });
  report(rooms.problems.map((m) => `${id} [worlds] ${m}`));
  writeFileSync(join(OUT, worldsFile(id)), JSON.stringify(rooms.served));
  if (rooms.preview) {
    writeFileSync(join(OUT, worldsFile(id, PREVIEW_ROOMS)), JSON.stringify(rooms.preview));
    console.log(`· ${id}: preview rooms written (IF_WORLDS_PREVIEW); the page shows them with ?rooms=${PREVIEW_ROOMS}`);
  }
  const light = Object.values(rooms.served.worlds).filter((w) => w.light).length;
  console.log(
    `✓ ${id}: ${published.length} chapters, ${Object.keys(images).length} pictures encoded as AVIF and WebP, ` +
      `${Object.keys(rooms.served.rooms).length} rooms in ${Object.keys(rooms.served.worlds).length} worlds (${light} with a light file)`,
  );
  return {
    id,
    title: series.manifest.title,
    carry: series.manifest.carry ?? null,
    about: series.manifest.about ?? [],
    credits: series.manifest.credits ?? [],
    game,
    images,
    chapters: published,
  };
}

if (process.env.STORIES_PUBLISH === "1") {
  const problems = publishProblems(seriesIds().map((id) => loadSeries(id)));
  if (problems.length && process.env.STORIES_ALLOW_UNPUBLISHED === "1") {
    for (const p of problems) console.log(`⚠ publishing anyway (STORIES_ALLOW_UNPUBLISHED=1): ${p}`);
  } else if (problems.length) {
    for (const p of problems) console.log(`✗ ${p}`);
    console.error(
      "Refusing to publish: a public deploy takes each story from its repository's default branch, clean and equal to its origin.\n" +
        "Pull or check out that branch, or set STORIES_ALLOW_UNPUBLISHED=1 for a deliberate preview.",
    );
    process.exit(1);
  }
}

rmSync(OUT, { recursive: true, force: true });
mkdirSync(OUT, { recursive: true });
const all = seriesIds().map((id) => loadSeries(id));
// Reading takes seconds and exploring minutes: everything reading finds is listed before any exploring.
for (const series of all) checkSeries(series);
stopIfFailed();
const library: SeriesEntry[] = [];
for (const series of all) library.push(await buildSeries(series));
writeFileSync(join(OUT, LIBRARY_FILE), JSON.stringify(library, null, 2));
stopIfFailed();
