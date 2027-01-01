import { mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { describe, expect, test } from "vitest";
import {
  colliderPath,
  foldersHolding,
  hashedName,
  lightPath,
  lockProblems,
  MAX_FILE_BYTES,
  previewWorlds,
  pinnedPaths,
  pinsFor,
  previewLockKey,
  rounded,
  scenesWithoutWorld,
  servedWorld,
  withPreview,
  sha256,
  swappedRooms,
  worldFile,
  worldProblems,
  worldsDir,
  type ScenePin,
  type WorldSource,
} from "../scripts/worlds.ts";
import { worldsFile, type FigureWhen } from "../src/contract.ts";

/** A room built by tools/worlds/own: drawn from a mesh, which is also what its hotspots are cast onto. */
const meshWorld: WorldSource = { mesh: "worlds/room-mesh.glb", crop: [0.03, 0.06], fovY: 47, pitch: -9, bounds: [-58, 72] };

const world: WorldSource = {
  splats: "worlds/room-500k.spz",
  collider: "worlds/room-collider.glb",
  crop: [0.03, 0.06],
  fovY: 47,
  pitch: -9,
  bounds: [-58, 72],
  figures: [{ image: "worlds/someone.png", rect: [10, 20, 30, 40] }],
  anchors: { Mirror: [0.5, 0.3], Door: [0.8, 0.5] },
};

describe("what the site serves of a series' worlds", () => {
  test("a world file is named by its content: the same bytes the same name, other bytes another", () => {
    const a = hashedName("worlds/room-500k.spz", new Uint8Array([1, 2, 3]));
    expect(a).toMatch(/^worlds\/room-500k\.[0-9a-f]{10}\.spz$/);
    expect(hashedName("worlds/room-500k.spz", new Uint8Array([1, 2, 3]))).toBe(a);
    expect(hashedName("worlds/room-500k.spz", new Uint8Array([1, 2, 4]))).not.toBe(a);
    expect(hashedName("worlds.v2/room", new Uint8Array([1]))).toMatch(/^worlds\.v2\/room\.[0-9a-f]{10}$/);
  });

  test("the page gets a world's camera and splats, never its collider, cut-out rectangles or hand-placed fractions", () => {
    const served = servedWorld(world, "worlds/room-500k.0123456789.spz");
    expect(served).toEqual({
      splats: "worlds/room-500k.0123456789.spz",
      crop: [0.03, 0.06],
      fovY: 47,
      pitch: -9,
      bounds: [-58, 72],
      placed: ["Mirror", "Door"],
    });
    expect(JSON.stringify(served)).not.toContain("collider");
    expect(servedWorld({ ...world, anchors: undefined, dolly: 0 }, "s").placed).toBeUndefined();
    expect(servedWorld({ ...world, dolly: 0 }, "s").dolly).toBe(0);
  });

  test("a world's light splats are the file it names, else its splats' name at 100k, and are served only when there", () => {
    expect(lightPath(world)).toBe("worlds/room-100k.spz");
    expect(lightPath({ splats: "worlds/room.spz" })).toBeUndefined();
    expect(lightPath({ splats: "worlds/room-500k.spz", light: "elsewhere/small.spz" })).toBe("elsewhere/small.spz");
    expect(servedWorld(world, "full.spz", "light.spz").light).toBe("light.spz");
    expect("light" in servedWorld(world, "full.spz")).toBe(false);
  });

  test("a mesh room is served as its mesh, with the light mesh named like it, and is its own collider", () => {
    expect(servedWorld(meshWorld, "worlds/room-mesh.0123456789.glb", "worlds/room-mesh-light.abcdef0123.glb")).toEqual({
      mesh: "worlds/room-mesh.0123456789.glb",
      light: "worlds/room-mesh-light.abcdef0123.glb",
      crop: [0.03, 0.06],
      fovY: 47,
      pitch: -9,
      bounds: [-58, 72],
    });
    expect(lightPath(meshWorld)).toBe("worlds/room-mesh-light.glb");
    expect(lightPath({ mesh: "worlds/room.glb" })).toBeUndefined();
    expect(colliderPath(meshWorld)).toBe("worlds/room-mesh.glb");
    expect(colliderPath(world)).toBe("worlds/room-collider.glb");
    expect(colliderPath({ ...meshWorld, collider: "worlds/other.glb" })).toBe("worlds/other.glb");
  });

  test("a baked place keeps a tenth of a millimetre", () => {
    expect(rounded({ x: 1.234567, y: -0.00004, z: 2 })).toEqual([1.2346, 0, 2]);
  });
});

describe("where a world's files are read from", () => {
  test("the worlds folder is IF_WORLDS_DIR, else the Drive folder synced to this machine, else none", () => {
    const home = mkdtempSync(join(tmpdir(), "if-home-"));
    expect(worldsDir({}, home)).toBeNull();
    const drive = join(home, "Library/CloudStorage/GoogleDrive-someone@example.com/Mi unidad/Proyectos personales/backups/game-assets/interactive-fiction");
    mkdirSync(drive, { recursive: true });
    expect(worldsDir({}, home)).toBe(drive);
    expect(worldsDir({ IF_WORLDS_DIR: "/elsewhere" }, home)).toBe("/elsewhere");
  });

  test("a file is the series' own copy, else the worlds folder's: in the folder its scene is pinned to, else wherever its scene's folder holds it", () => {
    const root = mkdtempSync(join(tmpdir(), "if-worlds-"));
    const [art, dir] = [join(root, "3d"), join(root, "kept")];
    mkdirSync(join(art, "worlds"), { recursive: true });
    for (const folder of ["first/room", "second/room", "hall"]) mkdirSync(join(dir, folder), { recursive: true });
    writeFileSync(join(art, "worlds/room-500k.spz"), "author");
    writeFileSync(join(dir, "first/room/room-500k.spz"), "kept");
    writeFileSync(join(dir, "first/room/room-100k.spz"), "first");
    writeFileSync(join(dir, "second/room/room-100k.spz"), "second");
    writeFileSync(join(dir, "hall/hall-collider.glb"), "flat");
    writeFileSync(join(dir, "second/room/room.spz"), "named otherwise");

    expect(foldersHolding(dir, "worlds/room-100k.spz")).toEqual(["first/room", "second/room"]);
    expect(foldersHolding(dir, "worlds/room-500k.spz")).toEqual(["first/room"]);
    expect(foldersHolding(dir, "worlds/hall-collider.glb")).toEqual(["hall"]);
    expect(foldersHolding(dir, "worlds/someone-cutout.png")).toEqual([]);
    expect(foldersHolding(dir, "worlds/room.spz")).toEqual([]);
    expect(foldersHolding(dir, "worlds/room.spz", "room")).toEqual(["second/room"]);
    expect(worldFile(art, "worlds/room.spz", dir, "second/room")).toBe(join(dir, "second/room/room.spz"));
    expect(foldersHolding(join(root, "gone"), "worlds/room-100k.spz")).toEqual([]);

    expect(worldFile(art, "worlds/room-500k.spz", dir)).toBe(join(art, "worlds/room-500k.spz"));
    expect(worldFile(art, "worlds/room-100k.spz", dir)).toBe(join(dir, "first/room/room-100k.spz"));
    expect(worldFile(art, "worlds/room-100k.spz", dir, "second/room")).toBe(join(dir, "second/room/room-100k.spz"));
    expect(worldFile(art, "worlds/room-100k.spz", dir, "third/room")).toBeNull();
    expect(worldFile(art, "worlds/room-100k.spz", null)).toBeNull();
    expect(worldFile(art, "worlds/attic-500k.spz", dir)).toBeNull();

    // A mesh room's files are named after its scene too, and a picture painted for a world is kept apart.
    mkdirSync(join(dir, "own-worlds/room"), { recursive: true });
    mkdirSync(join(dir, "pictures"));
    writeFileSync(join(dir, "own-worlds/room/room-mesh.glb"), "built");
    writeFileSync(join(dir, "own-worlds/room/room-mesh-light.glb"), "built");
    writeFileSync(join(dir, "pictures/room-inside.jpg"), "painted");
    expect(foldersHolding(dir, "worlds/room-mesh.glb")).toEqual(["own-worlds/room"]);
    expect(foldersHolding(dir, "worlds/room-mesh-light.glb")).toEqual(["own-worlds/room"]);
    expect(worldFile(art, "worlds/room-mesh.glb", dir)).toBe(join(dir, "own-worlds/room/room-mesh.glb"));
    expect(worldFile(art, "worlds/room-inside.jpg", dir)).toBe(join(dir, "pictures/room-inside.jpg"));
  });

  test("the rooms to try are IF_WORLDS_PREVIEW's, and take the place of the series' own scene by scene", () => {
    const dir = mkdtempSync(join(tmpdir(), "if-preview-"));
    expect(previewWorlds({}, dir)).toBeNull();
    expect(() => previewWorlds({ IF_WORLDS_PREVIEW: "own" }, dir)).toThrow(/no worlds file/);
    expect(() => previewWorlds({ IF_WORLDS_PREVIEW: "own" }, null)).toThrow(/IF_WORLDS_DIR/);
    mkdirSync(join(dir, "own-worlds"));
    writeFileSync(join(dir, "own-worlds/worlds.json"), JSON.stringify({ room: meshWorld, elsewhere: meshWorld }));
    const preview = previewWorlds({ IF_WORLDS_PREVIEW: "own" }, dir)!;
    expect(previewWorlds({ IF_WORLDS_PREVIEW: join(dir, "own-worlds/worlds.json") }, null)).toEqual(preview);

    // Only a scene the series already shows in 3D is swapped; the rest keep their own world.
    expect(withPreview({ room: world, bath: world }, preview)).toEqual({ room: meshWorld, bath: world });
    expect(withPreview({ bath: world }, preview)).toBeNull();
    expect(worldsFile("samantha")).toBe("samantha/worlds.json");
    expect(worldsFile("samantha", "preview")).toBe("samantha/worlds.preview.json");
  });
});

describe("the worlds a build is pinned to", () => {
  const digests: Record<string, string> = {
    "worlds/room-500k.spz": sha256(Buffer.from("splats")),
    "worlds/room-100k.spz": sha256(Buffer.from("light")),
    "worlds/room-collider.glb": sha256(Buffer.from("collider")),
  };
  const digest = (_scene: string, path: string) => digests[path] ?? null;
  const pin: ScenePin = {
    folder: "first/room",
    files: { "room-100k.spz": digests["worlds/room-100k.spz"], "room-500k.spz": digests["worlds/room-500k.spz"], "room-collider.glb": digests["worlds/room-collider.glb"] },
  };

  test("worlds that are the ones pinned pass, with or without light splats", () => {
    expect(lockProblems({ room: pin }, { room: world }, digest)).toEqual([]);
    const { "room-100k.spz": _, ...noLight } = pin.files;
    expect(lockProblems({ room: { ...pin, files: noLight } }, { room: world }, (scene, path) => (path.includes("100k") ? null : digest(scene, path)))).toEqual([]);
    expect(lockProblems(undefined, {}, digest)).toEqual([]);
  });

  test("a pinned file that is missing, or is not the one pinned, is named", () => {
    const problems = lockProblems({ room: pin }, { room: world }, (scene, path) => (path.includes("100k") ? null : path.includes("collider") ? sha256(Buffer.from("another collider")) : digest(scene, path)));
    expect(problems).toHaveLength(2);
    expect(problems[1]).toBe('room: file "room-100k.spz" is pinned and missing (worlds folder: first/room).');
    expect(problems[0]).toMatch(/^room: file "room-collider.glb" is not the one pinned \(sha256 [0-9a-f]{12}…, pinned [0-9a-f]{12}…\)\.$/);
  });

  test("a world or a file nobody pinned, and a pin the series no longer has, are named", () => {
    const { "room-100k.spz": _, ...noLight } = pin.files;
    const problems = lockProblems({ room: { ...pin, files: { ...noLight, "room-full.spz": "0".repeat(64) } }, attic: pin }, { room: world, hall: world }, digest);
    expect(problems.map((p) => p.replace(/ — run .*$/, ""))).toEqual([
      'room: file "room-100k.spz" is not pinned',
      'room: file "room-full.spz" is pinned and the world does not name it',
      "hall: not pinned in worlds.lock.json",
      "attic: pinned, and the series has no world of this name",
    ]);
    expect(lockProblems(undefined, { room: world }, digest)).toHaveLength(1);
  });

  test("a mesh room is pinned by its mesh and its light mesh, and a series' preview rooms are pinned beside its own", () => {
    expect(pinnedPaths(world)).toEqual({ always: ["worlds/room-500k.spz", "worlds/room-collider.glb"], light: "worlds/room-100k.spz" });
    expect(pinnedPaths(meshWorld)).toEqual({ always: ["worlds/room-mesh.glb"], light: "worlds/room-mesh-light.glb" });
    const pin: ScenePin = { folder: "own-worlds/room", files: { "room-mesh.glb": "a", "room-mesh-light.glb": "b" } };
    const digest = (_scene: string, path: string) => (path.endsWith("-light.glb") ? "b" : "a");
    expect(lockProblems({ room: pin }, { room: meshWorld }, digest)).toEqual([]);
    expect(lockProblems({ room: pin }, { room: meshWorld }, () => "other")).toHaveLength(2);
    expect(lockProblems(undefined, { room: meshWorld }, digest)[0]).toMatch(/^room: not pinned/);
    // The preview's pins live under a key of their own, and cover only the rooms that would be swapped in.
    expect(previewLockKey("samantha")).toBe("samantha:preview");
    expect(swappedRooms({ room: world, bath: world }, { room: meshWorld, elsewhere: meshWorld })).toEqual({ room: meshWorld });
  });

  test("pinning records each scene's folder and the sha256 of what a build reads, and keeps the folder a scene was pinned to", () => {
    const held: Record<string, string[]> = { "worlds/room-500k.spz": ["first/room", "second/room"], "worlds/room-100k.spz": ["first/room", "second/room"], "worlds/room-collider.glb": ["first/room", "second/room"] };
    const locate = (_scene: string, path: string) => ({ folders: held[path] ?? [], sha256: (folder: string) => `${folder}:${path}` });
    const pins = pinsFor({ room: world }, { room: { folder: "second/room", files: {} } }, locate);
    expect(pins).toEqual({
      room: {
        folder: "second/room",
        files: { "room-100k.spz": "second/room:worlds/room-100k.spz", "room-500k.spz": "second/room:worlds/room-500k.spz", "room-collider.glb": "second/room:worlds/room-collider.glb" },
      },
    });
    expect(() => pinsFor({ room: world }, undefined, locate)).toThrow(/several folders \(first\/room, second\/room\)/);

    const one = (_scene: string, path: string) => ({ folders: path.includes("100k") ? [] : ["first/room"], sha256: () => "x" });
    expect(pinsFor({ room: world }, undefined, one)).toEqual({ room: { folder: "first/room", files: { "room-500k.spz": "x", "room-collider.glb": "x" } } });
    expect(() => pinsFor({ room: world }, undefined, (_scene, path) => ({ folders: path.includes("collider") ? [] : ["first/room"], sha256: () => "x" }))).toThrow(/room-collider.glb not in the worlds folder/);
  });
});

describe("worlds checked against the story", () => {
  const sizes: Record<string, number> = {
    "worlds/room-500k.spz": 7_500_000,
    "worlds/room-collider.glb": 30 * 2 ** 20,
    "worlds/someone.png": 900_000,
    "worlds/room-mesh.glb": 8_000_000,
    "worlds/huge-mesh.glb": MAX_FILE_BYTES + 1,
  };
  const size = (path: string) => sizes[path] ?? null;

  test("a cut-out that depends on the story names passages and a variable its chapters have, and the values it shows with", () => {
    const image = "worlds/someone.png";
    const rect: [number, number, number, number] = [10, 20, 30, 40];
    const story = { passages: new Set(["Hall"]), variables: new Set(["state"]) };
    const problems = (when: FigureWhen) => worldProblems({ room: { ...world, figures: [{ image, rect, when }] } }, new Set(["room"]), size, story);
    expect(problems({ passages: ["Hall"], variable: "$state's who", is: ["here"] })).toEqual([]);
    expect(problems({ except: ["Attic"] })).toEqual([`room: cut-out "${image}" names a passage no chapter has, "Attic".`]);
    expect(problems({ variable: "mood", is: ["calm"] })).toEqual([`room: cut-out "${image}" reads a variable no chapter sets, "mood".`]);
    for (const when of [{ variable: "state" }, { is: ["here"] }, { variable: "state", is: [] }]) {
      expect(problems(when)).toEqual([`room: cut-out "${image}" needs a variable and the values it shows with.`]);
    }
  });

  test("a world naming a missing scene, a missing file, a file over 25 MiB or a cut-out without a rectangle is an error", () => {
    // A collider may be any size: it is read at build and never served.
    expect(worldProblems({ room: world }, new Set(["room"]), size)).toEqual([]);

    const problems = worldProblems(
      {
        attic: world,
        room: { ...world, splats: "worlds/gone.spz", figures: [{ image: "worlds/someone.png" }] },
        hall: { ...world, splats: "worlds/huge.spz", light: "worlds/no-light.spz" },
      },
      new Set(["room", "hall"]),
      (path) => (path === "worlds/huge.spz" ? MAX_FILE_BYTES + 1 : size(path)),
    );
    expect(problems).toEqual([
      "attic: no chapter has a scene of this name.",
      'room: file "worlds/gone.spz" not found.',
      'room: cut-out "worlds/someone.png" has no rectangle.',
      'hall: file "worlds/huge.spz" is over 25 MiB, which the host refuses.',
      'hall: file "worlds/no-light.spz" not found.',
    ]);
  });

  test("a world is drawn from splats or from a mesh, never both or neither, and a served mesh is held to the host's limit", () => {
    expect(worldProblems({ room: meshWorld }, new Set(["room"]), size)).toEqual([]);
    const { collider: _, ...bare } = world;
    expect(
      worldProblems(
        {
          both: { ...world, mesh: "worlds/room-mesh.glb" },
          neither: { crop: [0, 0], fovY: 47, pitch: 0 },
          bare,
          huge: { ...meshWorld, mesh: "worlds/huge-mesh.glb" },
        },
        new Set(["both", "neither", "bare", "huge"]),
        size,
      ),
    ).toEqual([
      "both: names both splats and a mesh; a room is drawn from one.",
      "neither: names neither splats nor a mesh.",
      "bare: splats need a collider to cast the hotspots onto.",
      'huge: file "worlds/huge-mesh.glb" is over 25 MiB, which the host refuses.',
    ]);
  });

  test("a published chapter with a scene that has no world is named", () => {
    const worlds = { room: world, bath: world };
    const chapters = [
      { id: "01", draft: false, scenes: ["room", "bath"] },
      { id: "02", draft: false, scenes: ["room", "hall", "attic"] },
      { id: "03", draft: true, scenes: ["cellar"] },
      { id: "04", draft: false, scenes: [] },
    ];
    expect(scenesWithoutWorld(chapters, worlds)).toEqual(["02: hall, attic"]);
    expect(scenesWithoutWorld(chapters.slice(0, 1), worlds)).toEqual([]);
  });
});
