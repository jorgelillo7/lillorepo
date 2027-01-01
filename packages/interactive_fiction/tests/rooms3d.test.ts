import { describe, expect, test } from "vitest";
import { readMeshRoom } from "../src/app/glb.ts";
import { figureShown, isSlow, keyTurn, qualityPlan, roomFile, roomsToKeep, showingFor, stageHotspots, TURN_STEP } from "../src/app/rooms.ts";
import type { ShownHotspot } from "../src/engine/scenes.ts";

const can = { webgl2: true, fellBack: false };
const spot = (label: string, ...actions: number[]): ShownHotspot => ({ hotspot: { label, targets: [], rect: [0, 0, 10, 10] }, actions });
const link = (target: string) => ({ kind: "link" as const, label: target, target });

describe("how a scene is shown", () => {
  test("a scene with a world is shown as its room where WebGL2 runs", () => {
    expect(showingFor({ world: true }, can)).toBe("room");
    expect(showingFor({ world: false }, can)).toBe("picture");
    expect(showingFor(undefined, can)).toBe("none");
    const shown = [spot("Door", 0, 1), spot("Bed", 2)];
    expect(stageHotspots(shown, "room")).toEqual(shown);
  });

  test("without WebGL2 a scene is its picture, and every choice stays in the text", () => {
    const showing = showingFor({ world: true }, { webgl2: false, fellBack: false });
    expect(showing).toBe("picture");
    expect(stageHotspots([spot("Door", 0, 1), spot("Bed", 2)], showing)).toEqual([]);
    expect(stageHotspots([spot("Door", 0)], "none")).toEqual([]);
  });

  test("a world that fails to load, or a lost graphics context, turns the rest of the visit to pictures", () => {
    const after = { webgl2: true, fellBack: true };
    expect(showingFor({ world: true }, after)).toBe("picture");
    expect(showingFor({ world: false }, after)).toBe("picture");
    expect(showingFor(undefined, after)).toBe("none");
  });

  test("a hand-placed world shows only the hotspots placed in it; the rest stay in the text", () => {
    const shown = [spot("Mirror", 0), spot("Towel", 1), spot("Door", 2, 3)];
    const held = stageHotspots(shown, "room", ["Mirror", "Door"]);
    expect(held.map((h) => h.hotspot.label)).toEqual(["Mirror", "Door"]);
    expect(held.flatMap((h) => h.actions)).toEqual([0, 2, 3]);
  });
});

describe("what a phone holds and downloads", () => {
  const passages = { Start: "room", Bath: "bath", Hall: "hall", Attic: "attic", Note: "room" };
  const worlds = { room: {}, bath: {}, hall: {}, attic: {} };

  test("only the room on screen and the rooms one choice away are kept", () => {
    const reveal = { kind: "reveal" as const, label: "Look", id: 0 };
    const near = roomsToKeep("room", [link("Bath"), link("Note"), link("Nowhere"), reveal as never], passages, worlds);
    expect([...near].sort()).toEqual(["bath", "room"]);
    expect([...roomsToKeep(undefined, [link("Hall")], passages, worlds)]).toEqual(["hall"]);
    // A scene shown as its picture has no world to hold.
    expect([...roomsToKeep("room", [link("Bath")], passages, { bath: {} })]).toEqual(["bath"]);
  });

  test("a room shows at its light quality first and sharpens when the full one arrives", () => {
    expect(qualityPlan({ splats: "room-500k.spz", light: "room-100k.spz" }, false)).toEqual({ first: "room-100k.spz", then: "room-500k.spz" });
  });

  test("a slow connection or data saving keeps the light quality, with one notice", () => {
    expect(isSlow({ saveData: true, effectiveType: "4g" })).toBe(true);
    expect(isSlow({ effectiveType: "3g" })).toBe(true);
    expect(isSlow({ effectiveType: "4g" })).toBe(false);
    // A browser that says nothing of its connection is not held back.
    expect(isSlow(undefined)).toBe(false);
    expect(isSlow({})).toBe(false);
    expect(qualityPlan({ splats: "room-500k.spz", light: "room-100k.spz" }, true)).toEqual({ first: "room-100k.spz" });
  });

  test("a world with no light file loads its full one, whatever the connection", () => {
    expect(qualityPlan({ splats: "room-500k.spz" }, false)).toEqual({ first: "room-500k.spz" });
    expect(qualityPlan({ splats: "room-500k.spz" }, true)).toEqual({ first: "room-500k.spz" });
  });
});

describe("looking around without a pointer", () => {
  test("the arrow keys turn the view a step at a time, within the room's bounds", () => {
    const range: [number, number] = [-0.2, 0.2];
    const at = { yaw: 0, pitch: 0 };
    expect(keyTurn("ArrowLeft", at, range, 0.35)).toEqual({ yaw: TURN_STEP, pitch: 0 });
    expect(keyTurn("ArrowRight", at, range, 0.35)).toEqual({ yaw: -TURN_STEP, pitch: 0 });
    expect(keyTurn("ArrowUp", at, range, 0.35)!.pitch).toBeGreaterThan(0);
    expect(keyTurn("ArrowDown", at, range, 0.35)!.pitch).toBeLessThan(0);
    // At the edge of what the world shows, the view stops.
    expect(keyTurn("ArrowLeft", { yaw: 0.15, pitch: 0 }, range, 0.35)!.yaw).toBe(0.2);
    expect(keyTurn("ArrowDown", { yaw: 0, pitch: -0.34 }, range, 0.35)!.pitch).toBe(-0.35);
    expect(keyTurn("ArrowLeft", at, [-Infinity, Infinity], 0.35)!.yaw).toBe(TURN_STEP);
    expect(keyTurn("a", at, range, 0.35)).toBeNull();
    expect(keyTurn("Enter", at, range, 0.35)).toBeNull();
  });
});

/** A binary glTF as tools/worlds/own/build.py lays it out: primitives of 16-bit indices sharing one embedded picture. */
function glb(primitives: { positions: number[]; uvs: number[]; indices: number[] }[], picture: number[]): ArrayBuffer {
  const chunks: Uint8Array[] = [];
  const bufferViews: object[] = [];
  const accessors: object[] = [];
  let length = 0;
  const add = (data: ArrayBufferView): number => {
    const bytes = new Uint8Array(data.buffer, data.byteOffset, data.byteLength);
    const padded = new Uint8Array(Math.ceil(bytes.length / 4) * 4);
    padded.set(bytes);
    bufferViews.push({ buffer: 0, byteOffset: length, byteLength: bytes.length });
    chunks.push(padded);
    length += padded.length;
    return bufferViews.length - 1;
  };
  const meshPrimitives = primitives.map((p) => {
    const first = accessors.length;
    accessors.push(
      { bufferView: add(new Float32Array(p.positions)), componentType: 5126, count: p.positions.length / 3, type: "VEC3" },
      { bufferView: add(new Uint16Array(p.uvs.map((n) => Math.round(n * 65535)))), componentType: 5123, normalized: true, count: p.uvs.length / 2, type: "VEC2" },
      { bufferView: add(new Uint16Array(p.indices)), componentType: 5123, count: p.indices.length, type: "SCALAR" },
    );
    return { attributes: { POSITION: first, TEXCOORD_0: first + 1 }, indices: first + 2 };
  });
  const images = [{ bufferView: add(new Uint8Array(picture)), mimeType: "image/jpeg" }];
  let json = new TextEncoder().encode(JSON.stringify({ asset: { version: "2.0" }, meshes: [{ primitives: meshPrimitives }], images, accessors, bufferViews, buffers: [{ byteLength: length }] }));
  const text = new Uint8Array(Math.ceil(json.length / 4) * 4).fill(0x20);
  text.set(json);
  json = text;
  const file = new Uint8Array(12 + 8 + json.length + 8 + length);
  const view = new DataView(file.buffer);
  [0x46546c67, 2, file.length, json.length, 0x4e4f534a].forEach((n, i) => view.setUint32(i * 4, n, true));
  file.set(json, 20);
  view.setUint32(20 + json.length, length, true);
  view.setUint32(24 + json.length, 0x004e4942, true);
  let at = 28 + json.length;
  for (const chunk of chunks) {
    file.set(chunk, at);
    at += chunk.length;
  }
  return file.buffer;
}

describe("a room drawn from a mesh", () => {
  test("a mesh room is held and loaded under its mesh, light first, as a splat room under its splats", () => {
    expect(roomFile({ mesh: "room-mesh.glb" })).toBe("room-mesh.glb");
    expect(roomFile({ splats: "room-500k.spz" })).toBe("room-500k.spz");
    expect(() => roomFile({})).toThrow();
    expect(qualityPlan({ mesh: "room-mesh.glb", light: "room-mesh-light.glb" }, false)).toEqual({ first: "room-mesh-light.glb", then: "room-mesh.glb" });
    expect(qualityPlan({ mesh: "room-mesh.glb", light: "room-mesh-light.glb" }, true)).toEqual({ first: "room-mesh-light.glb" });
    expect(qualityPlan({ mesh: "room-mesh.glb" }, true)).toEqual({ first: "room-mesh.glb" });
    expect(roomsToKeep("room", [], {}, { room: { mesh: "room-mesh.glb" } })).toEqual(new Set(["room"]));
  });

  test("a mesh room's file is read whole — every primitive's triangles and the picture's own bytes — without a glTF loader", () => {
    const room = readMeshRoom(
      glb(
        [
          { positions: [0, 0, 1, 1, 0, 1, 0, 1, 1], uvs: [0, 0, 1, 0, 0, 1], indices: [0, 1, 2] },
          { positions: [1, 0, 1, 1, 1, 1, 0, 1, 1, 2, 2, 2], uvs: [1, 0, 1, 1, 0, 1, 0.5, 0.5], indices: [0, 1, 2, 1, 3, 2] },
        ],
        [0xff, 0xd8, 0xff, 0xd9, 7],
      ),
    );
    expect(Array.from(room.positions)).toEqual([0, 0, 1, 1, 0, 1, 0, 1, 1, 1, 0, 1, 1, 1, 1, 0, 1, 1, 2, 2, 2]);
    // The second primitive's corners are counted on from the first's.
    expect(Array.from(room.indices)).toEqual([0, 1, 2, 3, 4, 5, 4, 6, 5]);
    expect(room.uvs).toHaveLength(14);
    expect(room.uvs[12]).toBeCloseTo(0.5, 4);
    expect(room.image.mime).toBe("image/jpeg");
    expect(Array.from(room.image.bytes)).toEqual([0xff, 0xd8, 0xff, 0xd9, 7]);
  });

  test("a file that is not a mesh room is refused, not half read", () => {
    expect(() => readMeshRoom(new ArrayBuffer(8))).toThrow(/binary glTF/);
    expect(() => readMeshRoom(new TextEncoder().encode("not a model, a web page saying so").buffer as ArrayBuffer)).toThrow(/binary glTF/);
    const whole = glb([{ positions: [0, 0, 1, 1, 0, 1, 0, 1, 1], uvs: [0, 0, 1, 0, 0, 1], indices: [0, 1, 2] }], [1]);
    expect(() => readMeshRoom(whole.slice(0, whole.byteLength - 16))).toThrow();
  });
});

describe("who is in the room", () => {
  const along = (who: string) => ({ state: { kind: "datamap", entries: { who } } }) as never;

  test("a cut-out is in the room only on its passages and while the state it was entered with says so", () => {
    expect(figureShown(undefined, "Hall", {})).toBe(true);
    expect(figureShown({ passages: ["Hall"] }, "Hall", {})).toBe(true);
    expect(figureShown({ passages: ["Hall"] }, "Attic", {})).toBe(false);

    const when = { variable: "$state's who", is: ["here", "looking"], except: ["Attic"] };
    expect(figureShown(when, "Hall", along("here"))).toBe(true);
    expect(figureShown(when, "Hall", along("gone"))).toBe(false);
    expect(figureShown(when, "Attic", along("here"))).toBe(false);
    expect(figureShown(when, "Hall", {})).toBe(false);
  });
});
