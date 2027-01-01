/**
 * A series' 3D rooms, from its `3d/worlds.json` to what the site serves: the
 * manifest checked against the story, each binary under a name that carries a
 * digest of its content so it can be cached for good, and the places of every
 * hotspot and cut-out worked out here, so the page never downloads a collider
 * mesh. A series with no `3d/worlds.json` serves an empty manifest.
 *
 * A file the manifest names is read from the series' `3d/` folder, else from
 * the worlds folder (IF_WORLDS_DIR, by default the owner's synced Drive
 * folder): `marble-worlds/` keeps every World Labs world at full, 500k and
 * 100k with its collider, `own-worlds/` the rooms built by `tools/worlds/own`.
 * Which worlds those are is pinned in this package's `worlds.lock.json`: per
 * scene, its folder in the worlds folder and the sha256 of each file a build
 * reads. A build stops when a file is missing or is not the one pinned.
 */

import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readdirSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { basename, dirname, join } from "node:path";
import type { ChapterData, FigureWhen, Point, Served, ServedWorld } from "../src/contract.ts";
import { addressOf } from "../src/engine/address.ts";

/** A world as `worlds.json` in the series' `3d/` folder describes it. */
export interface WorldSource {
  /** The room as Gaussian splats; a world has these or a `mesh`. */
  splats?: string;
  /** The room as a textured mesh (`tools/worlds/own`), in place of splats. */
  mesh?: string;
  /** The light file; by default the one named like `splats` with `-100k` for `-500k`, or like `mesh` with `-mesh-light`, when it exists. */
  light?: string;
  /** The mesh the hotspots and cut-outs are cast onto; a mesh room is its own collider. */
  collider?: string;
  crop: [number, number];
  fovY: number;
  pitch: number;
  bounds?: [number, number];
  figures?: { image: string; rect?: [number, number, number, number]; when?: FigureWhen }[];
  dolly?: number;
  camera?: Point;
  anchors?: Record<string, [number, number]>;
}

/** Every passage and every variable of a series' chapters. */
export interface StoryNames {
  passages: ReadonlySet<string>;
  variables: ReadonlySet<string>;
}

/** The host refuses a larger file. */
export const MAX_FILE_BYTES = 25 * 2 ** 20;

/** The file the page draws the room from: its mesh, else its splats. */
export function roomPath(world: Pick<WorldSource, "splats" | "mesh">): string | undefined {
  return world.mesh ?? world.splats;
}

/** The mesh a world's hotspots are cast onto: its collider, else the mesh it is drawn from. */
export function colliderPath(world: Pick<WorldSource, "collider" | "mesh">): string | undefined {
  return world.collider ?? world.mesh;
}

/** Where a world's light file is looked for: the path it names, else its splats' name at 100k or its mesh's name with `-mesh-light`. */
export function lightPath(world: Pick<WorldSource, "splats" | "mesh" | "light">): string | undefined {
  if (world.light) return world.light;
  const full = roomPath(world);
  if (!full) return undefined;
  const light = world.mesh ? full.replace(/-mesh(\.[^./]+)$/, "-mesh-light$1") : full.replace(/-500k(\.[^./]+)$/, "-100k$1");
  return light === full ? undefined : light;
}

/**
 * Problems in a worlds manifest, by scene. `scenes` is every scene id some chapter of the series
 * has, `size` gives a file's bytes, or null when it is missing, and `story` is what a cut-out may name.
 */
export function worldProblems(worlds: Record<string, WorldSource>, scenes: ReadonlySet<string>, size: (path: string) => number | null, story?: StoryNames): string[] {
  const problems: string[] = [];
  for (const [id, world] of Object.entries(worlds)) {
    if (!scenes.has(id)) problems.push(`${id}: no chapter has a scene of this name.`);
    if (world.splats && world.mesh) problems.push(`${id}: names both splats and a mesh; a room is drawn from one.`);
    const room = roomPath(world);
    const collider = colliderPath(world);
    if (!room) problems.push(`${id}: names neither splats nor a mesh.`);
    else if (!collider) problems.push(`${id}: splats need a collider to cast the hotspots onto.`);
    const files = [...new Set([room, collider, world.light, ...(world.figures ?? []).map((f) => f.image)].filter((path) => path !== undefined))];
    for (const path of files) {
      const bytes = path ? size(path) : null;
      if (bytes === null) problems.push(`${id}: file "${path}" not found.`);
      else if (bytes > MAX_FILE_BYTES && (path !== collider || path === room)) problems.push(`${id}: file "${path}" is over 25 MiB, which the host refuses.`);
    }
    for (const f of world.figures ?? []) {
      if (!Array.isArray(f.rect) || f.rect.length !== 4) problems.push(`${id}: cut-out "${f.image}" has no rectangle.`);
      const { variable, is } = f.when ?? {};
      if ((variable === undefined) !== (is === undefined) || is?.length === 0) problems.push(`${id}: cut-out "${f.image}" needs a variable and the values it shows with.`);
      if (variable !== undefined && story && !story.variables.has(addressOf(variable).variable)) problems.push(`${id}: cut-out "${f.image}" reads a variable no chapter sets, "${variable}".`);
      for (const p of [...(f.when?.passages ?? []), ...(f.when?.except ?? [])]) if (story && !story.passages.has(p)) problems.push(`${id}: cut-out "${f.image}" names a passage no chapter has, "${p}".`);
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

/**
 * What the page needs of a world: everything but the collider, the cut-outs (baked per room) and the
 * hand-placed fractions. `file` is the served name of its mesh, or of its splats.
 */
export function servedWorld(world: WorldSource, file: string, light?: string): ServedWorld {
  return {
    ...(world.mesh ? { mesh: file } : { splats: file }),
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
const DRIVE_FOLDER = "Mi unidad/Proyectos personales/backups/game-assets/interactive-fiction";

/** Inside the worlds folder: the World Labs worlds, the rooms built by `tools/worlds/own`, and the pictures painted for a world. */
export const MARBLE_WORLDS = "marble-worlds";
export const OWN_WORLDS = "own-worlds";
export const WORLD_PICTURES = "pictures";

/**
 * The folder that keeps every world's binaries: a folder per generator, and in it one per scene
 * (`marble-worlds/<scene>/<scene>-{full,500k,100k}.spz` and `-collider.glb`,
 * `own-worlds/<scene>/<scene>-mesh.glb` and `-mesh-light.glb`). It is
 * IF_WORLDS_DIR, else the synced Drive folder of whichever Google account this Mac has, found by
 * listing the synced drives. Null when neither is there.
 */
export function worldsDir(env: Record<string, string | undefined> = process.env, home = homedir()): string | null {
  if (env.IF_WORLDS_DIR) return env.IF_WORLDS_DIR;
  const cloud = join(home, "Library/CloudStorage");
  if (!existsSync(cloud)) return null;
  const drives = readdirSync(cloud).filter((name) => name.startsWith("GoogleDrive-")).sort();
  return drives.map((name) => join(cloud, name, DRIVE_FOLDER)).find((dir) => existsSync(dir)) ?? null;
}

/**
 * The folders of the worlds folder `dir` that hold the file a manifest path names
 * (`worlds/room-500k.spz`), relative to it and sorted: a scene's folder, straight in `dir` or
 * under a generator's (`marble-worlds/room`, `own-worlds/room`). The scene is the one the file is
 * named after and, when given, the one asking — a generator may name its files otherwise.
 */
export function foldersHolding(dir: string, path: string, scene?: string): string[] {
  const name = basename(path);
  const named = /^(.+)-(?:full|500k|100k|collider|mesh-light|mesh|splats)\.[^.]+$/.exec(name)?.[1];
  const scenes = [...new Set([named, scene].filter((x): x is string => !!x))];
  if (!scenes.length || !existsSync(dir)) return [];
  const generators = readdirSync(dir, { withFileTypes: true }).filter((d) => d.isDirectory() && !d.name.startsWith(".")).map((d) => d.name);
  const folders = scenes.flatMap((x) => [x, ...generators.map((g) => join(g, x))]);
  return [...new Set(folders)].filter((folder) => existsSync(join(dir, folder, name))).sort();
}

/**
 * The file a manifest path names: the series' own copy, else the worlds folder's — in `folder`
 * when the scene's is known (its pin), else wherever its scene's folder holds it, else among the
 * pictures painted for a world. Null when none has it.
 */
export function worldFile(art: string, path: string, dir: string | null = worldsDir(), folder?: string): string | null {
  const name = basename(path);
  const kept = !dir ? [] : folder ? [join(dir, folder, name)] : [...foldersHolding(dir, path).map((f) => join(dir, f, name)), join(dir, WORLD_PICTURES, name)];
  return [join(art, path), ...kept].find((p) => existsSync(p)) ?? null;
}

/** One scene's pin: its folder in the worlds folder, and the sha256 of each of its files a build reads, by name. */
export interface ScenePin {
  folder: string;
  files: Record<string, string>;
}

/** `worlds.lock.json`: series → scene → pin. */
export type WorldsLock = Record<string, Record<string, ScenePin>>;

export const LOCK_FILE = new URL("../worlds.lock.json", import.meta.url).pathname;

export function readLock(path = LOCK_FILE): WorldsLock {
  return existsSync(path) ? (JSON.parse(readFileSync(path, "utf8")) as WorldsLock) : {};
}

export function sha256(bytes: Uint8Array): string {
  return createHash("sha256").update(bytes).digest("hex");
}

/**
 * The files of a world that a build reads and a pin covers: what the room is drawn from (splats, or
 * a mesh) and what its hotspots are cast onto (a collider, or that same mesh), then the light file
 * where the world can have one.
 */
export function pinnedPaths(world: WorldSource): { always: string[]; light?: string } {
  const always = [roomPath(world), colliderPath(world)].filter((path): path is string => !!path);
  return { always: [...new Set(always)], light: lightPath(world) };
}

/** The key of `worlds.lock.json` that pins a series' preview rooms, beside the series' own under its id. */
export function previewLockKey(series: string): string {
  return `${series}:preview`;
}

const REFRESH = "run `npm run worlds:lock` once the worlds folder holds the worlds this code is meant for";

/**
 * Where a series' worlds differ from their pins: a world or a file with no pin, a pinned file that
 * is missing or is not the one pinned, and a pin for a world or a file the series no longer has.
 * `digest` gives the sha256 of the file a build would read for a manifest path of a scene, or
 * null when there is none.
 */
export function lockProblems(pins: Record<string, ScenePin> | undefined, worlds: Record<string, WorldSource>, digest: (scene: string, path: string) => string | null): string[] {
  const problems: string[] = [];
  for (const [id, world] of Object.entries(worlds)) {
    const pin = pins?.[id];
    if (!pin) {
      problems.push(`${id}: not pinned in worlds.lock.json — ${REFRESH}.`);
      continue;
    }
    const { always, light } = pinnedPaths(world);
    const expected = new Set<string>();
    for (const path of [...always, ...(light ? [light] : [])]) {
      const name = basename(path);
      const found = digest(id, path);
      if (!(name in pin.files)) {
        // A world without light splats is whole; one whose light splats nobody pinned is not the world pinned.
        if (path !== light || found !== null) problems.push(`${id}: file "${name}" is not pinned — ${REFRESH}.`);
        continue;
      }
      expected.add(name);
      if (found === null) problems.push(`${id}: file "${name}" is pinned and missing (worlds folder: ${pin.folder}).`);
      else if (found !== pin.files[name]) problems.push(`${id}: file "${name}" is not the one pinned (sha256 ${found.slice(0, 12)}…, pinned ${pin.files[name].slice(0, 12)}…).`);
    }
    for (const name of Object.keys(pin.files)) {
      if (!expected.has(name)) problems.push(`${id}: file "${name}" is pinned and the world does not name it — ${REFRESH}.`);
    }
  }
  for (const id of Object.keys(pins ?? {})) {
    if (!(id in worlds)) problems.push(`${id}: pinned, and the series has no world of this name — ${REFRESH}.`);
  }
  return problems;
}

/**
 * A series' pins as the worlds folder holds its worlds now. `locate` gives, for a manifest path of
 * a scene, the folders of the worlds folder that hold the file and its sha256 there (the same in
 * each, or it throws). A scene keeps the folder it was pinned to while its files are still there.
 * Throws on a file the worlds folder lacks, and on files found in several folders with no pin to
 * choose by.
 */
export function pinsFor(
  worlds: Record<string, WorldSource>,
  previous: Record<string, ScenePin> | undefined,
  locate: (scene: string, path: string) => { folders: string[]; sha256: (folder: string) => string },
): Record<string, ScenePin> {
  const pins: Record<string, ScenePin> = {};
  for (const id of Object.keys(worlds).sort()) {
    const { always, light } = pinnedPaths(worlds[id]);
    const found = [...always, ...(light ? [light] : [])].map((path) => ({ path, ...locate(id, path) }));
    const needed = found.filter((f) => f.path !== light || f.folders.length);
    const missing = needed.filter((f) => !f.folders.length);
    if (missing.length) throw new Error(`${id}: ${missing.map((f) => basename(f.path)).join(", ")} not in the worlds folder: put the world there first.`);
    const shared = needed.reduce<string[]>((common, f) => common.filter((folder) => f.folders.includes(folder)), needed[0].folders);
    const was = previous?.[id]?.folder;
    const folder = was !== undefined && shared.includes(was) ? was : shared.length === 1 ? shared[0] : undefined;
    if (folder === undefined) {
      throw new Error(
        shared.length
          ? `${id}: its files are in several folders (${shared.join(", ")}): set its "folder" in worlds.lock.json to the one this code is meant for, and run again.`
          : `${id}: its files are not together in one folder of the worlds folder.`,
      );
    }
    pins[id] = { folder, files: Object.fromEntries(needed.map((f) => [basename(f.path), f.sha256(folder)]).sort(([a], [b]) => a.localeCompare(b))) };
  }
  return pins;
}

/**
 * The rooms to try in place of a series' own, by scene, from IF_WORLDS_PREVIEW: a `worlds.json` of
 * whole entries, or `own` for the one `tools/worlds/own` keeps in the worlds folder. Null when unset.
 */
export function previewWorlds(env: Record<string, string | undefined> = process.env, dir: string | null = worldsDir(env)): Record<string, WorldSource> | null {
  const named = env.IF_WORLDS_PREVIEW;
  if (!named) return null;
  const path = named === "own" ? dir && join(dir, OWN_WORLDS, "worlds.json") : named;
  if (!path || !existsSync(path)) throw new Error(`IF_WORLDS_PREVIEW: no worlds file at ${path ?? "the worlds folder (set IF_WORLDS_DIR)"}.`);
  return JSON.parse(readFileSync(path, "utf8")) as Record<string, WorldSource>;
}

/** The preview's entries for the scenes a series shows in 3D: the rooms that would take their place. */
export function swappedRooms(worlds: Record<string, WorldSource>, preview: Record<string, WorldSource>): Record<string, WorldSource> {
  return Object.fromEntries(Object.entries(preview).filter(([id]) => id in worlds));
}

/** A series' worlds with the preview's entry in place of each scene both have. */
export function withPreview(worlds: Record<string, WorldSource>, preview: Record<string, WorldSource>): Record<string, WorldSource> | null {
  const swapped = swappedRooms(worlds, preview);
  return Object.keys(swapped).length ? { ...worlds, ...swapped } : null;
}

export interface PublishedWorlds {
  served: Served;
  /** The same series with the preview rooms in place of its own, when IF_WORLDS_PREVIEW names any of its scenes. */
  preview?: Served;
  problems: string[];
}

/**
 * Check a series' worlds and write what the page loads of them under `outDir`: the hashed splats
 * and cut-outs. `prefix` is the series'
 * served folder (`stories/<id>/`); `knownScenes` is every scene id of the series, drafts included;
 * `pins` is the series' entry of `worlds.lock.json`, and `previewPins` the one of its preview rooms.
 * Nothing is written when the manifest has problems, or when a world is not the one pinned.
 */
export async function publishWorlds(
  seriesDir: string,
  outDir: string,
  prefix: string,
  chapters: { id: string; draft: boolean; data: ChapterData }[],
  knownScenes: ReadonlySet<string>,
  pins: Record<string, ScenePin> | undefined,
  previewPins?: Record<string, ScenePin>,
  story?: StoryNames,
): Promise<PublishedWorlds> {
  const art = join(seriesDir, "3d");
  const manifest = join(art, "worlds.json");
  if (!existsSync(manifest)) return { served: { worlds: {}, rooms: {} }, problems: [] };
  const worlds = JSON.parse(readFileSync(manifest, "utf8")) as Record<string, WorldSource>;
  const dir = worldsDir();
  const overlay = previewWorlds(process.env, dir);
  const swapped = overlay ? swappedRooms(worlds, overlay) : {};
  const previewed = overlay && withPreview(worlds, overlay);
  const folders = new Map<string, string>();
  for (const [all, from] of [[worlds, pins], [swapped, previewPins]] as const) {
    for (const [id, w] of Object.entries(all)) {
      const folder = from?.[id]?.folder;
      const { always, light } = pinnedPaths(w);
      for (const path of [...always, light]) if (path && folder) folders.set(path, folder);
    }
  }
  const file = (path: string): string | null => worldFile(art, path, dir, folders.get(path));
  const sceneIds = (c: { data: ChapterData }) => Object.keys(c.data.scenes?.scenes ?? {});
  const size = (path: string) => {
    const found = file(path);
    return found ? statSync(found).size : null;
  };
  const problems = [
    ...worldProblems(worlds, knownScenes, size, story),
    ...(previewed ? worldProblems(previewed, knownScenes, size, story).map((p) => `preview — ${p}`) : []),
    ...scenesWithoutWorld(chapters.map((c) => ({ id: c.id, draft: c.draft, scenes: sceneIds(c) })), worlds).map(
      (c) => `chapter ${c} — no world: a published chapter ships with every scene in 3D (mark it draft to preview it).`,
    ),
  ];
  if (!problems.length) {
    const digests = new Map<string, string | null>();
    const digest = (_scene: string, path: string): string | null => {
      if (!digests.has(path)) {
        const found = file(path);
        digests.set(path, found ? sha256(readFileSync(found)) : null);
      }
      return digests.get(path)!;
    };
    problems.push(...lockProblems(pins, worlds, digest));
    // What `?rooms=preview` shows is served too, so it is held to its pins like the rest.
    if (previewed) problems.push(...lockProblems(previewPins, swapped, digest).map((p) => `preview — ${p}`));
  }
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
  // A world of a chapter left out is checked with the rest and not published.
  const shown = new Set(chapters.flatMap(sceneIds));
  // Baking needs three.js and its loaders, which only a series with worlds should have to load.
  const { bakeRooms } = await import("./bake.ts");
  const serve = async (all: Record<string, WorldSource>): Promise<Served> => ({
    worlds: Object.fromEntries(
      Object.entries(all).filter(([id]) => shown.has(id)).map(([id, w]) => {
        const light = lightPath(w);
        const lightFile = light ? file(light) : null;
        const small = lightFile && statSync(lightFile).size <= MAX_FILE_BYTES;
        return [id, servedWorld(w, publish(roomPath(w)!), small ? publish(light!) : undefined)];
      }),
    ),
    rooms: await bakeRooms(chapters, all, (path) => file(path)!, publish),
  });
  const served = await serve(worlds);
  const preview = previewed ? await serve(previewed) : undefined;

  return { served, preview, problems };
}
