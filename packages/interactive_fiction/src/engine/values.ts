/** Harlowe values and the operations the supported subset needs. */

import type { Expr } from "./expr.ts";
import { trackedWith } from "./track.ts";

export interface CodeHook {
  kind: "hook";
  src: string;
}

export interface Lambda {
  kind: "lambda";
  temp: string;
  where?: Expr;
}

export interface Colour {
  kind: "colour";
  css: string;
}

/** A `(dm:)`: string keys in insertion order. Treated as immutable; changing a key builds a new one. */
export interface DataMap {
  kind: "datamap";
  entries: Record<string, Value>;
}

/** A datatype named as a value: `whitespace`, the pattern `(split:)` and `(str-replaced:)` take. */
export interface DataType {
  kind: "datatype";
  name: string;
}

export type Value = boolean | number | string | Value[] | CodeHook | Lambda | Colour | DataMap | DataType;

export class StoryError extends Error {}

export function isHook(v: Value): v is CodeHook {
  return typeof v === "object" && !Array.isArray(v) && v.kind === "hook";
}

export function isDataMap(v: Value): v is DataMap {
  return typeof v === "object" && !Array.isArray(v) && v.kind === "datamap";
}

/** A `(dm:)` from its alternating key, value arguments. */
export function dataMap(args: Value[]): DataMap {
  if (args.length % 2 === 1) throw new StoryError("(dm:) needs pairs of key, value.");
  const entries: Record<string, Value> = {};
  for (let i = 0; i < args.length; i += 2) entries[mapKey(args[i])] = args[i + 1];
  return { kind: "datamap", entries };
}

export function mapKey(k: Value): string {
  if (typeof k === "string") return k;
  if (typeof k === "number") return String(k);
  throw new StoryError(`A datamap key must be a string or a number, got ${typeName(k)}.`);
}

/** The number a position stands for: `1st` is 1, `last` is -1, `2ndlast` is -2. */
function position(key: Value): number | undefined {
  if (typeof key === "number") return Number.isInteger(key) && key !== 0 ? key : undefined;
  if (typeof key !== "string") return undefined;
  if (key === "last") return -1;
  const m = /^([1-9]\d*)(?:st|nd|rd|th)(last)?$/.exec(key);
  if (!m) return undefined;
  return m[2] ? -Number(m[1]) : Number(m[1]);
}

/**
 * `container's key`: a datamap's value; an array's item or a string's character by number or
 * position name (`1st`, `2ndlast`, `last`), counted from 1 and negative from the end; the run from
 * one position to another (`1stto2ndlast`), an array or a string as `container` is; or their `length`.
 */
export function property(container: Value, key: Value): Value {
  if (isDataMap(container)) {
    const v = container.entries[mapKey(key)];
    if (v === undefined) throw new StoryError(`The datamap has no "${toText(key)}".`);
    return v;
  }
  if (Array.isArray(container) || typeof container === "string") {
    const items = typeof container === "string" ? [...container] : container;
    if (key === "length") return items.length;
    const at = position(key);
    if (at !== undefined) {
      const v = items[at < 0 ? items.length + at : at - 1];
      if (v === undefined) throw new StoryError(`The ${typeName(container)} has no item ${toText(key)}.`);
      return v;
    }
    const ends = typeof key === "string" ? key.split("to").map(position) : [];
    if (ends.length === 2 && ends[0] !== undefined && ends[1] !== undefined) {
      for (const end of (key as string).split("to")) property(container, end);
      const run = subarray(items, ends[0], ends[1]);
      return typeof container === "string" ? run.join("") : run;
    }
  }
  throw new StoryError(`Cannot read "${toText(key)}" of ${typeName(container)}.`);
}

/** `container` with `key` set to `v`, as a new value; the original is left untouched. */
export function withProperty(container: Value, key: Value, v: Value): Value {
  if (typeof container === "object" && !Array.isArray(container)) {
    const t = trackedWith(container, mapKey(key), v);
    if (t !== undefined) return t;
  }
  if (isDataMap(container)) return { kind: "datamap", entries: { ...container.entries, [mapKey(key)]: v } };
  const at = Array.isArray(container) ? position(key) : undefined;
  if (Array.isArray(container) && at !== undefined) {
    const i = at < 0 ? container.length + at : at - 1;
    if (i < 0 || i >= container.length) throw new StoryError(`The array has no item ${toText(key)}.`);
    return container.map((x, j) => (j === i ? v : x));
  }
  throw new StoryError(`Cannot set "${toText(key)}" of ${typeName(container)}.`);
}

/** The datatype names `is a` accepts, each with the kind of value it names. */
const TYPE_NAMES: Record<string, string> = {
  datamap: "datamap",
  dm: "datamap",
  array: "array",
  string: "string",
  str: "string",
  number: "number",
  num: "number",
  boolean: "boolean",
  bool: "boolean",
};

/** `value is a type`. */
export function isA(v: Value, type: string): boolean {
  const kind = TYPE_NAMES[type];
  if (!kind) throw new StoryError(`"is a ${type}" is not supported.`);
  return typeName(v) === kind;
}

const LETTERS = new Intl.Collator("en");

/**
 * Harlowe's order for passage names and datamap names: read as runs of digits and of anything
 * else, a number comes before text, numbers compare by value and text by its letters, whatever their case.
 */
export function naturalCompare(a: string, b: string): number {
  const runs = (s: string) => s.match(/\d+|\D+/g) ?? [];
  const [ra, rb] = [runs(a), runs(b)];
  for (let i = 0; i < Math.max(ra.length, rb.length); i++) {
    const [x, y] = [ra[i] ?? "", rb[i] ?? ""];
    const [nx, ny] = [/^\d/.test(x), /^\d/.test(y)];
    if (nx !== ny) return nx ? -1 : 1;
    const order = nx ? Number(x) - Number(y) : LETTERS.compare(x, y);
    if (order) return order;
  }
  return 0;
}

/** A datamap's names in the order `(dm-names:)` and `(dm-values:)` share. */
export function mapNames(map: DataMap): string[] {
  return Object.keys(map.entries).sort(naturalCompare);
}

/**
 * `(split:)`: the pieces of `text` between separators. As in Harlowe, the piece before a leading
 * separator is kept, the one after a trailing separator is not, and no text at all is one empty piece.
 */
export function split(separator: string | RegExp, text: string): string[] {
  if (!text) return [""];
  if (separator === "") return [...text];
  const out: string[] = [];
  let rest = text;
  while (rest) {
    const at = typeof separator === "string" ? rest.indexOf(separator) : rest.search(separator);
    if (at === -1) break;
    out.push(rest.slice(0, at));
    rest = rest.slice(at + (typeof separator === "string" ? separator.length : 1));
  }
  return rest ? [...out, rest] : out;
}

/** `(str-replaced:)`: `text` with its first `limit` matches of `pattern` replaced. */
export function replaced(pattern: string | RegExp, replacement: string, text: string, limit = Infinity): string {
  if (pattern === "") throw new StoryError("(str-replaced:) cannot search for an empty string.");
  let out = "";
  let rest = text;
  for (let n = 0; rest && n < limit; n++) {
    const at = typeof pattern === "string" ? rest.indexOf(pattern) : rest.search(pattern);
    if (at === -1) break;
    out += rest.slice(0, at) + replacement;
    rest = rest.slice(at + (typeof pattern === "string" ? pattern.length : 1));
  }
  return out + rest;
}

/** `(count:)`: how many of an array's items equal any of `sought`, or how often those strings are in a string. */
export function count(container: Value, sought: Value[]): number {
  if (Array.isArray(container)) return sought.reduce<number>((n, x) => n + container.filter((item) => equals(item, x)).length, 0);
  if (typeof container !== "string") throw new StoryError(`(count:) looks in an array or a string, got ${typeName(container)}.`);
  return sought.reduce<number>((n, x) => {
    if (typeof x !== "string" || !x) throw new StoryError("(count:) in a string needs strings that are not empty.");
    return n + container.split(x).length - 1;
  }, 0);
}

/** The string or pattern a `(split:)` or `(str-replaced:)` searches for; `whitespace` is one such character. */
export function searchPattern(v: Value, macro: string): string | RegExp {
  if (typeof v === "string") return v;
  if (typeof v === "object" && !Array.isArray(v) && v.kind === "datatype" && v.name === "whitespace") return /\s/;
  throw new StoryError(`(${macro}:) searches for a string or whitespace, got ${typeName(v)}.`);
}

/** `(subarray:)`: the items from one position to another, each counted from 1 or, negative, from the end. */
export function subarray(items: Value[], a: number, b: number): Value[] {
  if (!Number.isInteger(a) || !Number.isInteger(b) || a === 0 || b === 0) {
    throw new StoryError("(subarray:) positions are whole numbers, never 0.");
  }
  const from = a < 0 ? items.length + a + 1 : a;
  const to = b < 0 ? items.length + b + 1 : b;
  return items.slice(Math.max(0, Math.min(from, to) - 1), Math.max(from, to));
}

/** `(range:)`: every whole number between the two, both included, always counting up. */
export function range(a: number, b: number): number[] {
  if (!Number.isInteger(a) || !Number.isInteger(b)) throw new StoryError("(range:) needs whole numbers.");
  const from = Math.min(a, b);
  return Array.from({ length: Math.abs(a - b) + 1 }, (_, i) => from + i);
}

function typeName(v: Value): string {
  if (Array.isArray(v)) return "array";
  if (typeof v === "object") return v.kind;
  return typeof v;
}

export function equals(a: Value, b: Value): boolean {
  if (Array.isArray(a) && Array.isArray(b)) {
    return a.length === b.length && a.every((x, i) => equals(x, b[i]));
  }
  if (isDataMap(a) && isDataMap(b)) {
    const keys = Object.keys(a.entries);
    return keys.length === Object.keys(b.entries).length && keys.every((k) => k in b.entries && equals(a.entries[k], b.entries[k]));
  }
  if (typeof a === "object" && typeof b === "object" && !Array.isArray(a) && !Array.isArray(b)) {
    return JSON.stringify(a) === JSON.stringify(b);
  }
  return a === b;
}

export function add(a: Value, b: Value): Value {
  if (Array.isArray(a) && Array.isArray(b)) return [...a, ...b];
  // The right map's values win, as in Harlowe.
  if (isDataMap(a) && isDataMap(b)) return { kind: "datamap", entries: { ...a.entries, ...b.entries } };
  if (typeof a === "number" && typeof b === "number") return a + b;
  if (typeof a === "string" && typeof b === "string") return a + b;
  throw new StoryError(`Cannot add ${typeName(a)} and ${typeName(b)}.`);
}

/** Numbers subtract; an array minus an array drops every item equal to one of the second's, as in Harlowe. */
export function subtract(a: Value, b: Value): Value {
  if (Array.isArray(a) && Array.isArray(b)) return a.filter((x) => !b.some((y) => equals(x, y)));
  return num(a, "-") - num(b, "-");
}

export function num(v: Value, op: string): number {
  if (typeof v !== "number") throw new StoryError(`"${op}" needs numbers, got ${typeName(v)}.`);
  return v;
}

export function bool(v: Value, op: string): boolean {
  if (typeof v !== "boolean") throw new StoryError(`"${op}" needs true/false, got ${typeName(v)}.`);
  return v;
}

export function isIn(item: Value, container: Value): boolean {
  if (Array.isArray(container)) return container.some((x) => equals(x, item));
  if (typeof container === "string" && typeof item === "string") return container.includes(item);
  // Harlowe's `$map contains "key"` asks about the keys.
  if (isDataMap(container) && (typeof item === "string" || typeof item === "number")) return mapKey(item) in container.entries;
  throw new StoryError(`"is in" needs an array or a string, got ${typeName(container)}.`);
}

/** How a value prints in prose. */
export function toText(v: Value): string {
  if (Array.isArray(v)) return v.map(toText).join(",");
  if (isDataMap(v)) return Object.entries(v.entries).map(([k, x]) => `${k}: ${toText(x)}`).join(", ");
  if (typeof v === "object") return v.kind === "hook" ? v.src : v.kind === "datatype" ? v.name : "";
  return String(v);
}

/** Harlowe's built-in colour names. */
export const COLOURS: Record<string, string> = {
  red: "#e61919",
  orange: "#e68019",
  yellow: "#e5e619",
  lime: "#80e619",
  green: "#19e619",
  aqua: "#19e5e6",
  cyan: "#19e5e6",
  blue: "#197fe6",
  navy: "#1919e6",
  purple: "#7f19e6",
  fuchsia: "#e619e5",
  magenta: "#e619e5",
  white: "#ffffff",
  black: "#000000",
  grey: "#888888",
  gray: "#888888",
};

/** Text as HTML that shows it unchanged. */
export function escapeHtml(s: string): string {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}
