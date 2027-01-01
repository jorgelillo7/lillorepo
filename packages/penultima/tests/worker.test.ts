import { beforeEach, describe, expect, test } from "vitest";
import { TABS_PER_DAY } from "../src/app.ts";
import { KEPT_DAYS } from "../src/tab.ts";
import { paidMark } from "../web/money.js";
import { environment, phone } from "./support.ts";

let world: ReturnType<typeof environment>;
let ana: ReturnType<typeof phone>;
let beto: ReturnType<typeof phone>;
let token: string;
const ANA = 1;
const BETO = 2;

beforeEach(async () => {
  world = environment();
  ana = phone(world.env);
  beto = phone(world.env);
  token = (await (await ana.send("/api/m", { name: "Ana" })).json()).token;
  await beto.send(`/api/m/${token}/join`, { name: "Beto" });
});

const state = async (who = ana) => (await who.send(`/api/m/${token}`)).json();

describe("joining", () => {
  test("whoever has the link sits down with a name, and each browser knows who it is", async () => {
    expect((await state(ana)).me).toBe(ANA);
    expect((await state(beto)).me).toBe(BETO);
    const stranger = await state(phone(world.env));
    expect(stranger.me).toBeNull();
    expect(stranger.people.map((one: { name: string }) => one.name)).toEqual(["Ana", "Beto"]);
  });

  test("a table's address that does not exist answers 404, to read or to write", async () => {
    const other = "A".repeat(22);
    expect((await ana.send(`/api/m/${other}`)).status).toBe(404);
    expect((await ana.send(`/api/m/${other}/join`, { name: "Ana" })).status).toBe(404);
  });

  test("a name taken is refused, whatever its accents, and taking that seat works", async () => {
    const second = phone(world.env);
    const refused = await second.send(`/api/m/${token}/join`, { name: " ANÁ " });
    expect([refused.status, await refused.json()]).toEqual([409, { error: "name-taken" }]);
    expect((await (await second.send(`/api/m/${token}/join`, { person: ANA })).json()).me).toBe(ANA);
    expect((await state(ana)).me).toBe(ANA);
  });

  test("asking for a seat again, because the answer was lost, gives the same one", async () => {
    const caro = phone(world.env);
    await state(caro);
    await caro.send(`/api/m/${token}/join`, { name: "Caro" });
    const again = await caro.send(`/api/m/${token}/join`, { name: "Caro" });
    expect([again.status, (await again.json()).people.length]).toEqual([200, 3]);
  });

  test("a name keeps its emoji whole and loses what cannot be seen", async () => {
    const { people } = await ana.act(token, "add", { name: "\u200b Paca\u202e 👩‍🦰🏳️‍🌈 " });
    expect(people.at(-1).name).toBe("Paca 👩‍🦰🏳️‍🌈");
    expect(await ana.act(token, "add", { name: "\u200d\u200b" })).toEqual({ error: "name" });
  });

  test("a browser that is not at the table changes nothing", async () => {
    expect(await phone(world.env).act(token, "call", { after: 0 })).toEqual({ error: "not-seated" });
    expect((await state()).rounds).toEqual([]);
  });

  test("the browsers behind a person are never sent to a page", async () => {
    const body = await (await ana.send(`/api/m/${token}`)).text();
    expect(body).not.toContain("seats");
    expect(body).not.toMatch(/[0-9a-f]{64}/);
  });
});

describe("rounds", () => {
  test("two people calling at once open one round", async () => {
    const [first, second] = await Promise.all([ana.act(token, "call", { after: 0 }), beto.act(token, "call", { after: 0 })]);
    expect(second.rounds).toHaveLength(1);
    expect(second.rounds[0].by).toBe(first.rounds[0].by);
  });

  test("a write made while another lands is applied on top of it, not over it", async () => {
    await ana.act(token, "call", { after: 0 });
    let raced = false;
    world.hooks.before = async (sql) => {
      if (raced || !sql.startsWith("UPDATE")) return;
      raced = true;
      await beto.act(token, "pick", { round: 1, person: BETO, d: "vermu" });
    };
    await ana.act(token, "pick", { round: 1, person: ANA, d: "cana" });
    expect((await state()).rounds[0].picks).toEqual({ [ANA]: { d: "cana" }, [BETO]: { d: "vermu" } });
  });

  test("an order that arrives with the round closed is kept and marked late", async () => {
    await ana.act(token, "call", { after: 0 });
    await ana.act(token, "close", { round: 1 });
    const { rounds } = await beto.act(token, "pick", { round: 1, person: BETO, d: "mosto" });
    expect(rounds[0].picks[BETO]).toEqual({ d: "mosto", late: true });
  });

  test("anyone orders for somebody without a phone", async () => {
    await ana.act(token, "call", { after: 0 });
    const added = await ana.act(token, "add", { name: "Abuela" });
    const { rounds } = await ana.act(token, "pick", { round: 1, person: added.people.at(-1).id, d: "otra", t: "  Tinto de  verano " });
    expect(rounds[0].picks[3]).toEqual({ d: "otra", t: "Tinto de verano", as: "refresco" });
  });

  test("a soft drink keeps which one it is; a beer takes no name", async () => {
    await ana.act(token, "call", { after: 0 });
    await ana.act(token, "pick", { round: 1, person: ANA, d: "refresco", t: "Fanta limón", as: "cubata" });
    const { rounds } = await ana.act(token, "pick", { round: 1, person: BETO, d: "cana", t: "<b>" });
    expect(rounds[0].picks).toEqual({ [ANA]: { d: "refresco", t: "Fanta limón" }, [BETO]: { d: "cana" } });
  });

  test("a page that does not know the 0,0 yet still reads its name", async () => {
    await ana.act(token, "call", { after: 0 });
    await ana.act(token, "pick", { round: 1, person: ANA, d: "sin" });
    const { rounds } = await ana.act(token, "pick", { round: 1, person: BETO, d: "sin", t: "<b>" });
    expect(rounds[0].picks).toEqual({ [ANA]: { d: "sin", t: "Cerveza 0,0" }, [BETO]: { d: "sin", t: "Cerveza 0,0" } });
  });

  test("the same action sent twice counts once", async () => {
    await ana.act(token, "add", { name: "Caro" }, "same-action");
    const { people, v, error } = await ana.act(token, "add", { name: "Caro" }, "same-action");
    expect([people.length, error]).toEqual([3, undefined]);
    expect((await state()).v).toBe(v);
  });

  test("a payment noted by two people counts once, and one that nobody owes is not noted", async () => {
    await ana.act(token, "call", { after: 0 });
    await ana.act(token, "pick", { round: 1, person: ANA, d: "cana" });
    await ana.act(token, "pick", { round: 1, person: BETO, d: "cana" });
    await ana.act(token, "pay", { round: 1, payer: ANA, cents: 500 });
    await ana.act(token, "settle", { from: BETO, to: ANA, cents: 250 });
    expect((await beto.act(token, "settle", { from: BETO, to: ANA, cents: 250 })).payments).toHaveLength(1);
    expect((await beto.act(token, "settle", { from: ANA, to: BETO, cents: 100 })).payments).toHaveLength(1);
  });

  test("fifteen phones answering in the same instant all get their order in", async () => {
    await ana.act(token, "call", { after: 0 });
    const phones = await Promise.all(
      Array.from({ length: 15 }, async (_, i) => {
        const one = phone(world.env);
        return { one, me: (await (await one.send(`/api/m/${token}/join`, { name: `P${i}` })).json()).me };
      }),
    );
    const answers = await Promise.all(phones.map(({ one, me }) => one.act(token, "pick", { round: 1, person: me, d: "cana" })));
    expect(answers.filter((answer) => answer.error)).toEqual([]);
    expect(Object.keys((await state()).rounds[0].picks)).toHaveLength(15);
  });

  test("a round called by mistake is taken back, and the next one goes on from it", async () => {
    await ana.act(token, "call", { after: 0 });
    await ana.act(token, "void", { round: 1 });
    expect(await beto.act(token, "pick", { round: 1, person: BETO, d: "cana" })).toEqual({ error: "round" });
    expect((await ana.act(token, "call", { after: 1 })).rounds.at(-1)).toMatchObject({ n: 2, state: "open" });
  });

  test("anyone names the table, and an empty name takes it back", async () => {
    expect((await state()).name).toBeNull();
    expect((await beto.act(token, "name", { name: "  Vermú  del 31 " })).name).toBe("Vermú del 31");
    expect((await ana.act(token, "name", { name: " " })).name).toBeNull();
  });

  test("a table starts sharing in equal parts, and anyone changes it for everybody", async () => {
    expect((await state()).byDrink).toBe(false);
    await beto.act(token, "split", { byDrink: true });
    expect((await state()).byDrink).toBe(true);
    expect(await beto.act(token, "split", { byDrink: "yes" })).toEqual({ error: "split" });
  });

  test("the bar charges at the end: one bill for the rounds nobody paid, and the next ones wait for another", async () => {
    const drink = async (round: number) => {
      await ana.act(token, "call", { after: round - 1 });
      await ana.act(token, "pick", { round, person: ANA, d: "cana" });
      await beto.act(token, "pick", { round, person: BETO, d: "cana" });
      return beto.act(token, "close", { round });
    };
    expect((await drink(1)).rounds[0].closer).toBe(BETO);
    expect((await beto.act(token, "serve", { round: 1 })).atEnd).toBe(true);
    await drink(2);
    const billed = await ana.act(token, "bill", { payer: ANA, cents: 2000 });
    expect(billed.bills).toEqual([{ id: expect.any(Number), payer: ANA, cents: 2000 }]);
    expect(billed.rounds.map((one: { bill: number }) => one.bill)).toEqual([billed.bills[0].id, billed.bills[0].id]);
    expect(await ana.act(token, "bill", { payer: ANA, cents: 2000 })).toEqual({ error: "no-rounds" });
    expect(await ana.act(token, "pay", { round: 1, payer: ANA, cents: 100 })).toEqual({ error: "billed" });
    expect((await drink(3)).rounds[2].bill).toBeUndefined();
    const undone = await ana.act(token, "unbill", { bill: billed.bills[0].id });
    expect([undone.bills, undone.rounds[0].bill]).toEqual([[], undefined]);
  });

  test("paying the round just served goes back to paying as they go; putting an old one right does not", async () => {
    await ana.act(token, "call", { after: 0 });
    await ana.act(token, "pick", { round: 1, person: ANA, d: "cana" });
    await ana.act(token, "serve", { round: 1 });
    await ana.act(token, "call", { after: 1 });
    await ana.act(token, "pick", { round: 2, person: ANA, d: "cana" });
    expect((await ana.act(token, "pay", { round: 1, payer: ANA, cents: 100 })).atEnd).toBe(true);
    expect((await ana.act(token, "pay", { round: 2, payer: ANA, cents: 100 })).atEnd).toBe(false);
  });

  test("a round somebody has just paid does not go to the final bill", async () => {
    await ana.act(token, "call", { after: 0 });
    await ana.act(token, "pick", { round: 1, person: ANA, d: "cana" });
    await ana.act(token, "pay", { round: 1, payer: ANA, cents: 100 });
    const after = await ana.act(token, "serve", { round: 1 });
    expect([after.atEnd, after.rounds[0].served]).toEqual([false, undefined]);
  });

  test("who paid and how much can be corrected afterwards", async () => {
    await ana.act(token, "call", { after: 0 });
    await ana.act(token, "pay", { round: 1, payer: ANA, cents: 1200 });
    const { rounds } = await beto.act(token, "pay", { round: 1, payer: BETO });
    expect(rounds[0]).toMatchObject({ state: "closed", payer: BETO, cents: null });
  });

  test("two phones paying the same round at once: the first stays, and the second is told", async () => {
    await ana.act(token, "call", { after: 0 });
    const was = paidMark((await ana.act(token, "pick", { round: 1, person: ANA, d: "cana" })).rounds[0]);
    await ana.act(token, "pay", { round: 1, payer: ANA, cents: 700, was });
    expect((await beto.act(token, "pay", { round: 1, payer: BETO, cents: 800, was })).error).toBe("paid-already");
    expect((await state()).rounds[0]).toMatchObject({ payer: ANA, cents: 700 });
    // Both said the same: nobody needs to hear of it.
    expect((await beto.act(token, "pay", { round: 1, payer: ANA, cents: 700, was })).error).toBeUndefined();
    const now = paidMark((await state()).rounds[0]);
    expect((await beto.act(token, "pay", { round: 1, payer: BETO, cents: 800, was: now })).rounds[0]).toMatchObject({ payer: BETO, cents: 800 });
  });

  test("two phones putting the same bill right at once: the first stays, and the second is told", async () => {
    await ana.act(token, "call", { after: 0 });
    await ana.act(token, "pick", { round: 1, person: ANA, d: "cana" });
    await ana.act(token, "close", { round: 1 });
    const [bill] = (await ana.act(token, "bill", { payer: ANA, cents: 700 })).bills;
    const was = paidMark(bill);
    await ana.act(token, "bill", { bill: bill.id, payer: ANA, cents: 900, was });
    expect((await beto.act(token, "bill", { bill: bill.id, payer: BETO, cents: 800, was })).error).toBe("paid-already");
    expect((await state()).bills).toMatchObject([{ payer: ANA, cents: 900 }]);
  });
});

describe("limits", () => {
  test("a page that is up to date gets an empty answer", async () => {
    const { v } = await state();
    const answer = await ana.send(`/api/m/${token}?v=${v}`);
    expect([answer.status, await answer.text()]).toEqual([204, ""]);
  });

  test("a write from another site, or one that names none, is refused", async () => {
    const path = `/api/m/${token}/act`;
    const call = { id: "12345678", type: "call", after: 0 };
    expect((await ana.send(path, call, { Origin: "https://evil.test" })).status).toBe(403);
    expect((await ana.send(path, call, { "Sec-Fetch-Site": "cross-site" })).status).toBe(403);
    expect((await ana.send(path, call, { Origin: "" })).status).toBe(403);
    expect((await state()).rounds).toEqual([]);
  });

  test("odd values are refused and change nothing", async () => {
    await ana.act(token, "call", { after: 0 });
    const before = (await state()).v;
    for (const [type, more] of [
      ["pick", { round: 1, person: ANA, d: "gasolina" }],
      ["pick", { round: 1, person: ANA, d: "otra", t: " " }],
      ["pick", { round: 9, person: ANA, d: "cana" }],
      ["pick", { round: 1, person: 99, d: "cana" }],
      ["pay", { round: 1, payer: ANA, cents: -5 }],
      ["pay", { round: 1, payer: ANA, cents: 1.5 }],
      ["pay", { round: 1, payer: ANA, cents: "100" }],
      ["prices", { prices: { constructor: 100 } }],
      ["settle", { from: ANA, to: BETO, cents: -100 }],
      ["constructor", {}],
      ["add", { name: "" }],
      ["bill", { payer: ANA, cents: 100 }],
    ] as const) {
      expect(await ana.act(token, type, more), type).toHaveProperty("error");
    }
    expect((await state()).v).toBe(before);
    expect((await ana.send(`/api/m/${token}/act`, { id: "x".repeat(17_000) })).status).toBe(413);
  });

  test("a table goes two weeks after its last change, or three months if somebody still owes", async () => {
    const later = async (days: number) => {
      world.sqlite.exec(`UPDATE tabs SET expires_at = expires_at - ${days * 86400}`);
      return (await ana.send(`/api/m/${token}`)).status;
    };
    expect(await later(KEPT_DAYS.even - 1)).toBe(200);
    await ana.act(token, "call", { after: 0 });
    await ana.act(token, "pick", { round: 1, person: BETO, d: "cana" });
    await ana.act(token, "close", { round: 1 });
    expect(await later(KEPT_DAYS.pending - 1)).toBe(200);
    await ana.act(token, "pay", { round: 1, payer: ANA, cents: 250 });
    expect(await later(KEPT_DAYS.pending - 1)).toBe(200);
    await ana.act(token, "settle", { from: BETO, to: ANA, cents: 250 });
    expect(await later(KEPT_DAYS.even + 1)).toBe(404);
    expect(await ana.act(token, "call", { after: 1 })).toEqual({ error: "table" });
  });

  test("a day has room for so many new tables and no more", async () => {
    for (let i = 1; i < TABS_PER_DAY; i++) expect((await ana.send("/api/m", { name: "Ana" })).status).toBe(201);
    expect((await ana.send("/api/m", { name: "Ana" })).status).toBe(429);
  });
});
