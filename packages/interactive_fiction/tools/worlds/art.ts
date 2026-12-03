/**
 * Where the 3D art lives: the author's `web/3d/` (through the package's
 * `stories/samantha` link), with `worlds.json` and the files it names. A file
 * not in his repo is read from the worlds folder (IF_WORLDS_DIR, by default
 * the synced Drive folder) — from the folder its scene is pinned to in
 * `worlds.lock.json`, when it is — else from this folder's `worlds/`, the
 * scratch place generate.ts, fetch.ts and view.ts download into.
 */

import { existsSync, readFileSync, realpathSync } from "node:fs";
import { dirname, join } from "node:path";
import { lightPath, readLock, worldFile, worldsDir } from "../../scripts/worlds.ts";

const here = dirname(new URL(import.meta.url).pathname);
const link = join(here, "../../stories/samantha/3d");
if (!existsSync(link)) throw new Error("No stories/samantha/3d: link the author's web/ as stories/samantha (see the package README).");

export const art = realpathSync(link);

export interface WorldFiles {
  splats: string;
  collider: string;
  picture?: string;
  figures?: { image: string }[];
  [key: string]: any;
}

export function readWorlds(): Record<string, WorldFiles> {
  return JSON.parse(readFileSync(join(art, "worlds.json"), "utf8"));
}

/** The file a `worlds.json` path names: the author's copy, else the worlds folder's, else one just downloaded here. */
export function artFile(path: string): string {
  const pins = readLock().samantha ?? {};
  const pinned = Object.entries(readWorlds()).find(([, w]) => [w.splats, w.collider, lightPath(w)].includes(path))?.[0];
  const found = worldFile(art, path, worldsDir(), pinned ? pins[pinned]?.folder : undefined) ?? (existsSync(join(here, path)) ? join(here, path) : null);
  if (!found) throw new Error(`Missing ${path} in web/3d/, in the worlds folder (IF_WORLDS_DIR) and in tools/worlds/: download the world first.`);
  return found;
}
