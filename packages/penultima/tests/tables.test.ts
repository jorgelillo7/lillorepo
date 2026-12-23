import { expect, test } from "vitest";
import { dayOf, keep, summary } from "../web/tables.js";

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
  expect(summary("t", state, NOW)).toEqual({ token: "t", host: "Ana", since: NOW, seen: NOW, people: 2, balance: -300, open: false });
  expect(summary("t", state, NOW, { token: "t", host: "Ana", since: 5 }).since).toBe(5);
});

test("the latest table goes first, once, and the ones long gone are left out", () => {
  const list = [
    { token: "a", host: "A", seen: NOW - DAY },
    { token: "old", host: "B", seen: NOW - 31 * DAY },
    { token: "t", host: "Ana", seen: NOW - DAY },
    { token: "kept-before", host: "C" },
  ];
  expect(keep(list, summary("t", state, NOW)).map(({ token }) => token)).toEqual(["t", "a", "kept-before"]);
});

test("the day of a table goes by the calendar: past midnight it was yesterday", () => {
  expect(dayOf(NOW, NOW)).toBe("Hoy");
  expect(dayOf(NOW - 60 * 60 * 1000, NOW)).toBe("Ayer");
  expect(dayOf(NOW - 3 * DAY, NOW)).toContain("dic");
});
