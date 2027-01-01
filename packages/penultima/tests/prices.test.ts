import { describe, expect, test } from "vitest";
import { LIMITS, act, addPerson, newTab, sit } from "../src/tab.ts";
import type { Line, Round, Tab } from "../src/types.ts";
import { accounts, billOf, lineName, lineShares, linesOf, order, orderMark, paidMark, pricesFit, potOf, settle, shares, toReview } from "../web/money.js";
import { MOST, amountFault } from "../web/euros.js";
import { environment, phone, tokenHash } from "./support.ts";

const [ANA, BETO, CARO, DANI] = [1, 2, 3, 4];
type More = Record<string, unknown>;

/** A table of four, and a way to act at it, to drink a round and to put prices to what was ordered. */
function table() {
  const tab: Tab = newTab();
  for (const name of ["Ana", "Beto", "Caro", "Dani"]) sit(tab, addPerson(tab, name), name);
  let ids = 0;
  const as = (type: string, more: More = {}, id = `action-${++ids}`) => act(tab, { id, type, ...more }, tab.people[0]);
  const drink = (picks: Record<number, string | More>) => {
    as("call", { after: tab.rounds.length });
    const round = tab.rounds.length;
    for (const [person, pick] of Object.entries(picks)) as("pick", { round, person: Number(person), ...(typeof pick === "string" ? { d: pick } : pick) });
    as("close", { round });
    return round;
  };
  /** What a page sends: the lines of those rounds, with the price of one of each. */
  const priced = (rounds: number[], prices: Record<string, number | null>, extra: Line[] = []) => {
    const some = tab.rounds.filter(({ n }) => rounds.includes(n));
    const lines = linesOf(tab, some).map((line) => ({ ...line, cents: prices[line.of!] == null ? null : prices[line.of!]! * line.n }));
    return { seen: orderMark(some), lines: [...lines, ...extra] };
  };
  const parts = (round: number) => [...shares(tab, tab.rounds[round - 1]).parts.values()];
  return { tab, as, drink, priced, parts };
}
const balances = (tab: Tab) => [...accounts(tab).values()].map(({ balance }) => balance);
const sum = (numbers: Iterable<number>) => [...numbers].reduce((a, b) => a + b, 0);
const NIGHT = { [ANA]: "cubata", [BETO]: "cubata", [CARO]: "cana", [DANI]: "cana" };

describe("the bar's prices", () => {
  test("two cubatas at 12 € and two cañas at 1.80 € are paid exactly, however the table shares", () => {
    const { tab, as, drink, priced, parts } = table();
    const round = drink(NIGHT);
    as("pay", { round, payer: ANA, cents: 2760 });
    as("split", { byDrink: true });
    expect(parts(round)).toEqual([1051, 1051, 329, 329]);
    for (const byDrink of [true, false]) {
      as("split", { byDrink });
      as("pay", { round, payer: ANA, ...priced([round], { cubata: 1200, cana: 180 }) });
      expect(parts(round)).toEqual([1200, 1200, 180, 180]);
      expect(shares(tab, tab.rounds[0])).toMatchObject({ total: 2760, estimated: false });
    }
    expect(balances(tab)).toEqual([1560, -1200, -180, -180]);
  });

  test("two bars with different prices do not touch each other, and the first only fills in the second", () => {
    const { tab, as, drink, priced, parts } = table();
    drink(NIGHT);
    as("pay", { round: 1, payer: ANA, ...priced([1], { cubata: 1200, cana: 180 }) });
    drink({ ...NIGHT, [DANI]: "vermu" });
    expect(linesOf(tab, [tab.rounds[1]]).map(({ of, cents }) => [of, cents])).toEqual([
      ["cana", 180],
      ["vermu", null],
      ["cubata", 2400],
    ]);
    as("pay", { round: 2, payer: BETO, ...priced([2], { cubata: 700, cana: 300, vermu: 400 }) });
    as("prices", { prices: { cubata: 5000 } });
    expect([parts(1), parts(2)]).toEqual([
      [1200, 1200, 180, 180],
      [700, 700, 300, 400],
    ]);
    expect(linesOf(tab, [tab.rounds[0]]).find(({ of }) => of === "cubata")?.cents).toBe(1400);
  });

  test("something nobody ordered is shared by whoever had it, by how much each one had", () => {
    const { tab, as, drink, priced, parts } = table();
    drink(NIGHT);
    const extra: Line[] = [
      { name: "Bravas", n: 1, cents: 1000, who: { [ANA]: 1, [BETO]: 1, [CARO]: 1 } },
      { name: "Cubo de botellines", n: 4, cents: 2800, who: { [CARO]: 3, [DANI]: 1 } },
    ];
    as("pay", { round: 1, payer: ANA, ...priced([1], { cubata: 1200, cana: 180 }, extra) });
    expect(parts(1)).toEqual([1200 + 334, 1200 + 333, 180 + 333 + 2100, 180 + 700]);
    expect(sum(parts(1))).toBe(shares(tab, tab.rounds[0]).total);
  });

  test("with some prices and the total, what is left goes to the lines without one, as a guess", () => {
    const { tab, as, drink, priced } = table();
    drink({ [ANA]: "cubata", [BETO]: "vermu", [CARO]: "cana", [DANI]: "cana" });
    as("pay", { round: 1, payer: ANA, cents: 2300, ...priced([1], { cubata: 1200, cana: null, vermu: null }) });
    const round = tab.rounds[0];
    // 11.00 left for a vermú of 3.00 and two cañas of 2.50.
    expect(lineShares(tab, round.lines!, round.cents)).toMatchObject({ total: 2300, off: 0, estimated: false, parts: new Map([[ANA, 1200], [BETO, 412], [CARO, 344], [DANI, 344]]), guessed: new Set([BETO, CARO, DANI]) });
  });

  test("with some prices and no total, the others count at their approximate price, as a guess", () => {
    const { tab, as, drink, priced, parts } = table();
    drink(NIGHT);
    as("pay", { round: 1, payer: ANA, ...priced([1], { cubata: 1200, cana: null }) });
    const { lines, cents } = tab.rounds[0];
    expect(parts(1)).toEqual([1200, 1200, 250, 250]);
    expect(lineShares(tab, lines!, cents)).toMatchObject({ estimated: true, guessed: new Set([CARO, DANI]) });
    expect(shares(tab, tab.rounds[0]).estimated).toBe(true);
  });

  test("a total the prices do not add up to is shared in proportion, and only if somebody says so", () => {
    const { tab, as, drink, priced, parts } = table();
    drink(NIGHT);
    const paid = { round: 1, payer: ANA, cents: 3036, ...priced([1], { cubata: 1200, cana: 180 }) };
    expect(() => as("pay", paid)).toThrow("lines-total");
    expect(tab.rounds[0]).toMatchObject({ payer: null, cents: null });
    as("pay", { ...paid, spread: true });
    expect(parts(1)).toEqual([1320, 1320, 198, 198]);
    // Prices already over the total: the ones missing count at their approximate price first.
    const over = { round: 1, payer: ANA, cents: 2000, ...priced([1], { cubata: 1200, cana: null }) };
    expect(() => as("pay", over)).toThrow("lines-total");
    as("pay", { ...over, spread: true });
    expect(sum(parts(1))).toBe(2000);
    expect(lineShares(tab, tab.rounds[0].lines!, 2000).guessed.size).toBe(4);
  });

  test("a round on the house costs nothing, and a total over free lines is shared by all", () => {
    const { tab, as, drink, priced, parts } = table();
    drink(NIGHT);
    as("pay", { round: 1, payer: ANA, ...priced([1], { cubata: 0, cana: 0 }) });
    expect(balances(tab)).toEqual([0, 0, 0, 0]);
    as("pay", { round: 1, payer: ANA, cents: 400, spread: true, ...priced([1], { cubata: 0, cana: 0 }) });
    expect(parts(1)).toEqual([100, 100, 100, 100]);
  });

  test("whatever the lines and the total, the parts add up and the payments leave all even", () => {
    let seed = 11;
    const dice = (sides: number) => (seed = (seed * 48271) % 2147483647) % sides;
    const drinks = ["cana", "doble", "vermu", "cubata", "agua", "paso"];
    for (let night = 0; night < 300; night++) {
      const { tab, as, drink, priced } = table();
      if (dice(3) === 0) as("put", { cents: 1 + dice(3000), people: [ANA, BETO], after: 0 });
      const some = () => Object.fromEntries([ANA, BETO, CARO, DANI].filter((id) => id === ANA || dice(4)).map((id) => [id, id === ANA ? "cana" : drinks[dice(6)]]));
      const prices = () => Object.fromEntries(drinks.map((d) => [d, dice(4) ? dice(2000) : null]));
      const tapas = (): Line[] => (dice(2) ? [{ name: "Tapas", n: 1 + dice(3), cents: dice(3) ? dice(4000) : null, who: { [1 + dice(4)]: 1 + dice(3), [BETO]: 1 } }] : []);
      const paid = () => ({ ...(tab.pot && dice(2) ? { pot: true } : { payer: 1 + dice(4) }), cents: dice(2) ? 1 + dice(9000) : null, spread: true });
      const together = [drink(some()), drink(some())];
      const alone = drink(some());
      as("pay", { round: alone, ...paid(), ...priced([alone], prices(), tapas()) });
      as("bill", { ...paid(), rounds: together, ...priced(together, prices(), tapas()) });
      for (let change = 0; change < 3; change++) as("pick", { round: 1 + dice(3), person: 1 + dice(4), d: drinks[dice(6)] });
      if (dice(4) === 0) as("void", { round: together[0] });
      for (const { total, parts } of [shares(tab, tab.rounds[alone - 1]), billOf(tab, tab.bills![0])]) if (parts.size) expect(sum(parts.values())).toBe(total);
      if (tab.pot) as("share");
      expect(sum(balances(tab))).toBe(0);
      for (const debt of settle(tab)) as("settle", { ...debt });
      expect(balances(tab)).toEqual([0, 0, 0, 0]);
    }
  });
});

describe("one bill for some rounds", () => {
  test("a bill takes only the rounds it is told, so two bars do not mix", () => {
    const { tab, as, drink, priced } = table();
    for (let n = 0; n < 3; n++) drink(NIGHT);
    as("bill", { payer: ANA, rounds: [1, 2], ...priced([1, 2], { cubata: 1200, cana: 180 }) });
    expect(tab.rounds.map(({ bill }) => bill)).toEqual([tab.bills![0].id, tab.bills![0].id, undefined]);
    as("bill", { payer: BETO, rounds: [3], cents: 1000, ...priced([3], { cubata: 300, cana: 200 }) });
    expect(tab.bills!.map((bill) => [...billOf(tab, bill).parts.values()])).toEqual([
      [2400, 2400, 360, 360],
      [300, 300, 200, 200],
    ]);
    expect(balances(tab)).toEqual([5520 - 2700, 1000 - 2700, -560, -560]);
  });

  test("without saying which, it takes every round still unpaid; one paid meanwhile is refused", () => {
    const { tab, as, drink } = table();
    for (let n = 0; n < 3; n++) drink(NIGHT);
    as("pay", { round: 1, payer: ANA, cents: 100 });
    for (const rounds of [[1, 2], [2, 9], [2, "3"]]) expect(() => as("bill", { payer: ANA, cents: 500, rounds })).toThrow("order-changed");
    for (const rounds of [[], "all", [1]]) expect(() => as("bill", { payer: ANA, cents: 500, rounds })).toThrow("no-rounds");
    expect(tab.bills ?? []).toEqual([]);
    as("bill", { payer: ANA, cents: 500 });
    expect(tab.rounds.map(({ bill }) => bill !== undefined)).toEqual([false, true, true]);
  });

  test("a bill noted is corrected in place and undone whole", () => {
    const { tab, as, drink, priced } = table();
    drink(NIGHT);
    drink(NIGHT);
    as("bill", { payer: ANA, cents: 5520 });
    const { id } = tab.bills![0];
    drink(NIGHT);
    as("bill", { bill: id, payer: BETO, cents: 5520, ...priced([1, 2], { cubata: 1200, cana: 180 }) });
    expect(tab.bills).toMatchObject([{ id, payer: BETO, cents: 5520 }]);
    expect(tab.rounds.map(({ bill }) => bill)).toEqual([id, id, undefined]);
    expect(balances(tab)).toEqual([-2400, 5520 - 2400, -360, -360]);
    expect(() => as("bill", { bill: 999, payer: ANA, cents: 100 })).toThrow("no-bill");
    expect(() => as("bill", { bill: id, payer: ANA, lines: null })).toThrow("cents");
    as("unbill", { bill: id });
    expect(tab.rounds.every((round) => round.bill === undefined && round.lines === undefined)).toBe(true);
  });
});

describe("an order that changes after its prices were noted", () => {
  const noted = () => {
    const all = table();
    all.drink(NIGHT);
    all.as("pay", { round: 1, payer: ANA, ...all.priced([1], { cubata: 1200, cana: 180 }) });
    return all;
  };

  test("moves to the line of what it is now, at its price, and is marked to be looked at", () => {
    const { tab, as, parts } = noted();
    as("pick", { round: 1, person: BETO, d: "cana" });
    expect(tab.rounds[0]).toMatchObject({ moved: true, lines: [{ of: "cana", n: 3, cents: 540 }, { of: "cubata", n: 1, cents: 1200 }] });
    expect(parts(1)).toEqual([1200, 180, 180, 180]);
    as("pick", { round: 1, person: CARO, d: "vermu" });
    expect(tab.rounds[0].lines!.at(-1)).toEqual({ name: "Vermú", n: 1, cents: null, who: { [CARO]: 1 }, of: "vermu", d: "vermu" });
    expect(shares(tab, tab.rounds[0]).estimated).toBe(true);
    as("pick", { round: 1, person: CARO, d: "paso" });
    expect(parts(1)).toEqual([1200, 180, 180]);
  });

  test("the same order again changes nothing, and looking at the prices takes the mark away", () => {
    const { tab, as, priced } = noted();
    as("pick", { round: 1, person: BETO, d: "cubata" });
    expect(tab.rounds[0].moved).toBeUndefined();
    as("pick", { round: 1, person: BETO, d: "cana" });
    as("pay", { round: 1, payer: CARO });
    expect(tab.rounds[0]).toMatchObject({ payer: CARO, moved: true });
    as("pay", { round: 1, payer: CARO, ...priced([1], { cubata: 1200, cana: 180 }) });
    expect(tab.rounds[0].moved).toBeUndefined();
  });

  test("the total typed stays what the bar charged", () => {
    const { tab, as, priced, parts } = noted();
    as("pay", { round: 1, payer: ANA, cents: 2760, ...priced([1], { cubata: 1200, cana: 180 }) });
    as("pick", { round: 1, person: BETO, d: "paso" });
    expect(sum(parts(1))).toBe(2760);
    expect(tab.rounds[0].moved).toBe(true);
    // Only the payer is put right: the total was already accepted.
    as("pay", { round: 1, payer: CARO, cents: 2760 });
    expect(tab.rounds[0]).toMatchObject({ payer: CARO, moved: true });
  });

  test("a line that is shared keeps its price: only who shares it changes", () => {
    const { tab, as, drink, priced, parts } = table();
    drink({ [ANA]: "tercio", [BETO]: "tercio", [CARO]: "tercio" });
    const { seen, lines } = priced([1], {});
    as("pay", { round: 1, payer: ANA, seen, lines: [{ ...lines[0], name: "Cubo", n: 1, cents: 900 }] });
    as("pick", { round: 1, person: CARO, d: "agua" });
    expect(tab.rounds[0].lines![0]).toMatchObject({ n: 1, cents: 900, who: { [ANA]: 1, [BETO]: 1 } });
    expect(parts(1)).toEqual([450, 450, 200]);
  });

  test("in a bill of several rounds, and a round of it taken back", () => {
    const { tab, as, drink, priced } = table();
    drink(NIGHT);
    drink(NIGHT);
    as("bill", { payer: ANA, ...priced([1, 2], { cubata: 1200, cana: 180 }) });
    as("pick", { round: 2, person: BETO, d: "cana" });
    const bill = () => billOf(tab, tab.bills![0]);
    expect([...bill().parts.values()]).toEqual([2400, 1380, 360, 360]);
    as("void", { round: 1 });
    expect([...bill().parts.values()]).toEqual([1200, 180, 180, 180]);
    expect(tab.bills![0].moved).toBe(true);
    as("void", { round: 2 });
    expect(tab.bills![0]).toMatchObject({ cents: null });
    expect(tab.bills![0].lines).toBeUndefined();
    expect(balances(tab)).toEqual([0, 0, 0, 0]);
  });

  test("a bill left with no price by its orders is worth a guess, and somebody is told, until it has an amount", () => {
    const { tab, as, drink, priced } = table();
    drink({ [ANA]: "cubata" });
    as("bill", { payer: BETO, ...priced([1], { cubata: 1200 }) });
    as("pick", { round: 1, person: ANA, d: "paso" });
    expect([balances(tab), toReview(tab).bills]).toEqual([[0, 0, 0, 0], []]);
    as("pick", { round: 1, person: ANA, d: "doble" });
    expect(billOf(tab, tab.bills![0])).toMatchObject({ total: 350, estimated: true });
    expect(balances(tab)).toEqual([-350, 350, 0, 0]);
    expect(toReview(tab).bills).toHaveLength(1);
    as("bill", { bill: tab.bills![0].id, payer: BETO, cents: 400 });
    expect(billOf(tab, tab.bills![0])).toMatchObject({ total: 400, estimated: false });
    expect(toReview(tab).bills).toEqual([]);
  });

  test("what changed is to be looked at until the pot that paid it is shared out", () => {
    const { tab, as, drink, priced } = table();
    as("put", { cents: 2000, people: [ANA, BETO], after: 0 });
    drink(NIGHT);
    as("pay", { round: 1, pot: true, ...priced([1], { cubata: 1200, cana: 180 }) });
    drink(NIGHT);
    as("bill", { pot: true, ...priced([2], { cubata: 1200, cana: 180 }) });
    drink(NIGHT);
    as("pay", { round: 3, payer: ANA, ...priced([3], { cubata: 1200, cana: 180 }) });
    for (const round of [1, 2, 3]) as("pick", { round, person: BETO, d: "cana" });
    const seen = () => [toReview(tab).rounds.map(({ n }) => n), toReview(tab).bills.length];
    expect(seen()).toEqual([[1, 3], 1]);
    as("share");
    expect(seen()).toEqual([[3], 0]);
  });

  test("the price of a bucket is not offered as the price of each drink", () => {
    const { tab, as, drink, priced } = table();
    const beers = { [ANA]: "tercio", [BETO]: "tercio", [CARO]: "tercio" };
    drink(beers);
    as("pay", { round: 1, payer: ANA, ...priced([1], { tercio: 350 }) });
    drink(beers);
    const { seen, lines } = priced([2], {});
    as("pay", { round: 2, payer: ANA, seen, lines: [{ ...lines[0], name: "Cubo", n: 1, cents: 900 }] });
    drink(beers);
    expect(linesOf(tab, [tab.rounds[2]])[0].cents).toBe(3 * 350);
  });

  test("what was free once is not offered as free the next time", () => {
    const { tab, as, drink, priced } = table();
    drink({ [ANA]: "cana" });
    as("pay", { round: 1, payer: ANA, ...priced([1], { cana: 180 }) });
    drink({ [ANA]: "cana" });
    as("pay", { round: 2, payer: ANA, ...priced([2], { cana: 0 }) });
    drink({ [ANA]: "cana" });
    expect(linesOf(tab, [tab.rounds[2]])[0].cents).toBe(180);
  });

  test("prices put to an order that has just changed are refused, and nothing is noted", () => {
    const { tab, as, drink, priced } = table();
    drink(NIGHT);
    const late = priced([1], { cubata: 1200, cana: 180 });
    as("pick", { round: 1, person: DANI, d: "cubata" });
    expect(() => as("pay", { round: 1, payer: ANA, ...late })).toThrow("order-changed");
    expect(tab.rounds[0].payer).toBeNull();
    as("pay", { round: 1, payer: ANA, ...priced([1], { cubata: 1200, cana: 180 }) });
    expect(balances(tab)).toEqual([2580, -1200, -180, -1200]);
  });
});

test("an amount the table would not take is told from one that is not an amount", () => {
  expect(["", "0", "1,80", "2000"].map((text) => amountFault(text))).toEqual([null, null, null, null]);
  expect(["2000,01", "9999"].map((text) => amountFault(text))).toEqual(["too-much", "too-much"]);
  expect(["x", "1,805", "12000"].map((text) => amountFault(text))).toEqual(["cents", "cents", "cents"]);
  expect([amountFault("700", 2), amountFault("700", 3)]).toEqual([null, "too-much"]);
  expect(MOST).toBe(LIMITS.cents);
});

describe("the prices on the server", () => {
  test("only sane lines are taken", () => {
    const { tab, as, drink, priced } = table();
    drink(NIGHT);
    const { seen, lines } = priced([1], { cubata: 1200, cana: 180 });
    const [good] = lines;
    const before = JSON.stringify({ ...tab, done: [] });
    for (const wrong of [
      "lines",
      [],
      [null],
      [{ ...good, name: " \u200b" }],
      [{ ...good, n: 0 }],
      [{ ...good, n: 1.5 }],
      [{ ...good, cents: -1 }],
      [{ ...good, cents: 0.5 }],
      [{ ...good, cents: LIMITS.cents + 1 }],
      [{ ...good, cents: undefined }],
      [{ ...good, who: {} }],
      [{ ...good, who: [] }],
      [{ ...good, who: { 99: 1 } }],
      [{ ...good, who: { constructor: 1 } }],
      [{ ...good, who: { [ANA]: 0 } }],
      [{ ...good, who: { [ANA]: "1" } }],
      [{ ...good, of: "gasolina" }],
      Array.from({ length: LIMITS.lines + 1 }, () => good),
    ]) {
      expect(() => as("pay", { round: 1, payer: ANA, seen, lines: wrong }), JSON.stringify(wrong)?.slice(0, 80)).toThrow("lines");
    }
    expect(() => as("pay", { round: 1, payer: ANA, seen, lines: [{ ...good, cents: LIMITS.cents }, { ...good, cents: 1 }] })).toThrow("cents");
    expect(JSON.stringify({ ...tab, done: [] })).toBe(before);
    as("pay", { round: 1, payer: ANA, seen, lines: [{ ...good, name: `  ${"Ñ".repeat(60)}`, d: "cubata", extra: "x" }] });
    expect(tab.rounds[0].lines).toEqual([{ name: "Ñ".repeat(LIMITS.line), n: 2, cents: 360, who: { [CARO]: 1, [DANI]: 1 }, of: "cana", d: "cana" }]);
  });

  test("a table holds so many lines and no more", () => {
    const { tab, as, drink, priced } = table();
    const extra = Array.from({ length: LIMITS.lines - 2 }, () => ({ name: "Tapa", n: 1, cents: 100, who: { [ANA]: 1 } }));
    const pay = (round: number) => as("pay", { round, payer: ANA, ...priced([round], {}, extra) });
    const most = LIMITS.allLines / LIMITS.lines;
    for (let n = 1; n <= most; n++) pay(drink(NIGHT));
    drink(NIGHT);
    expect(() => pay(most + 1)).toThrow("too-many-lines");
    pay(1);
    as("pay", { round: 1, payer: ANA, cents: 100, lines: null });
    expect(tab.rounds[0].lines).toBeUndefined();
    pay(most + 1);
  });

  test("a full table's prices fit in one request, and the same one sent twice counts once", async () => {
    const { env } = environment();
    const ana = phone(env);
    const { token } = await (await ana.send("/api/m", { name: "Ana" })).json();
    for (let i = 1; i < LIMITS.people; i++) await ana.act(token, "add", { name: `Persona ${i}` });
    await ana.act(token, "call", { after: 0 });
    let state = await ana.act(token, "pick", { round: 1, person: ANA, d: "cana" });
    const everybody = Object.fromEntries(state.people.map(({ id }: { id: number }) => [id, 1]));
    const lines = Array.from({ length: LIMITS.lines }, (_, i) => ({ name: `${i}`.padEnd(LIMITS.line, "ñ"), n: 1, cents: 1000, who: everybody }));
    const paid = { round: 1, payer: ANA, seen: orderMark(state.rounds), lines };
    state = await ana.act(token, "pay", paid, "the-same-tap");
    expect(state.error).toBeUndefined();
    expect(state.rounds[0].lines).toHaveLength(LIMITS.lines);
    const again = await ana.act(token, "pay", paid, "the-same-tap");
    expect([again.v, again.rounds]).toEqual([state.v, state.rounds]);
  });

  test("a bill with prices sent twice is one bill", () => {
    const { tab, as, drink, priced } = table();
    drink(NIGHT);
    const paid = { payer: ANA, rounds: [1], ...priced([1], { cubata: 1200, cana: 180 }) };
    as("bill", paid, "the-same-tap");
    as("bill", paid, "the-same-tap");
    expect(tab.bills).toHaveLength(1);
    expect(balances(tab)).toEqual([1560, -1200, -180, -180]);
  });

  test("a table stored before there were prices gives the same accounts, and can have them", async () => {
    const { env, sqlite } = environment();
    const ana = phone(env);
    const { token } = await (await ana.send("/api/m", { name: "Ana" })).json();
    const { doc } = sqlite.prepare("SELECT doc FROM tabs").get() as { doc: string };
    const picks = { 1: { d: "cubata", t: "Ron con Coca-Cola" }, 2: { d: "cana" }, 3: { d: "otra", t: "Clara", as: "cana" } };
    const old = {
      ...JSON.parse(doc),
      byDrink: true,
      next: 11,
      rounds: [
        { n: 1, by: 1, state: "closed", payer: 1, cents: 2000, picks, closer: 1 },
        { n: 2, by: 1, state: "closed", payer: 2, cents: null, picks },
        { n: 3, by: 1, state: "closed", payer: null, cents: null, picks, served: true, bill: 10 },
      ],
      bills: [{ id: 10, payer: 3, cents: 1300 }],
      payments: [{ id: 9, from: 1, to: 3, cents: 100 }],
    };
    old.people.push({ id: 2, name: "Beto", gone: false, seats: [] }, { id: 3, name: "Caro", gone: false, seats: [] });
    sqlite.prepare("UPDATE tabs SET doc = ?, version = 7 WHERE token_hash = ?").run(JSON.stringify(old), await tokenHash(token));
    const read = await (await ana.send(`/api/m/${token}`)).json();
    expect(read.rounds).toEqual(old.rounds);
    // Weights 800, 250 and 250 of 20.00 €, the 13.00 € they add up to, and 13.00 €; and the payment.
    expect(balances(read)).toEqual([2000 - 1231 - 800 - 800 + 100, 1300 - 385 - 250 - 250, 1300 - 384 - 250 - 250 - 100]);
    const seen = orderMark([read.rounds[0]]);
    const lines = linesOf(read, [read.rounds[0]]).map((line) => ({ ...line, cents: 500 }));
    const priced = await ana.act(token, "pay", { round: 1, payer: 1, seen, lines });
    expect([...shares(priced, priced.rounds[0]).parts.values()]).toEqual([500, 500, 500]);
  });

  test("the pot pays what the prices add up to", () => {
    const { tab, as, drink, priced } = table();
    as("put", { cents: 2000, people: [ANA, BETO, CARO, DANI], after: 0 });
    drink(NIGHT);
    as("pay", { round: 1, pot: true, ...priced([1], { cubata: 1200, cana: 180 }) });
    expect(potOf(tab)).toEqual({ put: 8000, spent: 2760, left: 5240, estimated: false });
    drink(NIGHT);
    as("bill", { pot: true, ...priced([2], { cubata: 1200, cana: null }) });
    expect(potOf(tab)).toMatchObject({ spent: 2760 + 2900, estimated: true });
  });
});

test("the lines start as the list for the bar, one of each drink in all the rounds of a bill", () => {
  const { tab, drink } = table();
  drink({ [ANA]: { d: "cubata", t: "Ron con Coca-Cola" }, [BETO]: { d: "otra", t: "Clara", as: "cana" }, [CARO]: "cana" });
  drink({ [ANA]: { d: "cubata", t: "ron con coca-cola" }, [BETO]: "cana", [CARO]: "cana", [DANI]: "paso" });
  const lines = linesOf(tab, tab.rounds);
  expect(lines.map(({ name, n, who }) => [name, n, who])).toEqual([
    ["Cañas", 3, { [BETO]: 1, [CARO]: 2 }],
    ["Ron con Coca-Cola", 2, { [ANA]: 2 }],
    ["Clara", 1, { [BETO]: 1 }],
  ]);
  expect(lines.at(-1)).toMatchObject({ of: "otra:clara", d: "cana" });
  expect(sum(lines.map(({ n }) => n))).toBe(sum(tab.rounds.flatMap((round: Round) => order(round).map(({ count }) => count))));
  expect([lineName({ ...lines[0], n: 1 }), lineName({ ...lines[0], name: "Cubo", n: 1 })]).toEqual(["Caña", "Cubo"]);
});

describe("two phones at the same bill", () => {
  const seen = (tab: Tab) => paidMark(tab.rounds[0]);
  const paid = () => {
    const all = table();
    all.drink(NIGHT);
    all.as("pay", { round: 1, payer: ANA, cents: null, ...all.priced([1], { cubata: 1000, cana: 200 }) });
    return all;
  };

  test("putting right its prices: the first stays, and the second is told", () => {
    const { tab, as, priced } = paid();
    const was = seen(tab);
    as("pay", { round: 1, payer: ANA, cents: null, was, ...priced([1], { cubata: 1200, cana: 200 }) });
    const first = structuredClone(tab.rounds);
    const second = { round: 1, payer: ANA, cents: null, ...priced([1], { cubata: 1000, cana: 250 }) };
    expect(() => as("pay", { ...second, was })).toThrow("paid-already");
    expect(tab.rounds).toEqual(first);
    as("pay", { ...second, was: seen(tab) });
    expect(tab.rounds[0].lines?.map(({ cents }) => cents)).toEqual([500, 2000]);
  });

  test("a total typed over somebody's prices keeps them when they agree, and the table takes it", () => {
    const { tab, as, priced } = paid();
    const [one] = tab.rounds;
    const again = (cents: number | null) => as("pay", { round: 1, payer: BETO, cents, was: seen(tab) });
    const fits = (cents: number | null) => pricesFit(tab, one, cents);
    // The prices add up to 24.00 €, with no total noted.
    expect([null, 2400, 2500, 2300].map(fits)).toEqual([true, true, false, false]);
    again(2400);
    expect([one.payer, one.cents, one.lines?.length]).toEqual([BETO, 2400, 2]);
    expect(() => again(2500)).toThrow("lines-total");
    // One price missing takes what the total leaves, if it leaves something.
    as("pay", { round: 1, payer: ANA, cents: null, ...priced([1], { cubata: 1000, cana: null }) });
    expect([2500, 1900].map(fits)).toEqual([true, false]);
    // A discount shared out: the same total is the same bill, and the whole price takes it away.
    as("pay", { round: 1, payer: ANA, cents: 2000, spread: true, ...priced([1], { cubata: 1000, cana: 200 }) });
    expect([2000, 2400, 2100].map(fits)).toEqual([true, true, false]);
    again(2000);
    again(2400);
    expect(one.lines).toHaveLength(2);
  });

  test("changing only who paid does not bring old prices back", () => {
    const { tab, as, priced } = paid();
    const was = seen(tab);
    as("pay", { round: 1, payer: ANA, cents: null, was, ...priced([1], { cubata: 1200, cana: 200 }) });
    expect(() => as("pay", { round: 1, payer: BETO, cents: null, was, ...priced([1], { cubata: 1000, cana: 200 }) })).toThrow("paid-already");
    expect(tab.rounds[0].payer).toBe(ANA);
  });

  test("both with the same prices: nobody hears of it, and the same in a bill", () => {
    const { tab, as, priced } = paid();
    const was = seen(tab);
    const same = { payer: ANA, cents: null, ...priced([1], { cubata: 1200, cana: 200 }) };
    as("pay", { round: 1, was, ...same });
    expect(() => as("pay", { round: 1, was, ...same })).not.toThrow();
    const other = table();
    other.drink(NIGHT);
    other.as("bill", { payer: ANA, ...other.priced([1], { cubata: 1000, cana: 200 }) });
    const [bill] = other.tab.bills!;
    const old = paidMark(bill);
    other.as("bill", { bill: bill.id, payer: ANA, was: old, ...other.priced([1], { cubata: 1200, cana: 200 }) });
    expect(() => other.as("bill", { bill: bill.id, payer: ANA, was: old, ...other.priced([1], { cubata: 900, cana: 200 }) })).toThrow("paid-already");
    expect(() => other.as("bill", { bill: bill.id, payer: ANA, was: old, ...other.priced([1], { cubata: 1200, cana: 200 }) })).not.toThrow();
  });

  test("the mark is short however long the bill is, the page and the table make the same one, and nothing else is taken for it", () => {
    const { as } = paid();
    const lines = Array.from({ length: 40 }, (_, i) => ({ name: ` Tapa  ${i}`, n: 1, cents: i, who: { 2: 1, 1: 1 } }));
    const mark = paidMark({ payer: ANA, cents: null, lines });
    expect(mark.length).toBeLessThan(64);
    expect(paidMark({ payer: ANA, cents: null, lines: lines.map((line) => ({ ...line, name: line.name.trim().replace("  ", " "), who: { 1: 1, 2: 1 }, d: "cana" })) })).toBe(mark);
    for (const was of [7, {}, "x".repeat(65), null]) expect(() => as("pay", { round: 1, payer: BETO, cents: 100, was })).toThrow("was");
    // A page from before says nothing of it.
    expect(() => as("pay", { round: 1, payer: BETO, cents: 100, lines: null })).not.toThrow();
  });
});
