/**
 * The decisions the 3D reader makes about its rooms, as pure functions: how a
 * scene is shown, which of its choices the room holds, which rooms stay in
 * memory, which file of a world loads first, how a key turns the view, and
 * what a link into the reader opens. No DOM and no renderer, so they are
 * tested without a browser.
 */

import type { FigureWhen, SeriesEntry, ServedWorld } from "../contract.ts";
import { valueAt } from "../engine/address.ts";
import type { Action, Vars } from "../engine/runtime.ts";
import type { ShownHotspot } from "../engine/scenes.ts";

/** How a passage's scene is on screen: its 3D room, its still picture, or nothing behind the text. */
export type Showing = "room" | "picture" | "none";

export interface Device {
  /** The browser gave a WebGL2 context. */
  webgl2: boolean;
  /** A world failed to load or the graphics context was lost: pictures until the page is reloaded. */
  fellBack: boolean;
}

export function showingFor(scene: { world: boolean } | undefined, device: Device): Showing {
  if (!scene) return "none";
  return scene.world && device.webgl2 && !device.fellBack ? "room" : "picture";
}

/**
 * The hotspots the stage holds. A room holds them all, or only those placed by hand when its world
 * lists any; a still picture holds none, so every choice stays a link in the text.
 */
export function stageHotspots(shown: ShownHotspot[], showing: Showing, placed?: string[]): ShownHotspot[] {
  if (showing !== "room") return [];
  return placed ? shown.filter((h) => placed.includes(h.hotspot.label)) : shown;
}

/** Whether a cut-out is in its room on `passage`, entered with `vars`; one that says no `when` always is. */
export function figureShown(when: FigureWhen | undefined, passage: string, vars: Vars): boolean {
  if (!when) return true;
  if (when.passages && !when.passages.includes(passage)) return false;
  if (when.except?.includes(passage)) return false;
  return when.variable === undefined || (when.is ?? []).some((v) => v === valueAt(vars, when.variable!));
}

/** The scenes whose worlds are worth holding: the one on screen and those one choice away. */
export function roomsToKeep(sceneId: string | undefined, actions: Action[], passages: Record<string, string>, worlds: Record<string, unknown>): Set<string> {
  const near = new Set<string>();
  if (sceneId && sceneId in worlds) near.add(sceneId);
  for (const a of actions) {
    const s = a.kind === "link" ? passages[a.target] : undefined;
    if (s && s in worlds) near.add(s);
  }
  return near;
}

/** What the browser says of the connection (`navigator.connection`, where it exists). */
export interface Connection {
  saveData?: boolean;
  effectiveType?: string;
}

/** A connection on which a room stays at its light quality: data saving on, or slower than 4G. */
export function isSlow(connection: Connection | undefined): boolean {
  if (!connection) return false;
  return connection.saveData === true || (connection.effectiveType !== undefined && connection.effectiveType !== "4g");
}

/** The file a room is drawn from, which is also the name the reader holds the room under: its mesh, else its splats. */
export function roomFile(world: Pick<ServedWorld, "splats" | "mesh">): string {
  const file = world.mesh ?? world.splats;
  if (!file) throw new Error("A world names neither a mesh nor splats.");
  return file;
}

/**
 * Which file of a world is shown first and which replaces it: the light one, then the full one;
 * the light one alone on a slow connection; the full one alone when the world has no light file.
 */
export function qualityPlan(world: Pick<ServedWorld, "splats" | "mesh" | "light">, slow: boolean): { first: string; then?: string } {
  const full = roomFile(world);
  if (!world.light) return { first: full };
  return slow ? { first: world.light } : { first: world.light, then: full };
}

/** One press of an arrow key turns the view this far, in radians. */
export const TURN_STEP = Math.PI / 24;

/**
 * Where an arrow key leaves the view, within the yaw the room allows and the pitch the reader has;
 * null for any other key. Right turns the view right, which is a smaller yaw.
 */
export function keyTurn(key: string, at: { yaw: number; pitch: number }, yawRange: [number, number], pitchRange: number): { yaw: number; pitch: number } | null {
  const turn: Record<string, [number, number]> = { ArrowLeft: [TURN_STEP, 0], ArrowRight: [-TURN_STEP, 0], ArrowUp: [0, TURN_STEP / 2], ArrowDown: [0, -TURN_STEP / 2] };
  const by = turn[key];
  if (!by) return null;
  const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));
  return { yaw: clamp(at.yaw + by[0], yawRange[0], yawRange[1]), pitch: clamp(at.pitch + by[1], -pitchRange, pitchRange) };
}

/**
 * What a link into the reader opens: `#/<series>/<chapter>` is that chapter when the library holds
 * it; anything else is the title of the series it names, or of the first one. Null with no series.
 */
export function routeOf(hash: string, library: SeriesEntry[]): { series: SeriesEntry; chapter?: string } | null {
  const [first, second] = hash.replace(/^#\/?/, "").split("/");
  const series = library.find((s) => s.id === first) ?? library[0];
  if (!series) return null;
  const chapter = series.id === first ? series.chapters.find((c) => c.id === second) : undefined;
  return chapter ? { series, chapter: chapter.id } : { series };
}
