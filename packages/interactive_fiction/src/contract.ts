/**
 * The one definition of what the build writes to `public/stories/` and the
 * app reads from it. Both sides import these types, so they cannot drift.
 */

import type { ChapterDiscoveries } from "./engine/discoveries.ts";
import type { GameConfig } from "./engine/game.ts";
import type { SceneFile } from "./engine/scenes.ts";
import type { Story } from "./engine/source.ts";

/** The end code of one chapter, pre-filled into this input of the next. */
export interface Carry {
  from: string;
  to: string;
}

/** Someone credited on the series' "about" page, with links to their profiles. */
export interface Credit {
  name: string;
  role: string;
  /** Link text → https URL, e.g. `{ "GitHub": "https://github.com/…" }`. */
  links: Record<string, string>;
}

/**
 * A published picture's lighter encodings, beside the original: each a list of `[path, width]`,
 * narrowest first. `width` and `height` are the original's, in pixels.
 */
export interface ImageSet {
  width: number;
  height: number;
  avif: [path: string, width: number][];
  webp: [path: string, width: number][];
}

export interface ChapterSummary {
  id: string;
  title: string;
  draft: boolean;
  /** The picture of the scene the chapter opens on, for the index; absent without scenes. */
  cover?: string;
}

/** One entry of `library.json`. */
export interface SeriesEntry {
  id: string;
  title: string;
  carry: Carry | null;
  about: string[];
  credits: Credit[];
  game: GameConfig;
  /** Every published JPEG and PNG of the series, by the path passages and scenes name it with; absent from a library built before pictures were encoded. */
  images?: Record<string, ImageSet>;
  /** The home-screen icon and the manifest that opens the game full screen; absent for a series without an icon. */
  app?: { touchIcon: string; manifest: string };
  chapters: ChapterSummary[];
}

/** `<series>/<chapter>.json`: the story, its scenes and what it holds to discover. */
export type ChapterData = Story & {
  /** Changes whenever the chapter's passages change; a save records the version it was made on. */
  version: string;
  scenes: SceneFile | null;
  discoveries: ChapterDiscoveries | null;
};

/** A hotspot's place in the room, or a corner of a cut-out: metres in the world's axes as the page draws them. */
export type Point = [x: number, y: number, z: number];

/** A world as the page receives it: the camera that reproduces the picture, and the splats under their hashed name. */
export interface ServedWorld {
  splats: string;
  /** The same room with about a fifth of the splats, shown first; absent when the series has no light file for it. */
  light?: string;
  crop: [number, number];
  fovY: number;
  pitch: number;
  bounds?: [number, number];
  dolly?: number;
  camera?: Point;
  /** Labels of the hotspots placed by hand: with any, a hotspot not listed stays a text choice. */
  placed?: string[];
}

/** One scene of one chapter, baked: where each of its hotspots is, and each cut-out's four corners (top-left, top-right, bottom-left, bottom-right). */
export interface BakedRoom {
  anchors: Record<string, Point>;
  figures: { image: string; corners: [Point, Point, Point, Point] }[];
}

/** `<series>/worlds.json` as served. `rooms` is keyed `chapter/scene`: one scene's hotspots differ between chapters. */
export interface Served {
  worlds: Record<string, ServedWorld>;
  rooms: Record<string, BakedRoom>;
}

export const LIBRARY_FILE = "library.json";

/** `<series>/worlds.json`: written for every series, empty for one without worlds. */
export function worldsFile(series: string): string {
  return `${series}/worlds.json`;
}

export function chapterFile(series: string, chapter: string): string {
  return `${series}/${chapter}.json`;
}
