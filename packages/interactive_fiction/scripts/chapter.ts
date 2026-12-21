/**
 * Where a chapter stands on its way to the site, what is missing, and who moves next. Reads the
 * author's chapter from a branch of his repository, exported to a temporary folder, so his clone
 * is never touched; writes nothing but that folder (and, with --gate, what `npm run verify` builds
 * and, when it passes, a note of the version it passed on).
 *
 *   npm run chapter -- <series> [NN] [--ref <branch or commit>] [--here] [--quick] [--gate] [--offline]
 *
 * NN is the last chapter listed unless given; one not listed yet is read from the folder the next
 * chapter would have. `--ref` is his published branch unless given; `--here` reads the clone as it
 * is on disk. `--quick` plays the chapter with a few codes of the previous one and compares its
 * first pages with Harlowe. `--gate` runs the whole gate on this version with the chapter taken as
 * final. `--offline` fetches nothing and does not ask the site.
 *
 * Exits non-zero when something is broken; work that is only left to do is not a failure.
 */

import { execFileSync, spawnSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, relative } from "node:path";
import { chapterFile, type ChapterData } from "../src/contract.ts";
import { explore, PROBE_STATES, WRONG_CODE } from "../src/engine/explore.ts";
import { nextEntry, nextStage, stagesOf, type Facts, type State } from "./chapter-stages.ts";
import { exploreSeriesCached } from "./explore-cache.ts";
import { harloweBuildFor } from "./parity.ts";
import { checkChapter, checkShared, loadBible, loadScenes } from "./series-checks.ts";
import { loadSeries, sourceDirOf, STORIES_DIR, seriesIds, servedScenes, servedStory, storyVersion, type Series, type SeriesManifest } from "./series.ts";
import { realGit, repositoryOf, unpublishedReasons } from "./source-guard.ts";
import { readLock } from "./worlds.ts";

const ROOT = new URL("../", import.meta.url).pathname;
const SITE = (process.env.SITE_URL ?? "https://interactive-fiction.jorgelillo.workers.dev").replace(/\/*$/, "/");
/** Codes of the previous chapter the quick play tries, and how far it goes with each. */
const QUICK_CODES = 3;
const QUICK_STATES = 100_000;
const QUICK_PAGES = 300;
/** The last version of each chapter the gate passed on. */
const PASSED = join(ROOT, "node_modules/.cache/interactive-fiction/gate");
/** What the gate's verdict depends on in this package. */
const READER = ["src", "scripts", "chapter-settings.json", "worlds.lock.json"];
const MARKS: Record<State, string> = { done: "✓", todo: "·", broken: "✗", "not run": "–" };

const argv = process.argv.slice(2);
const has = (flag: string) => argv.includes(flag);
const refAt = argv.indexOf("--ref");
const ref = refAt === -1 ? undefined : argv[refAt + 1];
const [id, asked] = argv.filter((a, i) => !a.startsWith("--") && (refAt === -1 || i !== refAt + 1));

class Stop extends Error {}

function fail(message: string): never {
  throw new Stop(message);
}

interface Passed {
  commit: string;
  /** The author's whole tree and the reader's: the same content has the same one on any commit. */
  content: string;
}

/** The version under check, or null when the reader has changes that are not committed. */
function versionOf(repo: string, commit: string): Passed | null {
  if (realGit(ROOT, ["status", "--porcelain", "--", ...READER])) return null;
  const reader = READER.map((path) => realGit(ROOT, ["rev-parse", `HEAD:./${path}`]));
  return { commit: commit.slice(0, 7), content: [realGit(repo, ["rev-parse", `${commit}^{tree}`]), ...reader].join(" ") };
}

/** Evenly spaced entries of a list, first and last included. */
function spread<T>(all: T[], n: number): T[] {
  if (all.length <= n) return all;
  return Array.from({ length: n }, (_, i) => all[Math.round((i * (all.length - 1)) / (n - 1))]);
}

/** The author's tree at `commit`, under `into`, and a stories folder whose one series is the exported one. */
function exportSeries(repo: string, commit: string, into: string): string {
  const tree = join(into, "repo");
  const stories = join(into, "stories");
  mkdirSync(tree);
  mkdirSync(stories);
  const tar = join(into, "tree.tar");
  execFileSync("git", ["-C", repo, "archive", "--output", tar, commit]);
  execFileSync("tar", ["-xf", tar, "-C", tree]);
  rmSync(tar);
  symlinkSync(join(tree, relative(repo, realpathSync(join(STORIES_DIR, id)))), join(stories, id));
  return stories;
}

/** Adds a chapter that is not listed yet to the exported manifest, when its folder is there. */
function listIfThere(folder: string, chapter: string): boolean {
  const path = join(folder, "series.json");
  const manifest = JSON.parse(readFileSync(path, "utf8")) as SeriesManifest;
  const entry = nextEntry(manifest.chapters, chapter);
  const root = sourceDirOf(realpathSync(folder), manifest.sourceRoot);
  if (!entry || ![entry.source].flat().every((s) => existsSync(join(root, s)))) return false;
  writeFileSync(path, JSON.stringify({ ...manifest, chapters: [...manifest.chapters, entry] }));
  return true;
}

/** The previous chapter's codes, a short play with some of them, and the first pages against Harlowe. */
function quickPlay(series: Series, i: number, stories: string): NonNullable<Facts["quick"]> {
  const problems: string[] = [];
  const notes: string[] = [];
  const { carry } = series.manifest;
  const { gameOver } = series.game;
  if (carry && i) console.log("· the previous chapter's codes (minutes the first time, then cached)…");
  const codes = carry && i ? Object.keys(exploreSeriesCached(series.stories, carry, gameOver, i)[i - 1].endCodes) : [];
  const play = (code: string | undefined, maxStates: number) =>
    explore(series.stories[i], { gameOver, maxStates, endVar: carry?.from, ...(carry && code !== undefined ? { inputs: { [carry.to]: [code] } } : {}) });
  const tried: (string | undefined)[] = codes.length ? spread(codes, QUICK_CODES) : [undefined];
  const wrong = codes.length ? play(WRONG_CODE, PROBE_STATES).reached.length : 0;
  const errors = new Set<string>();
  for (const code of tried) {
    const r = play(code, QUICK_STATES);
    for (const [passage, message] of Object.entries(r.errors)) errors.add(`[${passage}] ${message}`);
    if (code !== undefined && r.reached.length <= wrong) problems.push(`code ${code} of the previous chapter is treated like a wrong one`);
    notes.push(`${code ?? "from the start"}: ${r.states} states${r.truncated ? " and more" : ""}, ${Object.keys(r.endCodes).length} end codes`);
  }
  problems.push(...errors);
  if (codes.length > tried.length) {
    const started = performance.now();
    for (const code of tried) play(code, PROBE_STATES);
    const minutes = ((performance.now() - started) / tried.length) * codes.length / 60_000;
    notes.push(`the gate tries all ${codes.length} codes of the previous chapter briefly: about ${Math.ceil(minutes)} min on top of playing it`);
  }
  const engine = process.env.PARITY_HARLOWE ?? harloweBuildFor(series);
  if (!engine) {
    notes.push("not compared with Harlowe: no build to compare with");
  } else {
    const args = ["scripts/parity.ts", id, "--harlowe", engine, "--chapter", series.manifest.chapters[i].id, "--max", String(QUICK_PAGES), ...(tried[0] === undefined ? [] : ["--code", tried[0]])];
    const { status } = spawnSync("node", args, { cwd: ROOT, stdio: "inherit", env: { ...process.env, STORIES_DIR: stories } });
    if (status) problems.push("pages differ from Harlowe: see above");
    else notes.push(`its first pages (up to ${QUICK_PAGES}) read as in Harlowe`);
  }
  return { problems, notes };
}

async function liveState(series: Series, i: number): Promise<Facts["live"]> {
  const res = await fetch(`${SITE}stories/${chapterFile(id, series.manifest.chapters[i].id)}?check=${Date.now()}`);
  if (!res.ok) return "missing";
  let live: ChapterData;
  try {
    live = (await res.json()) as ChapterData;
  } catch {
    return "missing";
  }
  const scenes = loadScenes(series)[i];
  const same = live.version === storyVersion(servedStory(id, series.stories[i])) && JSON.stringify(live.scenes) === JSON.stringify(scenes && servedScenes(id, scenes));
  return same ? "same" : "older";
}

async function main(into: string): Promise<number> {
  const home = realpathSync(join(STORIES_DIR, id));
  const repo = repositoryOf(home);
  const own = JSON.parse(readFileSync(join(home, "series.json"), "utf8")) as SeriesManifest;
  // A series that lives in this package's own folder has no author's repository to read a branch of.
  const here = has("--here") || !own.sourceRoot || !repo;
  if (here && ref) fail("--ref needs the author's repository, and not --here");

  let stories = STORIES_DIR;
  const notPublishable: string[] = [];
  let version: Passed | null = null;
  if (here) {
    console.log(`# ${id}, as it is in ${home}`);
    if (repo && own.sourceRoot && !has("--offline")) notPublishable.push(...unpublishedReasons(repo));
  } else {
    if (!has("--offline")) realGit(repo, ["fetch", "--quiet", "--prune", "origin"]);
    const published = realGit(repo, ["symbolic-ref", "--short", "refs/remotes/origin/HEAD"]);
    const wanted = ref ?? published;
    let commit: string;
    // The author's branch first: the clone may keep an old local one of the same name.
    try {
      commit = realGit(repo, ["rev-parse", "--verify", "--quiet", `origin/${wanted}^{commit}`]);
    } catch {
      try {
        commit = realGit(repo, ["rev-parse", "--verify", "--quiet", `${wanted}^{commit}`]);
      } catch {
        fail(`no branch or commit "${wanted}" in ${repo}`);
      }
    }
    console.log(`# ${id}, from ${wanted} at ${commit.slice(0, 7)}`);
    const ahead = realGit(repo, ["for-each-ref", "--no-merged", published, "--sort=-committerdate", "--count=5", "--format=%(refname:short) (%(committerdate:short))", "refs/remotes/origin"]);
    if (ahead) console.log(`· branches with work that is not in ${published}: ${ahead.split("\n").join(", ")}`);
    if (commit !== realGit(repo, ["rev-parse", published])) notPublishable.push(`this is ${wanted}, not ${published}`);
    if (!has("--offline")) notPublishable.push(...unpublishedReasons(repo).map((r) => `the clone ${r}`));
    stories = exportSeries(repo, commit, into);
    version = versionOf(repo, commit);
  }

  const folder = join(stories, id);
  const read = () => (JSON.parse(readFileSync(join(folder, "series.json"), "utf8")) as SeriesManifest).chapters;
  const chapter = asked?.padStart(2, "0") ?? read().at(-1)?.id ?? fail(`${id} has no chapter`);
  const listed = read().some((c) => c.id === chapter);
  if (!listed && (here || !listIfThere(folder, chapter))) {
    console.log(`· chapter ${chapter} is not here yet: not in series.json, and no folder of its own.`);
    return 0;
  }

  let series: Series;
  try {
    series = loadSeries(id, folder);
  } catch (e) {
    console.log(`✗ ${(e as Error).message}`);
    return 1;
  }
  const i = series.manifest.chapters.findIndex((c) => c.id === chapter);
  const entry = series.manifest.chapters[i];
  const exists = (path: string) => existsSync(join(series.dir, path));
  const scenes = loadScenes(series);
  const bible = loadBible(series);
  const checked = checkChapter(series, i, scenes[i], exists);
  const ofScenes = (p: string) => p.startsWith(`${id}/${chapter} [scenes]`);
  const ids = scenes[i] ? Object.keys(scenes[i].scenes) : [];
  const manifest = join(series.dir, "3d/worlds.json");
  const worlds = existsSync(manifest) ? (JSON.parse(readFileSync(manifest, "utf8")) as Record<string, unknown>) : {};
  const pins = readLock()[id] ?? {};
  const entries = bible ? [...Object.entries(bible.characters), ...Object.entries(bible.locations)] : [];

  const facts: Facts = {
    listed,
    draft: Boolean(entry.draft),
    textProblems: checked.problems.filter((p) => !ofScenes(p)),
    webProblems: [...checked.problems.filter(ofScenes), ...checkShared(series, scenes, exists)],
    scenes: scenes[i] && ids,
    plannedImages: Object.entries(bible?.images ?? {}).flatMap(([name, image]) => (image.status === "planned" && image.passages?.[chapter] ? [name] : [])),
    questions: entries.flatMap(([name, e]) => (e.sources.some((q) => q.chapter === chapter) ? (e.open ?? []).map((q) => `${name}: ${q}`) : [])),
    scenesWithoutWorld: ids.filter((s) => !(s in worlds)),
    scenesWithoutPin: ids.filter((s) => s in worlds && !(s in pins)),
    notPublishable,
  };
  const note = join(PASSED, `${id}-${chapter}.json`);
  if (existsSync(note)) {
    const passed = JSON.parse(readFileSync(note, "utf8")) as Passed;
    facts.passedBefore = { commit: passed.commit, same: passed.content === version?.content };
  }
  const reads = !facts.textProblems.length;
  if (has("--quick") && reads) facts.quick = quickPlay(series, i, stories);
  if (!has("--offline")) facts.live = await liveState(series, i);
  if (has("--gate")) {
    const stop = nextStage(stagesOf(facts).filter((s) => s.state === "broken"));
    if (stop) {
      console.log(`· the gate was not run: "${stop.name}" is broken`);
    } else {
      const env = { ...process.env, STORIES_DIR: stories, STORIES_FINAL: chapter };
      facts.gate = spawnSync("npm", ["run", "verify"], { cwd: ROOT, stdio: "inherit", env }).status === 0;
      if (facts.gate && version) {
        mkdirSync(PASSED, { recursive: true });
        writeFileSync(note, JSON.stringify(version));
      } else if (facts.gate) {
        console.log("· the result is not kept: it was --here, or the reader has changes that are not committed");
      }
      console.log("· dist/ now holds this version: npm run build puts the clone's back");
    }
  }

  const stages = stagesOf(facts);
  console.log(`\n## ${chapter} · ${series.stories[i].title}`);
  for (const s of stages) {
    const shown = s.detail.slice(0, 12);
    console.log(`${MARKS[s.state]} ${s.name}${s.state === "done" && shown.length === 1 ? ` — ${shown[0]}` : ""}`);
    if (s.state !== "done" || shown.length > 1) for (const d of shown) console.log(`    ${d}`);
    if (s.detail.length > shown.length) console.log(`    … and ${s.detail.length - shown.length} more`);
  }
  for (const n of checked.notes) console.log(`  note: ${n}`);
  const next = nextStage(stages);
  console.log(next ? `\n→ Next: ${next.name} (${next.who === "author" ? "the author" : "us"})` : "\n✓ Published: nothing left.");
  return stages.some((s) => s.state === "broken") ? 1 : 0;
}

const into = mkdtempSync(join(tmpdir(), "if-chapter-"));
const clean = () => rmSync(into, { recursive: true, force: true });
for (const signal of ["SIGINT", "SIGTERM"] as const) {
  process.on(signal, () => {
    clean();
    process.exit(130);
  });
}
try {
  if (!id || !seriesIds().includes(id)) fail(`name a series: ${seriesIds().join(", ") || "none in the stories folder"}`);
  if (refAt !== -1 && !ref) fail("--ref needs a branch or a commit");
  process.exitCode = await main(into);
} catch (e) {
  if (!(e instanceof Stop)) throw e;
  console.error(`✗ ${e.message}`);
  process.exitCode = 1;
} finally {
  clean();
}
