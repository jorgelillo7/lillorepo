import { mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { describe, expect, test } from "vitest";
import {
  colliderPath,
  hashedName,
  inWorldsDir,
  lightPath,
  MAX_FILE_BYTES,
  previewWorlds,
  rounded,
  scenesWithoutWorld,
  servedWorld,
  withPreview,
  worldFile,
  worldProblems,
  worldsDir,
  type WorldSource,
} from "../scripts/worlds.ts";
import { worldsFile } from "../src/contract.ts";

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

  test("a file is the series' own copy, else the worlds folder's, kept one folder per scene under the generator that made it", () => {
    expect(inWorldsDir("worlds/pasillo-p3-100k.spz")).toEqual([
      "marble-worlds/pasillo-p3/pasillo-p3-100k.spz",
      "pasillo-p3/pasillo-p3-100k.spz",
      "pictures/pasillo-p3-100k.spz",
      "pasillo-p3-100k.spz",
    ]);
    expect(inWorldsDir("worlds/room-collider.glb")[0]).toBe("marble-worlds/room/room-collider.glb");
    expect(inWorldsDir("worlds/room-mesh.glb")[0]).toBe("own-worlds/room/room-mesh.glb");
    expect(inWorldsDir("worlds/room-p3-mesh-light.glb")[0]).toBe("own-worlds/room-p3/room-p3-mesh-light.glb");
    expect(inWorldsDir("worlds/bath-inside.jpg")).toEqual(["pictures/bath-inside.jpg", "bath-inside.jpg"]);

    const root = mkdtempSync(join(tmpdir(), "if-worlds-"));
    const [art, dir] = [join(root, "3d"), join(root, "kept")];
    mkdirSync(join(art, "worlds"), { recursive: true });
    mkdirSync(join(dir, "marble-worlds/room"), { recursive: true });
    mkdirSync(join(dir, "own-worlds/room"), { recursive: true });
    mkdirSync(join(dir, "pictures"), { recursive: true });
    writeFileSync(join(art, "worlds/room-500k.spz"), "author");
    writeFileSync(join(dir, "marble-worlds/room/room-500k.spz"), "kept");
    writeFileSync(join(dir, "marble-worlds/room/room-100k.spz"), "kept");
    writeFileSync(join(dir, "own-worlds/room/room-mesh.glb"), "built");
    writeFileSync(join(dir, "pictures/room-inside.jpg"), "painted");
    expect(worldFile(art, "worlds/room-500k.spz", dir)).toBe(join(art, "worlds/room-500k.spz"));
    expect(worldFile(art, "worlds/room-100k.spz", dir)).toBe(join(dir, "marble-worlds/room/room-100k.spz"));
    expect(worldFile(art, "worlds/room-mesh.glb", dir)).toBe(join(dir, "own-worlds/room/room-mesh.glb"));
    expect(worldFile(art, "worlds/room-inside.jpg", dir)).toBe(join(dir, "pictures/room-inside.jpg"));
    expect(worldFile(art, "worlds/room-100k.spz", null)).toBeNull();
    expect(worldFile(art, "worlds/attic-500k.spz", dir)).toBeNull();
    // A worlds folder that is one generator's own keeps working.
    expect(worldFile(art, "worlds/room-100k.spz", join(dir, "marble-worlds"))).toBe(join(dir, "marble-worlds/room/room-100k.spz"));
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

describe("worlds checked against the story", () => {
  const sizes: Record<string, number> = {
    "worlds/room-500k.spz": 7_500_000,
    "worlds/room-collider.glb": 30 * 2 ** 20,
    "worlds/someone.png": 900_000,
    "worlds/room-mesh.glb": 8_000_000,
    "worlds/huge-mesh.glb": MAX_FILE_BYTES + 1,
  };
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
