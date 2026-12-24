import { expect, test } from "vitest";
import { merge, pace, wait } from "../web/sync.js";

const MINUTE = 60_000;

test("the page asks often only while something is going on, and in the end stops", () => {
  expect(pace(true, 0)).toBeLessThan(pace(false, 0)!);
  const waits = [0, 6 * MINUTE, 31 * MINUTE].map((quiet) => pace(false, quiet)!);
  expect(waits).toEqual([...waits].sort((a, b) => a - b));
  expect(pace(true, 200 * MINUTE)).toBeNull();
});

test("with a socket the page still makes sure within five minutes, a round open or not", () => {
  expect(wait(true, 0, true)).toBeLessThanOrEqual(5 * MINUTE);
  expect(wait(false, 0, true)).toBeLessThanOrEqual(5 * MINUTE);
  expect(wait(true, 0, false)).toBe(pace(true, 0));
  expect(wait(true, 200 * MINUTE, true)).toBeNull();
});

const table = (v: number, more = {}) => ({ v, rounds: [], ...more });

test("an answer that comes late says who I am without taking back newer news", () => {
  let known = merge(null, { ...table(3), me: null, bell: false }, true);
  known = merge(known, table(5, { rounds: [1] }), false);
  known = merge(known, { ...table(4), me: 7, bell: false }, true);
  expect([known.shared.v, known.mine.me]).toEqual([5, 7]);
});

test("the socket getting there first does not hide that my notifications are on", () => {
  let known = merge(null, { ...table(3), me: 7, bell: false }, true);
  known = merge(known, table(4), false);
  known = merge(known, { ...table(4), me: 7, bell: true }, true);
  expect([known.shared.v, known.mine.bell]).toEqual([4, true]);
});

test("what brings nothing new changes nothing, and what is older neither", () => {
  const known = merge(null, { ...table(3), me: 7, bell: true }, true);
  expect(merge(known, { ...table(3), me: 7, bell: true }, true)).toBe(known);
  expect(merge(known, { ...table(2), me: null, bell: false }, true)).toBe(known);
  expect(merge(known, table(3), false)).toBe(known);
});
