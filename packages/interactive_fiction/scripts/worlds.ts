/**
 * A series' 3D rooms, from its `3d/worlds.json` to what the site serves: the
 * manifest checked against the story, each binary under a name that carries a
 * digest of its content so it can be cached for good, and the places of every
 * hotspot and cut-out worked out here, so the page never downloads a collider
 * mesh. A series with no `3d/worlds.json` serves an empty manifest.
 *
 * A file the manifest names is read from the series' `3d/` folder, else from
 * the worlds folder (IF_WORLDS_DIR, by default the owner's synced Drive
 * folder), where every world is kept at full, 500k and 100k with its collider.
 */

import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readdirSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { basename, dirname, join } from "node:path";
import sharp from "sharp";
import type { ChapterData, Point, Served, ServedWorld } from "../src/contract.ts";

/** A world as `worlds.json` in the series' `3d/` folder describes it. */
export interface WorldSource {
  splats: string;
  /** The light splats; by default the file named like `splats` with `-100k` for `-500k`, when it exists. */
  light?: string;
  collider: string;
  crop: [number, number];
  fovY: number;
  pitch: number;
  bounds?: [number, number];
  figures?: { image: string; rect?: [number, number, number, number] }[];
  dolly?: number;
  camera?: Point;
  anchors?: Record<string, [number, number]>;
}

/** The host refuses a larger file. */
export const MAX_FILE_BYTES = 25 * 2 ** 20;

/** Where a world's light splats are looked for: the path it names, else its splats' name at 100k. */
export function lightPath(world: Pick<WorldSource, "splats" | "light">): string | undefined {
  if (world.light) return world.light;
  const light = world.splats.replace(/-500k(\.[^./]+)$/, "-100k$1");
  return light === world.splats ? undefined : light;
}

/**
 * Problems in a worlds manifest, by scene. `scenes` is every scene id some chapter of the series
 * has; `size` gives a file's bytes, or null when it is missing.
 */
export function worldProblems(worlds: Record<string, WorldSource>, scenes: ReadonlySet<string>, size: (path: string) => number | null): string[] {
  const problems: string[] = [];
  for (const [id, world] of Object.entries(worlds)) {
    if (!scenes.has(id)) problems.push(`${id}: no chapter has a scene of this name.`);
    const files = [world.splats, world.collider, ...(world.light ? [world.light] : []), ...(world.figures ?? []).map((f) => f.image)];
    for (const path of files) {
      const bytes = path ? size(path) : null;
      if (bytes === null) problems.push(`${id}: file "${path}" not found.`);
      else if (bytes > MAX_FILE_BYTES && path !== world.collider) problems.push(`${id}: file "${path}" is over 25 MiB, which the host refuses.`);
    }
    for (const f of world.figures ?? []) {
      if (!Array.isArray(f.rect) || f.rect.length !== 4) problems.push(`${id}: cut-out "${f.image}" has no rectangle.`);
    }
  }
  return problems;
}

/** Each published chapter that has scenes without a world, as `chapter: scene, scene`; drafts are exempt. */
export function scenesWithoutWorld(chapters: { id: string; draft: boolean; scenes: string[] }[], worlds: Record<string, unknown>): string[] {
  return chapters.flatMap((c) => {
    const missing = c.draft ? [] : c.scenes.filter((s) => !(s in worlds));
    return missing.length ? [`${c.id}: ${missing.join(", ")}`] : [];
  });
}

/** `worlds/room-500k.spz` → `worlds/room-500k.1a2b3c4d5e.spz`: the name changes exactly when the content does. */
export function hashedName(path: string, bytes: Uint8Array): string {
  const digest = createHash("sha256").update(bytes).digest("hex").slice(0, 10);
  const dot = path.lastIndexOf(".");
  return dot > path.lastIndexOf("/") ? `${path.slice(0, dot)}.${digest}${path.slice(dot)}` : `${path}.${digest}`;
}

/** What the page needs of a world: everything but the collider, the cut-outs (baked per room) and the hand-placed fractions. */
export function servedWorld(world: WorldSource, splats: string, light?: string): ServedWorld {
  return {
    splats,
    ...(light ? { light } : {}),
    crop: world.crop,
    fovY: world.fovY,
    pitch: world.pitch,
    ...(world.bounds ? { bounds: world.bounds } : {}),
    ...(world.dolly !== undefined ? { dolly: world.dolly } : {}),
    ...(world.camera ? { camera: world.camera } : {}),
    ...(world.anchors ? { placed: Object.keys(world.anchors) } : {}),
  };
}

/** Fewer digits than a float prints: a tenth of a millimetre is far below what a hotspot's glow shows. */
export function rounded(p: { x: number; y: number; z: number }): Point {
  const r = (n: number) => Math.round(n * 1e4) / 1e4 || 0;
  return [r(p.x), r(p.y), r(p.z)];
}

/** The worlds folder inside a Google Drive synced to this Mac. */
const DRIVE_FOLDER = "Mi unidad/Proyectos personales/backups/game-assets/interactive-fiction/marble-worlds";

/**
 * The folder that keeps every world's binaries, one folder per scene
 * (`<scene>/<scene>-{full,500k,100k}.spz`, `<scene>/<scene>-collider.glb`): IF_WORLDS_DIR, else the
 * synced Drive folder of whichever Google account this Mac has. Null when neither is there.
 */
export function worldsDir(env: Record<string, string | undefined> = process.env, home = homedir()): string | null {
  if (env.IF_WORLDS_DIR) return env.IF_WORLDS_DIR;
  const cloud = join(home, "Library/CloudStorage");
  if (!existsSync(cloud)) return null;
  const drives = readdirSync(cloud).filter((name) => name.startsWith("GoogleDrive-")).sort();
  return drives.map((name) => join(cloud, name, DRIVE_FOLDER)).find((dir) => existsSync(dir)) ?? null;
}

/** Where a file the manifest names (`worlds/room-500k.spz`) is in the worlds folder: `room/room-500k.spz`, else flat. */
export function inWorldsDir(path: string): string[] {
  const name = basename(path);
  const scene = /^(.+)-(?:full|500k|100k|collider)\.[^.]+$/.exec(name)?.[1];
  return scene ? [join(scene, name), name] : [name];
}

/** The file a manifest path names: the series' own copy, else the worlds folder's; null when neither has it. */
export function worldFile(art: string, path: string, dir: string | null = worldsDir()): string | null {
  const candidates = [join(art, path), ...(dir ? inWorldsDir(path).map((p) => join(dir, p)) : [])];
  return candidates.find((p) => existsSync(p)) ?? null;
}

export interface PublishedWorlds {
  served: Served;
  problems: string[];
  /** The home-screen icon and manifest written for the series, as served paths. */
  app?: { touchIcon: string; manifest: string };
}

/**
 * Check a series' worlds and write what the page loads of them under `outDir`: the hashed splats
 * and cut-outs, and the icon and manifest when the series has an icon. `prefix` is the series'
 * served folder (`stories/<id>/`); `knownScenes` is every scene id of the series, drafts included.
 * Nothing is written when the manifest has problems.
 */
export async function publishWorlds(
  seriesDir: string,
  outDir: string,
  prefix: string,
  title: string,
  chapters: { id: string; draft: boolean; data: ChapterData }[],
  knownScenes: ReadonlySet<string>,
): Promise<PublishedWorlds> {
  const art = join(seriesDir, "3d");
  const manifest = join(art, "worlds.json");
  if (!existsSync(manifest)) return { served: { worlds: {}, rooms: {} }, problems: [] };
  const worlds = JSON.parse(readFileSync(manifest, "utf8")) as Record<string, WorldSource>;
  const dir = worldsDir();
  const file = (path: string): string | null => worldFile(art, path, dir);
  const sceneIds = (c: { data: ChapterData }) => Object.keys(c.data.scenes?.scenes ?? {});
  const problems = [
    ...worldProblems(worlds, knownScenes, (path) => {
      const found = file(path);
      return found ? statSync(found).size : null;
    }),
    ...scenesWithoutWorld(chapters.map((c) => ({ id: c.id, draft: c.draft, scenes: sceneIds(c) })), worlds).map(
      (c) => `chapter ${c} — no world: a published chapter ships with every scene in 3D (mark it draft to preview it).`,
    ),
  ];
  if (problems.length) return { served: { worlds: {}, rooms: {} }, problems };

  const names = new Map<string, string>();
  const publish = (path: string): string => {
    let name = names.get(path);
    if (!name) {
      const bytes = readFileSync(file(path)!);
      name = hashedName(path, bytes);
      mkdirSync(dirname(join(outDir, name)), { recursive: true });
      writeFileSync(join(outDir, name), bytes);
      names.set(path, name);
    }
    return prefix + name;
  };
  // Baking needs three.js and its loaders, which only a series with worlds should have to load.
  const { bakeRooms } = await import("./bake.ts");
  const served: Served = {
    worlds: Object.fromEntries(
      Object.entries(worlds).map(([id, w]) => {
        const light = lightPath(w);
        const lightFile = light ? file(light) : null;
        const small = lightFile && statSync(lightFile).size <= MAX_FILE_BYTES;
        return [id, servedWorld(w, publish(w.splats), small ? publish(light!) : undefined)];
      }),
    ),
    rooms: await bakeRooms(chapters, worlds, (path) => file(path)!, publish),
  };

  const icon = join(art, "worlds/icon-1024.png");
  if (!existsSync(icon)) return { served, problems };
  for (const size of [180, 192, 512]) await sharp(icon).resize(size, size).png().toFile(join(outDir, `icon-${size}.png`));
  writeFileSync(
    join(outDir, "manifest.webmanifest"),
    JSON.stringify(
      {
        name: title,
        short_name: title,
        display: "fullscreen",
        orientation: "landscape",
        background_color: "#000000",
        theme_color: "#000000",
        start_url: "../../",
        scope: "../../",
        icons: [192, 512].map((s) => ({ src: `icon-${s}.png`, sizes: `${s}x${s}`, type: "image/png" })),
      },
      null,
      2,
    ),
  );
  return { served, problems, app: { touchIcon: `${prefix}icon-180.png`, manifest: `${prefix}manifest.webmanifest` } };
}
