import { describe, expect, test } from "vitest";
import { act, addPerson, newTab, sit, unsettled } from "../src/tab.ts";
import { accounts, potOf, settle } from "../web/money.js";
import type { Tab } from "../src/types.ts";
import { environment, phone } from "./support.ts";

const [ANA, BETO, CARO] = [1, 2, 3];

/** A table of three, and a way to act at it as any of them. */
function table() {
  const tab: Tab = newTab();
  for (const name of ["Ana", "Beto", "Caro"]) sit(tab, addPerson(tab, name), name);
  let ids = 0;
  const as = (who: number, type: string, more: Record<string, unknown> = {}) =>
    act(tab, { id: `action-${++ids}`, type, ...more }, tab.people.find(({ id }) => id === who)!);
  const drink = (cents: number | null, paid: Record<string, unknown>, who = [ANA, BETO, CARO]) => {
    as(ANA, "call", { after: tab.rounds.length });
    const round = tab.rounds.length;
    for (const person of who) as(person, "pick", { round, person, d: "cana" });
    as(ANA, "close", { round });
    if (cents !== 0) as(ANA, "pay", { round, cents, ...paid });
    return round;
  };
  return { tab, as, drink };
}
const balances = (tab: Tab) => [...accounts(tab).values()].map(({ balance }) => balance);
const sum = (numbers: number[]) => numbers.reduce((a, b) => a + b, 0);

describe("the pot", () => {
  test("everybody puts the same in at once, and whoever notes it keeps it", () => {
    const { tab, as } = table();
    as(BETO, "put", { cents: 2000, people: [ANA, BETO, CARO], after: 0 });
    expect(tab.pot?.keeper).toBe(BETO);
    expect(potOf(tab)).toEqual({ put: 6000, spent: 0, left: 6000, estimated: false });
  });

  test("two phones noting the same money note it once, and more can be put in later", () => {
    const { tab, as } = table();
    as(ANA, "put", { cents: 2000, people: [ANA, BETO, CARO], after: 0 });
    expect(() => as(BETO, "put", { cents: 2000, people: [ANA, BETO, CARO], after: 0 })).toThrow("pot-changed");
    as(BETO, "put", { cents: 1000, people: [CARO], after: 3 });
    expect(potOf(tab).put).toBe(7000);
    expect(tab.pot?.keeper).toBe(ANA);
  });

  test("while it is open it pays without anybody owing anything", () => {
    const { tab, as, drink } = table();
    as(ANA, "put", { cents: 2000, people: [ANA, BETO, CARO], after: 0 });
    drink(900, { pot: true });
    expect(potOf(tab).left).toBe(5100);
    expect(balances(tab)).toEqual([0, 0, 0]);
    expect(accounts(tab).get(CARO)).toEqual({ paid: 2000, drank: 300, balance: 0 });
    expect(unsettled(tab)).toBe(true);
  });

  test("a round somebody pays on their own is owed as always, pot or not", () => {
    const { tab, as, drink } = table();
    as(ANA, "put", { cents: 2000, people: [ANA, BETO, CARO], after: 0 });
    drink(900, { payer: BETO });
    expect(balances(tab)).toEqual([-300, 600, -300]);
    expect(potOf(tab).left).toBe(6000);
  });

  test("shared out, whoever keeps it gives back what is left", () => {
    const { tab, as, drink } = table();
    as(ANA, "put", { cents: 2000, people: [ANA, BETO, CARO], after: 0 });
    drink(900, { pot: true });
    drink(1000, { pot: true }, [ANA, BETO]);
    as(CARO, "share");
    expect(balances(tab)).toEqual([-2900, 1200, 1700]);
    expect(settle(tab)).toEqual([
      { from: ANA, to: CARO, cents: 1700 },
      { from: ANA, to: BETO, cents: 1200 },
    ]);
    // What Ana holds is what is left; her own part of it is the rest.
    expect(potOf(tab).left - 2900).toBe(1200);
  });

  test("when it falls short, whoever keeps it is owed what they added", () => {
    const { tab, as, drink } = table();
    as(ANA, "put", { cents: 500, people: [ANA, BETO, CARO], after: 0 });
    drink(1800, { pot: true });
    expect(potOf(tab).left).toBe(-300);
    as(ANA, "share");
    expect(balances(tab)).toEqual([200, -100, -100]);
  });

  test("whoever drank without putting anything in owes it at the end", () => {
    const { tab, as, drink } = table();
    as(ANA, "put", { cents: 1000, people: [ANA, BETO], after: 0 });
    drink(900, { pot: true });
    as(ANA, "share");
    expect(balances(tab)).toEqual([-400, 700, -300]);
  });

  test("one bill at the end can come out of it too", () => {
    const { tab, as, drink } = table();
    as(ANA, "put", { cents: 1000, people: [ANA, BETO, CARO], after: 0 });
    const round = drink(0, {});
    as(ANA, "serve", { round });
    as(ANA, "bill", { pot: true, cents: 1500 });
    expect(potOf(tab).left).toBe(1500);
    as(ANA, "unbill", { bill: tab.bills![0].id });
    expect(potOf(tab).left).toBe(3000);
  });

  test("a round changed from the pot to a person gives the pot its money back", () => {
    const { tab, as, drink } = table();
    as(ANA, "put", { cents: 1000, people: [ANA, BETO, CARO], after: 0 });
    const round = drink(900, { pot: true });
    as(ANA, "pay", { round, payer: BETO, cents: 900 });
    expect(potOf(tab).left).toBe(3000);
    expect(balances(tab)).toEqual([-300, 600, -300]);
  });

  test("money noted by mistake is taken back, and with the last of it the pot", () => {
    const { tab, as } = table();
    as(ANA, "put", { cents: 1000, people: [ANA, BETO], after: 0 });
    for (const { id } of [...tab.pot!.puts]) as(BETO, "unput", { put: id });
    expect(tab.pot).toBeUndefined();
    expect(unsettled(tab)).toBe(false);
  });

  test("once shared out, nothing more goes in or comes out", () => {
    const { tab, as, drink } = table();
    as(ANA, "put", { cents: 1000, people: [ANA, BETO], after: 0 });
    const round = drink(900, { pot: true });
    const put = tab.pot!.puts[0].id;
    as(ANA, "share");
    const before = JSON.stringify([tab.pot, tab.rounds]);
    expect(() => as(ANA, "put", { cents: 1000, people: [CARO], after: 2 })).toThrow("pot-closed");
    expect(() => as(ANA, "unput", { put })).toThrow("pot-closed");
    expect(() => as(ANA, "pay", { round, payer: BETO, cents: 100 })).toThrow("pot-closed");
    expect(() => as(ANA, "void", { round })).toThrow("pot-closed");
    expect(() => as(ANA, "pick", { round, person: CARO, d: "vermu" })).toThrow("pot-closed");
    expect(JSON.stringify([tab.pot, tab.rounds])).toBe(before);
    const next = drink(0, {});
    expect(() => as(ANA, "pay", { round: next, pot: true, cents: 300 })).toThrow("pot-closed");
  });

  test("a round in a bill the pot paid stays as it was once shared out, and one in another bill does not", () => {
    for (const [paid, stays] of [[{ pot: true }, true], [{ payer: BETO }, false]] as const) {
      const { as, drink } = table();
      as(ANA, "put", { cents: 1000, people: [ANA, BETO], after: 0 });
      const round = drink(0, {});
      as(ANA, "bill", { cents: 900, ...paid });
      as(ANA, "share");
      const cancel = () => as(ANA, "void", { round });
      if (stays) expect(cancel).toThrow("pot-closed");
      else expect(cancel).not.toThrow();
    }
  });

  test("whatever happens, nobody's money is lost or made up", () => {
    let seed = 7;
    const dice = (n: number) => (seed = (seed * 1103515245 + 12345) % 2147483648) % n;
    for (let night = 0; night < 300; night++) {
      const { tab, as, drink } = table();
      tab.byDrink = night % 2 === 0;
      for (let step = 0; step < 8; step++) {
        const some = [ANA, BETO, CARO].filter(() => dice(3) > 0);
        if (dice(3) === 0 && some.length) as(1 + dice(3), "put", { cents: 1 + dice(3000), people: some, after: tab.pot?.puts.length ?? 0 });
        else drink(dice(4) === 0 ? null : 1 + dice(4000), tab.pot && dice(2) ? { pot: true } : { payer: 1 + dice(3) }, some);
        expect(sum(balances(tab))).toBe(0);
      }
      as(ANA, "share");
      expect(sum(balances(tab))).toBe(0);
      // Everybody ends up having paid exactly what they drank.
      const { left } = potOf(tab);
      for (const [id, { paid, drank, balance }] of accounts(tab)) expect(balance).toBe(paid - drank - (tab.pot?.keeper === id ? left : 0));
      for (const debt of settle(tab)) as(debt.from, "settle", debt as unknown as Record<string, unknown>);
      expect(balances(tab)).toEqual([0, 0, 0]);
    }
  });
});

test("the same for everybody fills in the usual of whoever has not answered, and nobody else's", () => {
  const { tab, as, drink } = table();
  drink(900, { payer: ANA }, [ANA, BETO]);
  as(ANA, "call", { after: 1 });
  as(ANA, "pick", { round: 2, person: ANA, d: "vino" });
  as(ANA, "same", { round: 2 });
  expect(tab.rounds[1].picks).toEqual({ [ANA]: { d: "vino" }, [BETO]: { d: "cana" } });
  as(ANA, "close", { round: 2 });
  as(ANA, "same", { round: 2 });
  expect(tab.rounds[1].picks[CARO]).toBeUndefined();
});

test("every phone sees the pot, and a bad request does not touch it", async () => {
  const { env } = environment();
  const ana = phone(env);
  const { token } = await (await ana.send("/api/m", { name: "Ana" })).json();
  expect((await (await ana.send(`/api/m/${token}`)).json()).pot).toBeNull();
  for (const wrong of [{ cents: 0, people: [1] }, { cents: 1000, people: [] }, { cents: 1000, people: [9] }, { cents: 1000 }]) {
    expect((await ana.act(token, "put", { after: 0, ...wrong })).error).toBeDefined();
  }
  const { pot } = await ana.act(token, "put", { cents: 1000, people: [1], after: 0 });
  expect(pot).toMatchObject({ keeper: 1, puts: [{ person: 1, cents: 1000 }] });
});
