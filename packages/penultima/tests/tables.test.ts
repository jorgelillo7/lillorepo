import { expect, test } from "vitest";
import { dayOf, initials, keep, sorted, summary, titleOf } from "../web/tables.js";

const DAY = 24 * 60 * 60 * 1000;
const NOW = new Date(2027, 0, 1, 0, 30).getTime();

const state = {
  me: 2,
  people: [
    { id: 1, name: "Ana", gone: false },
    { id: 2, name: "Beto", gone: false },
    { id: 3, name: "Caro", gone: true },
  ],
  rounds: [{ n: 1, by: 1, state: "closed", payer: 1, cents: 600, picks: { 1: { d: "cana" }, 2: { d: "cana" } } }],
  payments: [],
  prices: {},
};

test("the start page says of a table whose it is, how many are there and what I owe", () => {
  expect(summary("t", state, NOW)).toEqual({ token: "t", host: "Ana", since: NOW, seen: NOW, people: 2, balance: -300, open: false, owing: false });
  expect(summary("t", state, NOW, { token: "t", host: "Ana", since: 5 }).since).toBe(5);
});

test("the latest table goes first, once, and the ones long gone are left out", () => {
  const list = [
    { token: "a", host: "A", seen: NOW - DAY },
    { token: "old", host: "B", seen: NOW - 91 * DAY },
    { token: "t", host: "Ana", seen: NOW - DAY },
    { token: "kept-before", host: "C" },
  ];
  expect(keep(list, summary("t", state, NOW)).map(({ token }) => token)).toEqual(["t", "a", "kept-before"]);
});

test("a table with money or a round pending is not pushed off the list by newer ones", () => {
  const owed = { token: "owed", host: "Ana", balance: 500, seen: NOW - 20 * DAY };
  const settled = Array.from({ length: 40 }, (_, i) => ({ token: `s${i}`, host: "B", balance: 0, seen: NOW - DAY }));
  const kept = keep([...settled, owed], summary("t", state, NOW));
  expect(kept.map(({ token }) => token)).toContain("owed");
  expect(kept.length).toBeLessThan(25);
});

test("the start page puts first what is of today or has something pending, and the settled ones apart", () => {
  const old = NOW - 5 * DAY;
  const list = [
    { token: "today", host: "A", since: NOW, balance: 0 },
    { token: "owes", host: "A", since: old, balance: -100 },
    { token: "open", host: "A", since: old, balance: 0, open: true },
    { token: "even", host: "A", since: old, balance: 0 },
  ];
  const { current, settled } = sorted(list, NOW);
  expect([current.map(({ token }) => token), settled.map(({ token }) => token)]).toEqual([["today", "owes", "open"], ["even"]]);
});

test("past midnight the table of the evening is still at hand, with a round to pay or without", () => {
  const lastNight = { token: "t", host: "Ana", since: NOW - 2.5 * 60 * 60 * 1000 };
  const served = { ...state, rounds: [{ ...state.rounds[0], payer: null, cents: null, served: true }] };
  expect(summary("t", served, NOW, lastNight)).toMatchObject({ balance: 0, owing: true });
  expect(summary("t", { ...state, rounds: [], pot: { keeper: 1, puts: [] } }, NOW).owing).toBe(true);
  expect(summary("t", { ...state, rounds: [], pot: null }, NOW).owing).toBe(false);
  const even = { ...lastNight, balance: 0, sat: NOW - 60_000 };
  const unpaid = { ...lastNight, token: "u", balance: 0, owing: true, seen: NOW - 2 * DAY };
  expect(sorted([even, unpaid], NOW).current).toHaveLength(2);
  // Read again from the start page, it is not sat at.
  expect(sorted([summary("t", { ...state, rounds: [] }, NOW + 2 * DAY, even)], NOW + 2 * DAY).settled).toHaveLength(1);
});

test("a table is called by its name, or after whoever opened it", () => {
  expect([titleOf("Vermú", "Ana"), titleOf(null, "Ana")]).toEqual(["Vermú", "La mesa de Ana"]);
  expect(summary("t", { ...state, name: "Vermú" }, NOW).name).toBe("Vermú");
});

test("the day of a table goes by the calendar: past midnight it was yesterday", () => {
  expect(dayOf(NOW, NOW)).toBe("Hoy");
  expect(dayOf(NOW - 60 * 60 * 1000, NOW)).toBe("Ayer");
  expect(dayOf(NOW - 3 * DAY, NOW)).toContain("dic");
});

test("a circle has one letter, and a second one only to tell two people apart", () => {
  const all = (...names: string[]) => names.map((name) => initials(name, names));
  expect(all("Ana", "Beto", "caro")).toEqual(["A", "B", "C"]);
  expect(all("Ana", "alba", "Caro")).toEqual(["An", "Al", "C"]);
  expect(all("Elena", "Elsa")).toEqual(["El", "Es"]);
  expect(all("Marta", "María", "Mateo")).toEqual(["Ma", "Mr", "Mt"]);
  expect(all("Carlos", "Carmen", "Clara", "Ca")).toEqual(["Ca", "Cr", "Cl", "C4"]);
  expect(all("Ana", "Ana María")).toEqual(["An", "Aa"]);
  expect(all("A", "Ana")).toEqual(["A", "An"]);
  expect(all("👨‍👩‍👧 Familia", "👨‍👩‍👧 Vecinos")).toEqual(["👨‍👩‍👧f", "👨‍👩‍👧v"]);
});
