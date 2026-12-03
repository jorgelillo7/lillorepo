/**
 * Where the 3D art lives: the author's `web/3d/` (through the package's
 * `stories/samantha` link), with `worlds.json` and the files it names. A file
 * not in his repo is read from the worlds folder (IF_WORLDS_DIR, by default
 * the synced Drive folder), where generate.ts, fetch.ts, view.ts and the
 * tools in `own/` write.
 */

import { existsSync, readFileSync, realpathSync } from "node:fs";
import { dirname, join } from "node:path";
import { worldFile } from "../../scripts/worlds.ts";

const here = dirname(new URL(import.meta.url).pathname);
const link = join(here, "../../stories/samantha/3d");
if (!existsSync(link)) throw new Error("No stories/samantha/3d: link the author's web/ as stories/samantha (see the package README).");

export const art = realpathSync(link);

export interface WorldFiles {
  splats?: string;
  mesh?: string;
  collider?: string;
  picture?: string;
  figures?: { image: string }[];
  [key: string]: any;
}

export function readWorlds(): Record<string, WorldFiles> {
  return JSON.parse(readFileSync(join(art, "worlds.json"), "utf8"));
}

/** The file a `worlds.json` path names: the author's copy, else the worlds folder's. */
export function artFile(path: string): string {
  const found = worldFile(art, path);
  if (!found) throw new Error(`Missing ${path} in web/3d/ and in the worlds folder (IF_WORLDS_DIR): download the world first.`);
  return found;
}
