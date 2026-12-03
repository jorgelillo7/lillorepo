/**
 * Pins the worlds this code is meant for: rewrites `worlds.lock.json` from the worlds folder
 * (IF_WORLDS_DIR, by default the owner's synced Drive folder) for every series that has a
 * `3d/worlds.json`, or for the one named. Per scene it records the folder that holds its world and
 * the sha256 of each file a build reads: the splats, the light splats when there are any, and the
 * collider. `npm run stories` then stops on a world that is missing or is not the one pinned.
 *
 *   npm run worlds:lock [-- <series>]
 *
 * A scene keeps the folder it is pinned to while its files are there. Stops, writing nothing, when
 * a file is not in the worlds folder, when a scene's files are in several folders and no pin says
 * which, or when the series' own copy of a file differs from the one in the worlds folder.
 */

import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { basename, join } from "node:path";
import { loadSeries, seriesIds } from "./series.ts";
import { foldersHolding, LOCK_FILE, pinsFor, readLock, sha256, worldsDir, type WorldSource } from "./worlds.ts";

function main(): number {
  const dir = worldsDir();
  if (!dir || !existsSync(dir)) {
    console.error("✗ no worlds folder: set IF_WORLDS_DIR, or start Google Drive for desktop and sign in.");
    return 1;
  }
  const only = process.argv[2];
  const lock = readLock();
  let pinned = 0;
  for (const id of only ? [only] : seriesIds()) {
    const series = loadSeries(id);
    const art = join(series.dir, "3d");
    const manifest = join(art, "worlds.json");
    if (!existsSync(manifest)) {
      if (only) console.log(`· ${id} has no 3d/worlds.json: nothing to pin`);
      continue;
    }
    const worlds = JSON.parse(readFileSync(manifest, "utf8")) as Record<string, WorldSource>;
    const digests = new Map<string, string>();
    const digestOf = (file: string): string => {
      if (!digests.has(file)) digests.set(file, sha256(readFileSync(file)));
      return digests.get(file)!;
    };
    try {
      lock[id] = pinsFor(worlds, lock[id], (scene, path) => ({
        folders: foldersHolding(dir, path, scene),
        sha256: (folder) => {
          const kept = digestOf(join(dir, folder, basename(path)));
          const own = join(art, path);
          if (existsSync(own) && digestOf(own) !== kept) {
            throw new Error(`${scene}: ${basename(path)} in the series' 3d/ folder is not the file in ${folder}: a build reads the series' own copy first, so decide which one is right.`);
          }
          return kept;
        },
      }));
    } catch (e) {
      console.error(`✗ ${id}: ${(e as Error).message}`);
      return 1;
    }
    const files = Object.values(lock[id]).reduce((n, pin) => n + Object.keys(pin.files).length, 0);
    console.log(`✓ ${id}: ${Object.keys(lock[id]).length} worlds pinned, ${files} files`);
    pinned++;
  }
  if (!pinned) {
    console.error("✗ no series with worlds to pin");
    return 1;
  }
  writeFileSync(LOCK_FILE, `${JSON.stringify(lock, null, 2)}\n`);
  console.log(`✓ wrote ${LOCK_FILE}`);
  return 0;
}

process.exit(main());
