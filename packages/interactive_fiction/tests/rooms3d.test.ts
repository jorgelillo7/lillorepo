import { describe, expect, test } from "vitest";
import { isSlow, keyTurn, qualityPlan, roomsToKeep, showingFor, stageHotspots, TURN_STEP } from "../src/app/rooms.ts";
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
