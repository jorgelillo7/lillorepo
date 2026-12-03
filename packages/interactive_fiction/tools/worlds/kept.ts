/**
 * Where the world tools write: the worlds folder (IF_WORLDS_DIR, by default
 * the synced Drive folder), never the repository. A World Labs world goes
 * under `marble-worlds/<scene>/`, a painted picture under `pictures/`.
 */

import { mkdirSync } from "node:fs";
import { join } from "node:path";
import { MARBLE_WORLDS, WORLD_PICTURES, worldsDir } from "../../scripts/worlds.ts";

function folder(...parts: string[]): string {
  const dir = worldsDir();
  if (!dir) throw new Error("No worlds folder: set IF_WORLDS_DIR, or sign in to Google Drive for desktop (see OPERATIONS.md).");
  const path = join(dir, ...parts);
  mkdirSync(path, { recursive: true });
  return path;
}

/** The folder a World Labs world's files are kept in, made if missing. */
export function marbleFolder(scene: string): string {
  return folder(MARBLE_WORLDS, scene);
}

/** The folder painted pictures and contact sheets are kept in, made if missing. */
export function picturesFolder(): string {
  return folder(WORLD_PICTURES);
}
