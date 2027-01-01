/** Reads a series folder under stories/: its manifest and every chapter, parsed. */

import { createHash } from "node:crypto";
import { readFileSync, readdirSync, existsSync, realpathSync, statSync } from "node:fs";
import { homedir } from "node:os";
import { isAbsolute, join, posix, resolve } from "node:path";
import type { Carry, Credit } from "../src/contract.ts";
import type { GameConfig } from "../src/engine/game.ts";
import type { SceneFile } from "../src/engine/scenes.ts";
import { parseStory, parseTwee, withSettings, type ChapterSettings, type Story } from "../src/engine/source.ts";

/** `chapter-settings.json`: series → chapter id → what the reader sets for that chapter. */
export type SettingsFile = Record<string, Record<string, ChapterSettings>>;

export const SETTINGS_FILE = new URL("../chapter-settings.json", import.meta.url).pathname;

/**
 * A chapter's settings: the ones this package keeps for it, over any its `series.json` entry
 * carries. The package's win, so what the site shows does not depend on the series folder.
 */
export function settingsFor(series: string, entry: ChapterEntry, file: SettingsFile): ChapterSettings {
  const ours = file[series]?.[entry.id] ?? {};
  const start = ours.start ?? entry.start;
  const skip = ours.skip ?? entry.skip;
  const unreached = ours.unreached ?? entry.unreached;
  return { ...(start !== undefined ? { start } : {}), ...(skip !== undefined ? { skip } : {}), ...(unreached !== undefined ? { unreached } : {}) };
}

export interface ChapterEntry extends ChapterSettings {
  id: string;
  /**
   * The chapter, relative to `sourceRoot` when the series has one: one Twee or
   * Twine HTML file, or — as Tweego takes them — a list of folders and files
   * whose `.twee`/`.tw` passages, `.css` stylesheets and `.js` scripts make
   * one story.
   */
  source: string | string[];
  /** A folder of media its passages reference (`resources/...`), relative like `source`; served as the series' `resources/`. */
  resources?: string;
  draft?: boolean;
  /** Point-and-click scene file for this chapter, relative to the series folder. */
  scenes?: string;
  /** The scene whose picture stands for the chapter in the list of chapters; by default the one it opens on. */
  cover?: string;
}

export interface SeriesManifest {
  title: string;
  /**
   * The author's own folder, typically his git clone, read in place so a
   * `git pull` is the whole import. Relative to the series folder, absolute,
   * or starting with `~/`. Without it, sources sit in the series folder.
   */
  sourceRoot?: string;
  chapters: ChapterEntry[];
  carry?: Carry;
  /** Paragraphs for the "about" page: how the story and the art were made. */
  about?: string[];
  /** Who made it, shown on the "about" page and the title screen. */
  credits?: Credit[];
}

export interface Series {
  id: string;
  dir: string;
  /** Where chapter `source` and `resources` paths resolve. */
  sourceDir: string;
  manifest: SeriesManifest;
  stories: Story[];
  /** Each chapter's settings, as {@link settingsFor} decides them. */
  settings: ChapterSettings[];
  /** The series' `game.json`, empty when it has none. */
  game: GameConfig;
}

/** The stories folder; STORIES_DIR points the scripts at another one (CI builds and plays the fixture series). */
export const STORIES_DIR = process.env.STORIES_DIR ? resolve(process.env.STORIES_DIR) : new URL("../stories/", import.meta.url).pathname;

export function seriesIds(): string[] {
  if (!existsSync(STORIES_DIR)) return [];
  return readdirSync(STORIES_DIR).filter((d) => existsSync(join(STORIES_DIR, d, "series.json")));
}

/** The folder chapter sources resolve against: the series folder, or its `sourceRoot`. */
export function sourceDirOf(seriesDir: string, sourceRoot: string | undefined, home = homedir()): string {
  if (!sourceRoot) return seriesDir;
  if (sourceRoot === "~" || sourceRoot.startsWith("~/")) return join(home, sourceRoot.slice(1));
  return isAbsolute(sourceRoot) ? sourceRoot : resolve(seriesDir, sourceRoot);
}

export interface SourceFile {
  path: string;
  text: string;
}

/**
 * One Twee text from Tweego-style source files, in the order given: passages
 * as they are and each stylesheet as a `stylesheet` passage. A script file
 * that is not empty is refused; other files are not part of the story.
 */
export function joinSources(files: SourceFile[]): string {
  return files
    .map(({ path, text }) => {
      if (/\.(twee|tw)$/i.test(path)) return text;
      if (/\.css$/i.test(path)) return `:: ${path} [stylesheet]\n${text}`;
      if (/\.js$/i.test(path) && text.trim()) throw new Error(`Story JavaScript is not supported (file "${path}").`);
      return "";
    })
    .filter(Boolean)
    .join("\n\n");
}

/** Every file under `path` (itself, if it is a file), sorted, as Tweego reads a folder. */
function filesUnder(root: string, path: string): SourceFile[] {
  const full = join(root, path);
  if (!existsSync(full)) throw new Error(`Chapter source ${full} not found.`);
  if (!statSync(full).isDirectory()) return [{ path, text: readFileSync(full, "utf8") }];
  return readdirSync(full)
    .filter((name) => !name.startsWith("."))
    .sort()
    .flatMap((name) => filesUnder(root, join(path, name)));
}

function readChapter(sourceDir: string, source: string | string[]): Story {
  if (typeof source === "string" && !statSync(join(sourceDir, source)).isDirectory()) {
    return parseStory(readFileSync(join(sourceDir, source), "utf8"));
  }
  const paths = typeof source === "string" ? [source] : source;
  return parseTwee(joinSources(paths.flatMap((p) => filesUnder(sourceDir, p))));
}

/**
 * The chapters STORIES_FINAL names (ids, comma separated) as if the author had published them, so a
 * draft can be put through the whole gate before its flag comes off. Never for a public deploy.
 */
export function asFinal(chapters: ChapterEntry[], env: Record<string, string | undefined> = process.env): ChapterEntry[] {
  const final = new Set((env.STORIES_FINAL ?? "").split(",").filter(Boolean));
  if (!final.size) return chapters;
  if (env.STORIES_PUBLISH === "1") throw new Error("STORIES_FINAL is for checking a draft, not for a public deploy.");
  return chapters.map((c) => (final.has(c.id) ? { ...c, draft: false } : c));
}

/** The series `id`, from the stories folder or from `folder`, a copy of its folder somewhere else. */
export function loadSeries(id: string, folder = join(STORIES_DIR, id)): Series {
  // The real path: a series folder may be a link into the author's clone, and its `..` must mean his repository.
  const dir = realpathSync(folder);
  const manifest = JSON.parse(readFileSync(join(dir, "series.json"), "utf8")) as SeriesManifest;
  manifest.chapters = asFinal(manifest.chapters);
  const sourceDir = sourceDirOf(dir, manifest.sourceRoot);
  if (!existsSync(sourceDir)) throw new Error(`${id}: sourceRoot ${sourceDir} not found — clone the author's repository there.`);
  const file = existsSync(SETTINGS_FILE) ? (JSON.parse(readFileSync(SETTINGS_FILE, "utf8")) as SettingsFile) : {};
  const settings = manifest.chapters.map((c) => settingsFor(id, c, file));
  const stories = manifest.chapters.map((c, i) => {
    try {
      return withSettings(readChapter(sourceDir, c.source), settings[i]);
    } catch (e) {
      throw new Error(`${id}/${c.id}: ${(e as Error).message}`);
    }
  });
  const gamePath = join(dir, "game.json");
  const game = existsSync(gamePath) ? (JSON.parse(readFileSync(gamePath, "utf8")) as GameConfig) : {};
  return { id, dir, sourceDir, manifest, stories, settings, game };
}

const LINKED = /(src|href)="(?!https?:|data:|\/|#)([^"]+)"/g;
const IN_CSS = /url\((['"]?)(?!https?:|data:|\/)([^)'"]+)\1\)/g;

/** Relative asset paths in passages and CSS point into the series folder once served. */
function rebase(text: string, prefix: string): string {
  return text.replace(LINKED, `$1="${prefix}$2"`).replace(IN_CSS, `url($1${prefix}$2$1)`);
}

/** Every relative asset path a chapter uses, with the passage it is in; none for its stylesheet. */
export function mediaOf(story: Story): { path: string; passage?: string }[] {
  const paths = (text: string) => [LINKED, IN_CSS].flatMap((form) => [...text.matchAll(form)].map((m) => m[2]));
  return [
    ...paths(story.stylesheet).map((path) => ({ path })),
    ...story.passages.flatMap((p) => paths(p.text).map((path) => ({ path, passage: p.name }))),
  ];
}

/** The `resources` folders served with the site: every chapter's, a draft's only `withDrafts`. */
export function resourceFolders(series: Series, withDrafts: boolean): string[] {
  return series.manifest.chapters.flatMap((c) => (c.resources && (withDrafts || !c.draft) ? [join(series.sourceDir, c.resources)] : []));
}

/**
 * Which pictures are published, by path under the series folder: of `scenes/`, those a chapter of the
 * build or the title shows; of the rest, all but the ones only a chapter left out shows.
 */
export function publishedPictures(series: Series, scenes: (SceneFile | null)[], withDrafts: boolean): (path: string) => boolean {
  const shown = (draft: boolean) =>
    series.manifest.chapters.flatMap((c, i) =>
      Boolean(c.draft && !withDrafts) === draft ? [...Object.values(scenes[i]?.scenes ?? {}).map((s) => s.image), ...mediaOf(series.stories[i]).map((m) => m.path)] : [],
    ).map((path) => posix.normalize(path));
  const kept = new Set([...shown(false), ...(series.game.title?.image ? [posix.normalize(series.game.title.image)] : [])]);
  const held = new Set(shown(true));
  return (path) => kept.has(path) || !(path.startsWith("scenes/") || held.has(path));
}

/** The game layer without what it says of the chapters left out. */
export function servedGame(series: Series, scenes: (SceneFile | null)[], withDrafts: boolean): GameConfig {
  const game = structuredClone(series.game);
  const built = (c: ChapterEntry) => withDrafts || !c.draft;
  const ids = new Set(series.manifest.chapters.filter(built).map((c) => c.id));
  const rooms = (keep: boolean) => new Set(series.manifest.chapters.flatMap((c, i) => (built(c) === keep ? Object.values(scenes[i]?.scenes ?? {}).map((s) => s.room) : [])));
  const [shown, held] = [rooms(true), rooms(false)];
  if (game.documents) game.documents = game.documents.filter((d) => ids.has(d.chapter));
  if (game.inventory?.items) game.inventory.items = Object.fromEntries(Object.entries(game.inventory.items).filter(([, item]) => ids.has(item.quote.chapter)));
  if (game.audio?.stings) game.audio.stings = game.audio.stings.filter((s) => ids.has(s.chapter));
  if (game.audio?.rooms) game.audio.rooms = Object.fromEntries(Object.entries(game.audio.rooms).filter(([room]) => shown.has(room) || !held.has(room)));
  return game;
}

/** A chapter as the site serves it, its media under the series' own path. */
export function servedStory(series: string, story: Story): Story {
  const prefix = `stories/${series}/`;
  return { ...story, stylesheet: rebase(story.stylesheet, prefix), passages: story.passages.map((p) => ({ ...p, text: rebase(p.text, prefix) })) };
}

/** A chapter's scenes as the site serves them. */
export function servedScenes(series: string, file: SceneFile): SceneFile {
  return { ...file, scenes: Object.fromEntries(Object.entries(file.scenes).map(([k, s]) => [k, { ...s, image: `stories/${series}/${s.image}` }])) };
}

/** A short digest of the passages: equal versions mean a save made on one fits the other. */
export function storyVersion(story: Story): string {
  const hash = createHash("sha256");
  for (const p of story.passages) hash.update(`${p.name}\u0000${p.text}\u0000`);
  return hash.digest("hex").slice(0, 12);
}

/** Problems in a series' credits: every entry needs a name and a role, and every link an https URL. */
export function validateCredits(credits: Credit[]): string[] {
  const errors: string[] = [];
  for (const [i, c] of credits.entries()) {
    const who = c.name?.trim() || `#${i + 1}`;
    if (!c.name?.trim()) errors.push(`credit ${who}: no name.`);
    if (!c.role?.trim()) errors.push(`credit ${who}: no role.`);
    for (const [label, url] of Object.entries(c.links ?? {})) {
      let ok = false;
      try {
        ok = new URL(url).protocol === "https:";
      } catch {
        // Not a URL at all.
      }
      if (!ok) errors.push(`credit ${who}: link "${label}" is not an https URL.`);
    }
  }
  return errors;
}
