/**
 * Where a series' configuration finds a value in the story's state: a story variable, or a key
 * inside its datamaps, written as the story writes it — `sanity`, `state's sanity`.
 */

import { isDataMap, type Value } from "./values.ts";

/** The variable and the keys under it that `address` names; a leading `$` is allowed. */
export function addressOf(address: string): { variable: string; keys: string[] } {
  const [variable, ...keys] = address.trim().replace(/^\$/, "").split(/'s\s+/);
  return { variable, keys };
}

/** The value at `address`, or nothing when the variable is unset, is not a datamap where a key is asked of it, or lacks the key. */
export function valueAt(vars: Record<string, Value>, address: string): Value | undefined {
  const { variable, keys } = addressOf(address);
  let v: Value | undefined = Object.hasOwn(vars, variable) ? vars[variable] : undefined;
  for (const key of keys) {
    if (v === undefined || !isDataMap(v) || !Object.hasOwn(v.entries, key)) return undefined;
    v = v.entries[key];
  }
  return v;
}
