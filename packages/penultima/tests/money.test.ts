import { describe, expect, test } from "vitest";
import { accounts, billShares, order, owing, settle, shares, split, usual, type Pick, type Round, type Tab } from "../web/money.js";

const [ANA, BETO, CARO, DANI, EVA] = [1, 2, 3, 4, 5];
const NAMES = { 1: "Ana", 2: "Beto", 3: "Caro", 4: "Dani", 5: "Eva" };

function round(n: number, payer: number | null, cents: number | null, picks: Record<number, string>): Round {
  const all: Record<string, Pick> = {};
  for (const [id, d] of Object.entries(picks)) all[id] = { d };
  return { n, by: ANA, state: "closed", payer, cents, picks: all };
}
const table = (...rounds: Round[]): Tab => ({
  people: Object.keys(NAMES).map((id) => ({ id: Number(id) })),
  rounds,
  payments: [],
  prices: {},
  byDrink: true,
});
const balances = (tab: Tab) => [...accounts(tab).values()].map(({ balance }) => balance);

describe("splitting", () => {
  test("the parts always add up to the bill, the spare cents to the largest remainders", () => {
    expect(split(1000, [800, 800, 250])).toEqual([433, 432, 135]);
    expect(split(1, [250, 250, 250])).toEqual([1, 0, 0]);
    expect(split(700, [250, 250, 250])).toEqual([234, 233, 233]);
    expect(split(500, [])).toEqual([]);
  });

  test("equal drinks, a cent left over", () => {
    const tab = table(round(1, ANA, 1000, { 1: "cana", 2: "cana", 3: "cana" }));
    expect(balances(tab)).toEqual([666, -333, -333, 0, 0]);
    expect(settle(tab)).toEqual([
      { from: BETO, to: ANA, cents: 333 },
      { from: CARO, to: ANA, cents: 333 },
    ]);
  });

  test("unless the table says otherwise, whoever drinks pays the same and whoever passes nothing", () => {
    const tab = { ...table(round(1, ANA, 800, { 1: "refresco", 2: "doble", 3: "paso" })), byDrink: false };
    expect(balances(tab)).toEqual([400, -400, 0, 0, 0]);
    tab.rounds[0].cents = null;
    expect(balances(tab)).toEqual([300, -300, 0, 0, 0]);
    expect(shares(tab, tab.rounds[0]).uneven).toBe(false);
    expect(shares(tab, round(2, ANA, null, { 1: "cubata", 2: "refresco" })).uneven).toBe(true);
  });

  test("soft drinks pay less than spirits, and whoever sits it out pays nothing", () => {
    const tab = table(round(1, BETO, 2350, { 1: "cubata", 2: "cubata", 3: "refresco", 4: "cana", 5: "paso" }));
    expect(balances(tab)).toEqual([-895, 1455, -280, -280, 0]);
    expect(settle(tab)).toEqual([
      { from: ANA, to: BETO, cents: 895 },
      { from: CARO, to: BETO, cents: 280 },
      { from: DANI, to: BETO, cents: 280 },
    ]);
  });

  test("a whole afternoon: a round without its bill, somebody who left, one creditor", () => {
    const tab = table(
      round(1, ANA, 1340, { 1: "vermu", 2: "vermu", 3: "cana", 4: "refresco", 5: "cana" }),
      round(2, BETO, null, { 1: "vermu", 2: "vermu", 3: "cana", 5: "cana" }),
      round(3, ANA, 2000, { 1: "cubata", 2: "cubata", 5: "refresco" }),
      round(4, CARO, 500, { 3: "cana", 5: "cana" }),
    );
    tab.payments.push({ id: 9, from: DANI, to: ANA, cents: 248 });
    expect(shares(tab, tab.rounds[1])).toMatchObject({ total: 1100, estimated: true });
    expect(balances(tab)).toEqual([1629, -363, -248, 0, -1018]);
    expect(settle(tab)).toEqual([
      { from: EVA, to: ANA, cents: 1018 },
      { from: BETO, to: ANA, cents: 363 },
      { from: CARO, to: ANA, cents: 248 },
    ]);
  });

  test("a payment made takes its own line away and leaves the others as they were", () => {
    const tab = table(
      round(1, ANA, 850, { 5: "cubata" }),
      round(2, ANA, 150, { 4: "cana" }),
      round(3, BETO, 600, { 3: "cubata" }),
      round(4, BETO, 350, { 4: "cana" }),
    );
    const first = settle(tab);
    expect(new Set(first.map(({ to }) => to)).size).toBe(2);
    for (let left = first.length - 1; left >= 0; left--) {
      tab.payments.push({ id: left, ...first[left] });
      expect(settle(tab)).toEqual(first.slice(0, left));
    }
    tab.payments.pop();
    expect(settle(tab)).toEqual([first[0]]);
    tab.rounds[1].cents = 1000;
    tab.payments.push(...settle(tab).map((debt, id) => ({ id: id + 10, ...debt })));
    expect(balances(tab)).toEqual([0, 0, 0, 0, 0]);
  });

  test("one bill at the end is shared by how many rounds each one drank in", () => {
    const tab = {
      ...table(
        round(1, null, null, { 1: "cana", 2: "cubata", 3: "cana" }),
        round(2, null, null, { 1: "cana", 2: "cubata", 3: "paso" }),
        round(3, CARO, 600, { 1: "cana", 3: "cana" }),
      ),
      byDrink: false,
      bills: [{ id: 9, payer: ANA, cents: 5000 }],
    };
    expect(tab.rounds.map(owing)).toEqual([true, true, false]);
    tab.rounds[0].bill = tab.rounds[1].bill = 9;
    expect(tab.rounds.map(owing)).toEqual([false, false, false]);
    // Five drinks at 10.00: Ana two, Beto two, Caro one; and Caro paid the third round.
    expect(balances(tab)).toEqual([5000 - 2000 - 300, -2000, -1000 + 300, 0, 0]);
    // By what each one drinks: Ana 500, Beto 1600 and Caro 250 of 2350.
    tab.byDrink = true;
    expect([...billShares(tab, tab.rounds.slice(0, 2), 5000).values()]).toEqual([1064, 3404, 532]);
    expect(balances(tab).reduce((a, b) => a + b, 0)).toBe(0);
  });

  test("a bill whose rounds end with nobody drinking moves no money", () => {
    const tab = { ...table({ ...round(1, null, null, { 1: "paso" }), bill: 9 }), bills: [{ id: 9, payer: ANA, cents: 5000 }] };
    expect(balances(tab)).toEqual([0, 0, 0, 0, 0]);
  });

  test("a price changed by the table weighs the split again, not the bill", () => {
    const tab = table(round(1, ANA, 1000, { 1: "cubata", 2: "refresco" }));
    tab.prices = { cubata: 900, refresco: 100 };
    expect(balances(tab)).toEqual([100, -100, 0, 0, 0]);
  });

  test("open, void and unpaid rounds move no money", () => {
    const open = { ...round(1, null, null, { 1: "cana" }), state: "open" as const };
    const cancelled = { ...round(2, ANA, 900, { 2: "cana" }), state: "void" as const };
    expect(balances(table(open, cancelled, round(3, null, null, { 3: "cana" })))).toEqual([0, 0, 0, 0, 0]);
    expect(balances(table(round(1, ANA, 900, { 2: "paso" })))).toEqual([0, 0, 0, 0, 0]);
  });

  test("over many random tables the balances add up to zero and the payments leave all even", () => {
    let seed = 7;
    const dice = (sides: number) => (seed = (seed * 48271) % 2147483647) % sides;
    const drinks = ["cana", "doble", "vermu", "cubata", "agua", "paso"];
    for (let i = 0; i < 300; i++) {
      const tab = table(
        ...Array.from({ length: 1 + dice(8) }, (_, n) =>
          round(n + 1, 1 + dice(5), dice(3) ? 1 + dice(9000) : null, Object.fromEntries([1, 2, 3, 4, 5].filter(() => dice(4)).map((id) => [id, drinks[dice(6)]]))),
        ),
      );
      expect(balances(tab).reduce((a, b) => a + b, 0)).toBe(0);
      const unpaid = tab.rounds.filter(() => dice(3) === 0);
      for (const one of unpaid) [one.payer, one.bill] = [null, 77];
      if (unpaid.length) tab.bills = [{ id: 77, payer: 1 + dice(5), cents: 1 + dice(30000) }];
      tab.byDrink = dice(2) === 0;
      expect(balances(tab).reduce((a, b) => a + b, 0)).toBe(0);
      const transfers = settle(tab);
      expect(transfers.length).toBeLessThan(5);
      for (let left = transfers.length - 1; left >= 0; left--) {
        tab.payments.push({ id: left, ...transfers[left] });
        expect(settle(tab)).toEqual(transfers.slice(0, left));
      }
      expect(balances(tab)).toEqual([0, 0, 0, 0, 0]);
    }
  });
});

describe("the bar", () => {
  test("the list groups the drinks and keeps the others by what was written", () => {
    const one = round(1, null, null, { 1: "vermu", 2: "cana", 3: "cana", 4: "paso" });
    one.picks[5] = { d: "otra", t: "Tinto de verano", late: true };
    expect(order(one).map(({ count, name, late }) => [count, name, late])).toEqual([
      [2, "Cañas", false],
      [1, "Vermú", false],
      [1, "Tinto de verano", true],
    ]);
  });

  test("soft drinks and spirits are listed by their name, and cost what their kind costs", () => {
    const one = round(1, ANA, null, { 1: "refresco", 2: "refresco", 3: "refresco", 4: "cubata" });
    one.picks[1].t = "Coca-Cola";
    one.picks[2].t = "coca-cola";
    one.picks[4].t = "Gin-tonic";
    expect(order(one).map(({ count, name, d }) => [count, name, d])).toEqual([
      [2, "Coca-Cola", "refresco"],
      [1, "Refresco", "refresco"],
      [1, "Gin-tonic", "cubata"],
    ]);
    expect(shares(table(one), one).total).toBe(3 * 250 + 800);
    expect(usual(table(one), DANI)).toEqual({ d: "cubata", t: "Gin-tonic" });
  });

  test("the usual is the latest real drink, however many rounds were sat out", () => {
    const tab = table(round(1, ANA, 500, { 1: "vermu" }), round(2, ANA, 500, { 1: "paso" }), round(3, ANA, 500, {}));
    expect(usual(tab, ANA)).toEqual({ d: "vermu" });
    expect(usual(tab, BETO)).toBeNull();
  });
});
