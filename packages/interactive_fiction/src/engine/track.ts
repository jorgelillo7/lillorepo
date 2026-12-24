/**
 * Reads of a state, followed leaf by leaf, for the explorer's covering run (`cover.ts`). A datamap
 * read through a handle (a Proxy) knows which path of the incoming state each of its keys came
 * from, so a read of a leaf that is left out of the state key (`loose`) can be answered with every
 * value that leaf can hold. Nothing here runs in the reader: the runtime asks {@link tracker}, and
 * outside a covering run there is none.
 */

import type { Value } from "./values.ts";

/** Joins the keys of a leaf's path: `name`, or `name SEP key SEP key`. */
export const SEP = "\u0001";
/** The variable the runtime keeps visit counts in (its `VISITS`; importing it would be a cycle). */
const VISITS_KEY = "#visits";

type Vars = Record<string, Value>;
interface Meta {
  /** Path in the incoming state its keys come from; null for a value made in this frame. */
  base: string | null;
  /** Keys written in this frame: not from the incoming state. */
  over?: Set<string>;
  proxy?: object;
}

export interface Tracking {
  /** Paths of the leaves left out of the state key. */
  loose: Set<string>;
  /** Every value each loose leaf has been seen to hold. */
  dom: Map<string, { fps: Set<string>; values: Value[] }>;
  /** Visit counts from this one up are one value. */
  visitCap: number;
  /** Path → how often it was read from the incoming state, when counting. */
  reads?: Map<string, number>;
  /** Counts every value added to a domain; `grewAt` is its reading when each leaf last got one. */
  clock: number;
  grewAt: Map<string, number>;
  /** Pages and clicks played, one per combination of values. */
  played: number;
}

export function newTracking(loose: Iterable<string>, visitCap: number): Tracking {
  return { loose: new Set(loose), dom: new Map(), visitCap, clock: 0, grewAt: new Map(), played: 0 };
}

/** `v` is one more value the leaf at `path` can hold. */
export function addToDomain(T: Tracking, path: string, v: Value): void {
  let d = T.dom.get(path);
  if (!d) T.dom.set(path, (d = { fps: new Set(), values: [] }));
  const fp = JSON.stringify(v);
  if (d.fps.has(fp)) return;
  d.fps.add(fp);
  d.values.push(v);
  T.grewAt.set(path, ++T.clock);
}

/** One way through a page or a click: which value each loose leaf it read was given. */
export class Run {
  readonly taken: number[] = [];
  readonly arity: number[] = [];
  readonly T: Tracking;
  readonly script: number[];
  readonly choices: Map<string, Value>;
  /** Loose leaves whose domain it looked at without choosing one value. */
  readonly touched = new Set<string>();
  /** Set while a shown passage is tried on its own. */
  local = false;
  /** Shown passages tried so far. */
  asides = 0;
  /** The values it began with, to which every given one it reads is added. */
  readonly used: Set<string>;
  /** `base` are the values already given: the ones of the page, when a click of it is played. */
  constructor(T: Tracking, script: number[], base: ReadonlyMap<string, Value>, used: Set<string>) {
    this.T = T;
    this.script = script;
    this.choices = new Map(base);
    this.used = used;
  }
  pick(n: number): number {
    const at = this.taken.length;
    const i = at < this.script.length ? this.script[at] : 0;
    this.taken.push(i);
    this.arity.push(n);
    return i;
  }
  choose(path: string): Value {
    if (this.choices.has(path)) {
      this.used.add(path);
      return this.choices.get(path)!;
    }
    const d = this.T.dom.get(path);
    if (!d || !d.values.length) throw new Error(`no domain for ${path}`);
    const v = d.values[this.pick(d.values.length)];
    this.choices.set(path, v);
    return v;
  }
}

/** Every way `fn` can go, one run per combination of the choices it turns out to make. */
export function forks(T: Tracking, base: ReadonlyMap<string, Value>, fn: (run: Run) => void, used: Set<string> = new Set()): void {
  let script: number[] = [];
  for (;;) {
    const run = new Run(T, script, base, used);
    fn(run);
    T.played++;
    let i = run.taken.length - 1;
    while (i >= 0 && run.taken[i] + 1 >= run.arity[i]) i--;
    if (i < 0) return;
    script = run.taken.slice(0, i);
    script.push(run.taken[i] + 1);
  }
}

export interface Working {
  vars: Vars;
  /** Top-level names written in this frame. */
  written: Set<string>;
  /**
   * While the page itself is shown: whether each shown passage, tried on its own, did the same
   * for every value, by which one it is in the page and every choice made before it. The page is
   * the same up to there in each way of showing it that makes those choices, so the passage does
   * the same. A click starts from a copy without it.
   */
  asides?: Map<string, boolean>;
}

/** The meta of a datamap made in the frame, with nothing from the incoming state. */
const ALL: Meta = { base: null };

let active: { run: Run; w: Working } | null = null;
let derived = new WeakMap<object, Meta>();
const info = new WeakMap<object, { raw: { kind: "datamap"; entries: Record<string, Value> }; meta: Meta }>();
const incoming = new WeakMap<object, Meta>();

/** The run being played, if the explorer is following reads. */
export function tracker(): { run: Run; w: Working } | null {
  return active;
}

/** A new queue item: what was made in the last one is plain state now. */
export function beginFrame(): void {
  derived = new WeakMap();
}

/** `fn` played as `run` over the working state `w`. */
export function withRun<R>(run: Run, w: Working, fn: () => R): R {
  const before = active;
  active = { run, w };
  try {
    return fn();
  } finally {
    active = before;
  }
}

function isRawMap(v: unknown): v is { kind: "datamap"; entries: Record<string, Value> } {
  return typeof v === "object" && v !== null && !Array.isArray(v) && (v as { kind?: string }).kind === "datamap";
}

function read(child: Value, prov: string | null): Value {
  const a = active;
  if (prov !== null && a) {
    if (a.run.T.loose.has(prov)) return a.run.choose(prov);
    if (a.run.T.reads && (typeof child !== "object" || Array.isArray(child))) a.run.T.reads.set(prov, (a.run.T.reads.get(prov) ?? 0) + 1);
  }
  if (typeof child !== "object" || child === null || Array.isArray(child)) return child;
  if (info.has(child)) return child;
  if (!isRawMap(child)) return child;
  const d = derived.get(child);
  if (d) return handle(child, d);
  if (prov === null) return handle(child, { base: null });
  let m = incoming.get(child);
  if (!m || m.base !== prov) incoming.set(child, (m = { base: prov }));
  return handle(child, m);
}

function handle(raw: { kind: "datamap"; entries: Record<string, Value> }, meta: Meta): Value {
  if (meta.proxy) return meta.proxy as Value;
  const entries = new Proxy(raw.entries, {
    get(target, k) {
      if (typeof k !== "string") return Reflect.get(target, k);
      const child = target[k];
      if (child === undefined) return undefined;
      const prov = meta.base === null || meta.over?.has(k) ? null : meta.base + SEP + k;
      return read(child, prov);
    },
  });
  const proxy = new Proxy(raw, {
    get(target, k) {
      return k === "entries" ? entries : Reflect.get(target, k);
    },
  });
  info.set(proxy, { raw, meta });
  meta.proxy = proxy;
  return proxy as Value;
}

/** The state as the runtime is given it: reads are followed, top-level writes remembered. */
export function trackVars(w: Working): Vars {
  return new Proxy(w.vars, {
    get(target, k) {
      if (typeof k !== "string") return Reflect.get(target, k);
      const v = target[k];
      if (v === undefined) return undefined;
      return read(v, w.written.has(k) ? null : k);
    },
    set(target, k, v) {
      target[k as string] = v;
      w.written.add(k as string);
      return true;
    },
  });
}

/** `(set: container's key to v)` on a handle, without reading its other keys. Undefined when `container` is not one. */
export function trackedWith(container: Value, key: string, v: Value): Value | undefined {
  const h = typeof container === "object" && container !== null ? info.get(container) : undefined;
  if (!h) return undefined;
  const raw = { kind: "datamap" as const, entries: { ...h.raw.entries, [key]: v } };
  const meta: Meta = { base: h.meta.base, over: new Set([...(h.meta.over ?? []), key]) };
  derived.set(raw, meta);
  return handle(raw, meta);
}

/**
 * A value with no handle left in it, as it is stored at path `at`. With `force`, a datamap that
 * came from another path of the incoming state is read whole, so its loose leaves are chosen.
 */
function clean(v: Value, at: string | null, force: boolean): Value {
  if (typeof v !== "object" || v === null) return v;
  if (Array.isArray(v)) {
    let changed = false;
    const out = v.map((x) => {
      const y = clean(x, null, force);
      if (y !== x) changed = true;
      return y;
    });
    return changed ? out : v;
  }
  const h = info.get(v);
  const raw = h ? h.raw : v;
  if (!isRawMap(raw)) return v;
  const meta = h ? h.meta : (derived.get(raw) ?? ALL);
  if (meta.base !== null && meta.base === at && !meta.over) return raw as Value;
  const moved = meta.base !== null && meta.base !== at;
  const entries: Record<string, Value> = {};
  let changed = false;
  const through = moved && force ? ((handle(raw, meta) as unknown as { entries: Record<string, Value> }).entries) : null;
  for (const k of Object.keys(raw.entries)) {
    const child = raw.entries[k];
    const to = at === null ? null : at + SEP + k;
    let next: Value;
    if (through) next = clean(through[k], to, force);
    else if (meta.base !== null && !meta.over?.has(k) && !moved) next = child;
    else next = clean(child, to, force);
    if (next !== child) changed = true;
    entries[k] = next;
  }
  return changed ? ({ kind: "datamap", entries } as Value) : (raw as Value);
}

/** The working state as a plain one, ready to be a queue item. Call inside {@link withRun}. */
export function sanitize(w: Working): Vars {
  const out: Vars = { ...w.vars };
  for (const k of w.written) if (out[k] !== undefined) out[k] = clean(out[k], k, true);
  return out;
}

/** The working state as a plain one, for telling states apart only: nothing is chosen. */
export function peek(w: Working): Vars {
  const out: Vars = { ...w.vars };
  for (const k of w.written) if (out[k] !== undefined) out[k] = clean(out[k], k, false);
  return out;
}

/**
 * Where the datamaps in `v` take their keys from, as text: two values that look alike and differ
 * here are read differently, one from the incoming state (loose leaves and all), one from what
 * the frame wrote. Empty for a value that is all the frame's own.
 */
export function provenanceOf(v: Value): string {
  if (typeof v !== "object" || v === null) return "";
  if (Array.isArray(v)) {
    const parts = v.map(provenanceOf);
    return parts.some(Boolean) ? `[${parts.join(",")}]` : "";
  }
  const h = info.get(v);
  const raw = h ? h.raw : v;
  if (!isRawMap(raw)) return "";
  const meta = h ? h.meta : (derived.get(raw) ?? ALL);
  const keys = meta.base === null ? Object.keys(raw.entries) : [...(meta.over ?? [])];
  const parts = keys.sort().flatMap((k) => {
    const under = provenanceOf(raw.entries[k]);
    return meta.base !== null || under ? [`${JSON.stringify(k)}:${under}`] : [];
  });
  if (meta.base === null) return parts.length ? `{${parts.join(",")}}` : "";
  return `<${meta.base}|${parts.join(",")}>`;
}

/** {@link provenanceOf} for the whole working state: only what the frame wrote can differ from the incoming one. */
export function provenance(w: Working): string {
  return [...w.written]
    .sort()
    .map((k) => `${JSON.stringify(k)}=${w.vars[k] === undefined ? "" : provenanceOf(w.vars[k])}`)
    .join(";");
}

/** A value with no handle left in it; nothing is chosen. */
export function peekValue(v: Value): Value {
  return clean(v, null, false);
}

/** The value at `path` of a plain state, undefined when the path is not there. */
export function at(vars: Vars, path: string): Value | undefined {
  const [first, ...rest] = path.split(SEP);
  let v: Value | undefined = vars[first];
  for (const k of rest) {
    if (!isRawMap(v)) return undefined;
    v = v.entries[k];
  }
  return v;
}

/** One more visit to `name`; a loose count is not read, and every count it can then show is in its domain. */
export function bumpVisit(name: string): void {
  const a = active!;
  const raw = a.w.vars[VISITS_KEY];
  const entries = isRawMap(raw) ? raw.entries : {};
  const n = typeof entries[name] === "number" ? (entries[name] as number) : 0;
  a.w.vars[VISITS_KEY] = { kind: "datamap", entries: { ...entries, [name]: n + 1 } } as Value;
  const path = VISITS_KEY + SEP + name;
  const T = a.run.T;
  if (T.loose.has(path)) {
    addToDomain(T, path, 1);
    for (const c of [...(T.dom.get(path)?.values ?? [])]) addToDomain(T, path, Math.min((c as number) + 1, T.visitCap));
  }
}

/** How often `name` has been visited: every count it can hold, when the count is loose. */
export function readVisits(name: string): number {
  const a = active!;
  const path = VISITS_KEY + SEP + name;
  if (a.run.T.loose.has(path)) return a.run.choose(path) as number;
  if (a.run.T.reads) a.run.T.reads.set(path, (a.run.T.reads.get(path) ?? 0) + 1);
  const raw = a.w.vars[VISITS_KEY];
  const n = isRawMap(raw) ? raw.entries[name] : 0;
  return typeof n === "number" ? n : 0;
}

/** A handle's keys, each with the incoming path it came from (null when made in this frame) and its plain value. Undefined for anything else. */
export function keysOf(v: Value): { key: string; prov: string | null; raw: Value }[] | undefined {
  const h = typeof v === "object" && v !== null ? info.get(v) : undefined;
  if (!h) return undefined;
  return Object.keys(h.raw.entries).map((key) => ({ key, prov: h.meta.base === null || h.meta.over?.has(key) ? null : h.meta.base + SEP + key, raw: h.raw.entries[key] }));
}
