import { mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { describe, expect, test } from "vitest";
import {
  hashedName,
  inWorldsDir,
  lightPath,
  MAX_FILE_BYTES,
  rounded,
  scenesWithoutWorld,
  servedWorld,
  worldFile,
  worldProblems,
  worldsDir,
  type WorldSource,
} from "../scripts/worlds.ts";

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

  test("a baked place keeps a tenth of a millimetre", () => {
    expect(rounded({ x: 1.234567, y: -0.00004, z: 2 })).toEqual([1.2346, 0, 2]);
  });
});

describe("where a world's files are read from", () => {
  test("the worlds folder is IF_WORLDS_DIR, else the Drive folder synced to this machine, else none", () => {
    const home = mkdtempSync(join(tmpdir(), "if-home-"));
    expect(worldsDir({}, home)).toBeNull();
    const drive = join(home, "Library/CloudStorage/GoogleDrive-someone@example.com/Mi unidad/Proyectos personales/backups/game-assets/interactive-fiction/marble-worlds");
    mkdirSync(drive, { recursive: true });
    expect(worldsDir({}, home)).toBe(drive);
    expect(worldsDir({ IF_WORLDS_DIR: "/elsewhere" }, home)).toBe("/elsewhere");
  });

  test("a file is the series' own copy, else the worlds folder's, kept one folder per scene", () => {
    expect(inWorldsDir("worlds/pasillo-p3-100k.spz")).toEqual(["pasillo-p3/pasillo-p3-100k.spz", "pasillo-p3-100k.spz"]);
    expect(inWorldsDir("worlds/room-collider.glb")[0]).toBe("room/room-collider.glb");
    expect(inWorldsDir("worlds/someone-cutout.png")).toEqual(["someone-cutout.png"]);

    const root = mkdtempSync(join(tmpdir(), "if-worlds-"));
    const [art, dir] = [join(root, "3d"), join(root, "kept")];
    mkdirSync(join(art, "worlds"), { recursive: true });
    mkdirSync(join(dir, "room"), { recursive: true });
    writeFileSync(join(art, "worlds/room-500k.spz"), "author");
    writeFileSync(join(dir, "room/room-500k.spz"), "kept");
    writeFileSync(join(dir, "room/room-100k.spz"), "kept");
    expect(worldFile(art, "worlds/room-500k.spz", dir)).toBe(join(art, "worlds/room-500k.spz"));
    expect(worldFile(art, "worlds/room-100k.spz", dir)).toBe(join(dir, "room/room-100k.spz"));
    expect(worldFile(art, "worlds/room-100k.spz", null)).toBeNull();
    expect(worldFile(art, "worlds/attic-500k.spz", dir)).toBeNull();
  });
});

describe("worlds checked against the story", () => {
  const sizes: Record<string, number> = { "worlds/room-500k.spz": 7_500_000, "worlds/room-collider.glb": 30 * 2 ** 20, "worlds/someone.png": 900_000 };
  const size = (path: string) => sizes[path] ?? null;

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
