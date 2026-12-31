import { expect, test } from "vitest";
import { linesFrom, type Drafted } from "../web/match.js";
import { lineShares } from "../web/money.js";
import { readTicket } from "../web/ticket.js";
import { chance, isDoubtful, printTicket, spoil, wrongIn } from "./tickets.js";

// `FUZZ=60000 npx vitest run tests/fuzz.test.ts` is the long run; it writes what passed in silence.
const LONG = Number(process.env.FUZZ ?? 0);
const RUNS = LONG || 3000;
/** How many of a hundred thousand spoiled tickets may be read wrong with nothing said. */
const SILENT = { amount: 25, count: 200 };
/** And how many that are read well may be doubted, of a hundred thousand. */
const NEEDLESS = { whole: 0, light: 17_000 };

const DRINKS = [["cana", "Caña"], ["doble", "Doble"], ["tercio", "Tercio"], ["vermu", "Vermú"], ["vino", "Vino tinto"], ["refresco", "Coca-Cola"], ["agua", "Agua"], ["cafe", "Café solo"]];
const tab = { people: [1, 2, 3, 4].map((id) => ({ id })), prices: {} } as unknown as Parameters<typeof lineShares>[0];

test("spoiled tickets: what is shared is the total, and hardly any is wrong in silence", () => [7, 11].forEach(spoiled), 600_000);

function spoiled(seed: number) {
  const luck = chance(seed);
  const count = { runs: 0, unread: 0, amount: 0, count: 0, whole: 0, wholeDoubted: 0, light: 0, lightDoubted: 0 };
  for (let run = 0; run < RUNS; run++) {
    const { text, sold, total } = printTicket(luck);
    const times = luck.pick([0, 1, 1, 2, 3]);
    const seen = spoil(text, times, luck);
    const ticket = readTicket(seen);
    const about = `${text.join(" / ")}\n> ${seen.join(" / ")}`;
    count.runs++;
    if (!ticket) {
      count.unread++;
      continue;
    }
    const wrong = wrongIn(ticket, sold);
    const doubtful = isDoubtful(ticket);
    if (!wrong && text.some((line) => line.startsWith("TOTAL")) && ticket.total === total && times < 2) {
      const kind = times ? "light" : "whole";
      count[kind]++;
      if (doubtful) count[`${kind}Doubted`]++;
      if (doubtful && LONG) console.log("needless", about, JSON.stringify(ticket));
    }
    if (wrong && !doubtful) {
      count[wrong]++;
      if (LONG) console.log(wrong, about, JSON.stringify(ticket));
    }

    const orders = DRINKS.filter(() => luck.some(0.4)).map(([d, name]) => {
      const who = Object.fromEntries([1, 2, 3, 4].filter(() => luck.some(0.5)).map((id) => [id, luck.int(1, 2)]));
      const n = Object.values(who).reduce((a, b) => a + b, 0);
      return { d, of: d, name, n, cents: null, who } as Drafted;
    });
    const { lines } = linesFrom(ticket.items, orders.filter(({ n }) => n), [1, 2, 3, 4]);
    const priced = (all: { cents: number | null }[]) => all.reduce((sum, { cents }) => sum + (cents ?? 0), 0);
    if (ticket.items.every(({ cents }) => cents !== null)) expect(priced(lines), about).toBe(priced(ticket.items));
    const { parts, total: shared } = lineShares(tab, lines, ticket.total);
    expect([...parts.values()].reduce((a, b) => a + b, 0), about).toBe(shared);
    expect(Math.min(...parts.values()), about).toBeGreaterThanOrEqual(0);
  }
  if (LONG) console.log(JSON.stringify(count));
  const of = (part: number, all: number) => Math.round((part / all) * 100_000);
  expect(of(count.amount, count.runs)).toBeLessThanOrEqual(SILENT.amount);
  expect(of(count.count, count.runs)).toBeLessThanOrEqual(SILENT.count);
  expect(of(count.wholeDoubted, count.whole)).toBeLessThanOrEqual(NEEDLESS.whole);
  expect(of(count.lightDoubted, count.light)).toBeLessThanOrEqual(NEEDLESS.light);
}
