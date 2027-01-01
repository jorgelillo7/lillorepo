import { describe, expect, test } from "vitest";
import { alike, couldBe, explains, gapOf, handOnly, linesFrom, mainOf, matchTicket, namesKnown, nameKey, offersOf, pending, strayOf, theirPrices, without } from "../web/match.js";
import { DRINK, DRINKS, OTHERS, mixed } from "../web/drinks.js";
import { lineName, lineShares, linesOf, order as listed } from "../web/money.js";
import { readTicket } from "../web/ticket.js";
import type { Drafted } from "../web/match.js";
import type { Item } from "../web/ticket.js";

const item = (n: number, name: string, cents: number | null = n * 100): Item => ({ n, name, cents, unit: null, doubt: null });
const order = (of: string, n: number, name: string, who: Record<string, number> = { 1: n }): Drafted => ({ of, n, name, cents: null, who });
/** What goes with what, and how sure it is. */
const pairs = (items: Item[], orders: Drafted[], known?: Map<string, string>) =>
  matchTicket(items, orders, known)
    .map((pair) => [pair.how, pair.items.map((i) => items[i].name).join("+"), pair.orders.map((o) => orders[o].name).join("+")])
    .sort((a, b) => a[1].localeCompare(b[1], "es"));

describe("a ticket against what was ordered", () => {
  test("is certain of a drink by its name, and tells the plain one from the zero", () => {
    expect(
      pairs(
        [item(3, "CAÑA"), item(1, "COCA COLA"), item(2, "COCA COLA ZERO")],
        [order("cana", 3, "Cañas"), order("refresco:coca-cola zero", 2, "Coca-Cola Zero"), order("refresco:coca-cola", 1, "Coca-Cola")],
      ),
    ).toEqual([["sure", "CAÑA", "Cañas"], ["sure", "COCA COLA", "Coca-Cola"], ["sure", "COCA COLA ZERO", "Coca-Cola Zero"]]);
  });

  test("knows a name typed with slips, as it sounds or without its accents", () => {
    expect(pairs([item(1, "HEINEKEN 33CL"), item(2, "MAHOU")], [order("otra:eneken", 1, "Eneken"), order("otra:maou", 2, "Maou")])).toEqual([["sure", "HEINEKEN 33CL", "Eneken"], ["sure", "MAHOU", "Maou"]]);
    expect(pairs([item(1, "Tinto Verano")], [order("otra:tinto de berano", 1, "Tinto de berano")])).toEqual([["sure", "Tinto Verano", "Tinto de berano"]]);
    expect(alike("cana", "cafe")).toBe(false);
  });

  test("only suggests by the brand, and by what is left when nothing else fits", () => {
    expect(pairs([item(2, "Mahou")], [order("tercio", 2, "Tercios")])).toEqual([["guess", "Mahou", "Tercios"]]);
    expect(pairs([item(5, "Combinados")], [order("cubata:ron", 2, "Ron"), order("cubata:ginebra", 3, "Ginebra")])).toEqual([["guess", "Combinados", "Ron+Ginebra"]]);
    expect(pairs([item(3, "Caña"), item(2, "Radler")], [order("otra:clara", 2, "Clara"), order("cana", 3, "Cañas")])).toEqual([["sure", "Caña", "Cañas"], ["guess", "Radler", "Clara"]]);
  });

  test("does not choose when two could be", () => {
    expect(pairs([item(2, "Cerveza"), item(2, "Mahou")], [order("cana", 2, "Cañas"), order("tercio", 2, "Tercios")])).toEqual([]);
    expect(pairs([item(3, "Radler")], [order("otra:clara", 2, "Clara")])).toEqual([]);
  });

  test("does not take one brand or spirit for another", () => {
    expect(pairs([item(1, "FANTA LIMON")], [order("refresco:coca-cola zero", 1, "Coca-Cola Zero")])).toEqual([]);
    expect(pairs([item(1, "TONICA")], [order("refresco:coca-cola", 1, "Coca-Cola")])).toEqual([]);
    expect(pairs([item(1, "GIN TONIC")], [order("cubata:ron con coca-cola", 1, "Ron con Coca-Cola")])).toEqual([]);
    expect(pairs([item(1, "JB COLA")], [order("cubata:whisky con coca-cola", 1, "Whisky con Coca-Cola")])).toEqual([["guess", "JB COLA", "Whisky con Coca-Cola"]]);
    expect(pairs([item(1, "Verdejo"), item(1, "Rioja")], [order("vino:vino tinto", 1, "Vino tinto"), order("vino:vino blanco", 1, "Vino blanco")])).toEqual([["guess", "Rioja", "Vino tinto"], ["guess", "Verdejo", "Vino blanco"]]);
  });

  test("does not take for certain a dish or another drink with the name in it", () => {
    const wine = order("vino:vino tinto", 1, "Vino tinto");
    const sure = (name: string, of: Drafted) => pairs([item(1, name)], [of]).some(([how]) => how === "sure");
    expect(pairs([item(1, "Rioja"), item(1, "Carrillera al vino tinto", 1400)], [wine])).toEqual([["guess", "Rioja", "Vino tinto"]]);
    expect(pairs([item(1, "Rioja"), item(1, "Carrillera vino tinto", 1400)], [wine])).toEqual([["guess", "Rioja", "Vino tinto"]]);
    expect(sure("Carrillera vino tinto", wine)).toBe(false);
    expect(sure("Botella vino tinto", wine)).toBe(false);
    expect(sure("Solomillo al whisky", order("cubata:whisky", 1, "Whisky"))).toBe(false);
    expect(sure("Chorizo a la sidra", order("otra:sidra", 1, "Sidra"))).toBe(false);
    expect(sure("Tarta de vermut", order("vermu", 1, "Vermú"))).toBe(false);
    expect(sure("Cafe doble", order("doble", 1, "Doble"))).toBe(false);
    expect(sure("Cerveza", order("otra:cerveza sin", 1, "Cerveza sin"))).toBe(false);
    expect(sure("Caña 0,0", order("cana", 1, "Caña"))).toBe(false);
    expect(sure("CERVEZA SIN ALCOHOL", order("otra:cerveza sin", 1, "Cerveza sin"))).toBe(true);
    expect(sure("AGUA MINERAL SIN GAS 50CL", order("agua:agua sin gas", 1, "Agua sin gas"))).toBe(true);
    expect(sure("AGUA CON GAS", order("agua:agua sin gas", 1, "Agua sin gas"))).toBe(false);
  });

  test("the beer without goes with the one without", () => {
    expect(pairs([item(1, "Cerveza"), item(1, "Mahou 0.0")], [order("otra:cerveza sin", 1, "Cerveza sin"), order("tercio", 1, "Tercio")])).toEqual([["guess", "Cerveza", "Tercio"], ["guess", "Mahou 0.0", "Cerveza sin"]]);
  });

  test("offers for a line only the orders it could be", () => {
    const [red, beer] = [order("vino:vino tinto", 1, "Vino tinto"), order("cana", 1, "Caña")];
    expect([red, beer].map((one) => couldBe("Copa de Rioja", one))).toEqual([true, false]);
    expect(couldBe("Mojito", beer)).toBe(true);
    const beers = [order("cana", 3, "Cañas"), order("doble", 3, "Dobles"), order("tercio", 3, "Tercios")];
    for (const name of ["BOTELLIN", "TERCIO", "QUINTO", "CAÑA", "DOBLE"]) {
      expect(beers.map((one) => couldBe(name, one)), name).toEqual([true, true, true]);
      expect(pairs([item(3, name)], beers.filter((one) => !linesFrom([item(3, name)], [one], [1]).lines[0].cents)), name).toEqual([]);
    }
    expect(couldBe("BOTELLIN", red)).toBe(false);
    expect(couldBe("Bravas", beer)).toBe(false);
  });

  test("does not take food for a drink", () => {
    expect(pairs([item(2, "Caña de lomo")], [order("cana", 2, "Cañas")])).toEqual([]);
    expect(pairs([item(1, "Tortilla")], [order("otra:clara", 1, "Clara")])).toEqual([]);
  });

  test("remembers what the table said a name was", () => {
    const known = namesKnown([{ name: "Rubia Especial", of: "tercio" }, { name: "Cañas", of: "cana" }, { name: "Pan" }]);
    expect([...known]).toEqual([[nameKey("rubia especial"), "tercio"]]);
    expect(pairs([item(4, "RUBIA ESPECIAL")], [order("tercio", 2, "Tercios"), order("cana", 2, "Cañas")], known)).toEqual([["known", "RUBIA ESPECIAL", "Tercios"]]);
  });
});

describe("the lines a ticket leaves", () => {
  const everybody = [1, 2, 3];
  const total = (lines: Drafted[]) => lines.reduce((sum, { cents }) => sum + (cents ?? 0), 0);

  test("drops nothing: neither an order the ticket does not have nor a line nobody ordered", () => {
    const { lines } = linesFrom([item(3, "Caña", 540), item(1, "Tortilla", 900)], [order("cana", 3, "Cañas"), order("vermu", 1, "Vermú")], everybody);
    expect(lines).toMatchObject([
      { of: "cana", cents: 540, how: "sure" },
      { of: "vermu", cents: null, absent: true },
      { name: "Tortilla", cents: 900, ask: true, who: { 1: 1, 2: 1, 3: 1 } },
    ]);
  });

  test("shares a bucket among whoever drank beer, by how many they had", () => {
    const { lines } = linesFrom([item(3, "Cubo Lager 6 Quintos", 2700)], [order("tercio", 12, "Tercios", { 1: 8, 2: 4 }), order("cana", 3, "Cañas", { 2: 3 })], everybody);
    expect(lines).toMatchObject([
      { of: "tercio", name: "Cubo Lager 6 Quintos", cents: 2700, who: { 1: 8, 2: 7 }, how: "guess" },
      { of: "cana", cents: 0, inside: "Cubo Lager 6 Quintos" },
    ]);
  });

  test("parts one price among several orders to the cent", () => {
    const { lines } = linesFrom([item(3, "Combinados", 2000)], [order("cubata:ron", 1, "Ron"), order("cubata:ginebra", 2, "Ginebra")], everybody);
    expect(lines.map(({ cents }) => cents)).toEqual([667, 1333]);
  });

  test("says when the ticket has more or fewer than were ordered", () => {
    expect(linesFrom([item(4, "Caña", 720)], [order("cana", 3, "Cañas")], everybody).lines).toMatchObject([{ n: 4, asked: 3, cents: 720 }]);
  });

  test("keeps a line added by hand, with the ticket's price when it is there", () => {
    const { lines } = linesFrom([item(1, "BRAVAS", 650)], [{ name: "Bravas", n: 1, cents: null, who: { 2: 1 } }, { name: "Pan", n: 1, cents: 100, who: { 1: 1 } }], everybody);
    expect(lines).toMatchObject([{ name: "Bravas", cents: 650, who: { 2: 1 } }, { name: "Pan", cents: 100 }]);
  });

  test("says on the line that has the price that a bucket is a guess", () => {
    const beer = { d: "tercio" };
    const rounds = [{ 1: beer, 2: beer, 3: { d: "cana" } }, { 1: beer, 2: beer, 3: beer }].map((picks, i) => ({ n: i + 1, by: 1, state: "closed" as const, payer: null, cents: null, picks }));
    const ordered = linesOf({ people: everybody.map((id) => ({ id })), rounds, payments: [], prices: {} }, rounds);
    expect(ordered[0].of).toBe("cana");
    const { lines } = linesFrom([item(1, "Cubo 5 Tercios", 1500)], ordered, everybody);
    expect(lines.filter((line) => mainOf(lines, line)).map(({ of, cents, how }) => [of, cents, how])).toEqual([["tercio", 1500, "guess"]]);
  });

  test("counts what nobody has looked at yet", () => {
    const { lines } = linesFrom([item(3, "Caña", 540), item(1, "Tortilla", 900), item(1, "Mahou", 300)], [order("cana", 3, "Cañas"), order("tercio", 1, "Tercio"), order("vermu", 1, "Vermú")], everybody);
    expect(pending(lines).map(({ name }) => name)).toEqual(["Mahou", "Vermú", "Tortilla"]);
    expect(pending(linesFrom([item(3, "Caña", 540)], [order("cana", 3, "Cañas")], everybody).lines)).toEqual([]);
    expect(pending(linesFrom([item(4, "Caña", 540)], [order("cana", 3, "Cañas")], everybody).lines)).toHaveLength(1);
    expect(pending(linesFrom([{ ...item(3, "Caña", 540), doubt: "fixed" }], [order("cana", 3, "Cañas")], everybody).lines)).toHaveLength(1);
  });

  test("keeps a price typed before for what the ticket does not have, and counts it to be looked at", () => {
    const { lines } = linesFrom([item(3, "Caña", 540)], [order("cana", 3, "Cañas"), { ...order("vermu", 1, "Vermú"), cents: 350 }], everybody);
    expect(lines[1]).toMatchObject({ of: "vermu", cents: 350, absent: true, kept: true });
    expect(pending(lines)).toHaveLength(1);
  });

  test("adds up to the ticket, whatever fits", () => {
    const items = [item(2, "Caña", 361), item(4, "Cubo Lager", 2801), item(3, "Combinados", 2000), item(1, "Pan", 77)];
    const orders = [order("doble", 5, "Dobles"), order("cubata:ron", 1, "Ron"), order("cubata:gin", 2, "Gin"), order("cana", 2, "Cañas")];
    expect(total(linesFrom(items, orders, everybody).lines)).toBe(361 + 2801 + 2000 + 77);
  });
});

describe("a difference shared without asking", () => {
  const shared = (text: string, off: number) => {
    const ticket = readTicket(text.split("\n"))!;
    return explains(ticket, ticket.total, off);
  };

  test("is only the discount or the VAT the ticket explains to the cent", () => {
    expect(shared("2 Caña 2,00 4,00\nDTO -1,00\nTOTAL 3,00", -100)).toBe(true);
    expect(shared("2 Caña 2,00 4,00\nSUBTOTAL 4,00\nIVA 10% 0,40\nTOTAL 4,40", 40)).toBe(true);
    expect(shared("3 Caña 2,00 6,00\nDTO -1,00\nTOTAL 11,00", 500)).toBe(false);
    expect(shared("2 Caña 2,00 4,00\nTOTAL 14,00\nIVA 10,00 12,73 1,27", 1000)).toBe(false);
    expect(shared("2 Caña 2,00 4,00\nTOTAL 9,00", 500)).toBe(false);
  });

  test("is not when the lines or the total are no longer those of the ticket", () => {
    const ticket = readTicket(["2 Caña 2,00 4,00", "DTO -1,00", "TOTAL 3,00"])!;
    expect(explains(ticket, 300, -200)).toBe(false);
    expect(explains(ticket, 400, -100)).toBe(false);
  });
});

describe("what the ticket leaves without explaining", () => {
  const vermouth = order("vermu", 1, "Vermú");
  const gap = (text: string, orders: Drafted[], total?: number | null) => {
    const ticket = readTicket(text.split("\n"))!;
    return gapOf(ticket, linesFrom(ticket.items, orders, [1, 2]).lines, total === undefined ? ticket.total : total);
  };

  test("is not put in silence on an order that is not in it", () => {
    expect(gap("1 CAÑA 2,00\nTOTAL 20,00", [order("cana", 1, "Caña"), vermouth])).toMatchObject({ kind: "lost", missing: 1800, blank: [{ of: "vermu" }] });
    expect(gap("1 CAÑA 2,00\nDTO -1,00\nTOTAL 19,00", [order("cana", 1, "Caña"), vermouth])).toMatchObject({ kind: "lost", missing: 1800 });
  });

  test("is nothing when it adds up: then the order was not charged, and does not take the VAT either", () => {
    expect(gap("1 CAÑA 2,00\nTOTAL 2,00", [order("cana", 1, "Caña"), vermouth])).toMatchObject({ kind: "free", missing: 0 });
    expect(gap("1 CAÑA 2,00\nSUBTOTAL 2,00\nIVA 10% 0,20\nTOTAL 2,20", [order("cana", 1, "Caña"), vermouth])).toMatchObject({ kind: "free", missing: 0 });
  });

  test("is asked too when what has no price is on the ticket", () => {
    expect(gap("1 Caña 2,00 2,00\n1 Vermut\n1 Bravas\nTOTAL 20,00", [order("cana", 1, "Caña"), vermouth])).toMatchObject({ kind: "unread", missing: 1800 });
  });

  test("is no question with every price in its place, or no total", () => {
    expect(gap("1 CAÑA 2,00\nTOTAL 20,00", [order("cana", 1, "Caña")])).toBe(null);
    expect(gap("1 CAÑA 2,00\n1 PAN 1,00", [order("cana", 1, "Caña"), vermouth])).toBe(null);
  });
});

test("a remembered name is not that of the one without alcohol, nor that of the bottle", () => {
  for (const [said, other] of [["Mahou", "Mahou 0,0"], ["Mahou 0.0", "Mahou"], ["Verdejo", "Botella Verdejo"], ["Cerveza sin", "Cerveza"], ["Agua con gas", "Agua sin gas"]]) {
    expect(nameKey(said), `${said} / ${other}`).not.toBe(nameKey(other));
    expect(alike(nameKey(said), nameKey(other)), `${said} / ${other}`).toBe(false);
  }
  const known = namesKnown([{ name: "RUBIA ESPECIAL 33CL", of: "tercio" }, { name: "Mahou", of: "cana" }]);
  expect(known.get(nameKey("Rubia especial"))).toBe("tercio");
  expect(known.get(nameKey("MAHOU 0,0"))).toBe(undefined);
  expect(nameKey("0,0")).toBe("");
});

test("what several missing orders are given leaves the discount and the VAT for everybody", () => {
  const orders = [order("cana", 1, "Caña"), order("vermu", 1, "Vermú"), order("mosto", 1, "Mosto")];
  const tab = { people: [1, 2, 3].map((id) => ({ id })), rounds: [], payments: [], prices: {} };
  for (const [text, missing] of [["1 CAÑA 2,00\nDTO -1,00\nTOTAL 20,00", 1900], ["1 CAÑA 2,00\nSUBTOTAL 10,00\nIVA 10% 1,00\nTOTAL 11,00", 800]] as const) {
    const ticket = readTicket(text.split("\n"))!;
    const { lines } = linesFrom(ticket.items, orders, [1, 2, 3]);
    // The VAT is explained only once somebody has read it so.
    const gap = { ...gapOf(ticket, lines, ticket.total)!, explained: ticket.total! - 200 - missing, missing };
    const prices = theirPrices(tab, lines, gap, ticket.total!);
    expect(prices).toHaveLength(2);
    expect(prices[0] + prices[1]).toBe(missing);
  }
});

describe("a ticket that no longer goes with the rounds", () => {
  const typed = (line: Partial<Drafted>, text: string, read?: string) => ({ ...order("cana", 1, "Caña"), uid: 1, whole: false, text, ...(read === undefined ? {} : { read }), ...line }) as Drafted;
  const orders = [order("cana", 1, "Caña"), order("vermu", 1, "Vermú")];

  test("takes its prices and its lines with it", () => {
    const lines = [typed({ uid: 1, n: 2, cents: 400, how: "sure" }, "2,00", "2,00"), typed({ uid: 2, of: "vermu", name: "Vermú", absent: true }, ""), typed({ uid: 3, of: undefined, name: "Bravas", ticket: true, ask: true }, "6,00", "6,00")];
    expect(handOnly(lines, orders, new Set())).toMatchObject([{ of: "cana", n: 1, cents: null, text: "" }, { of: "vermu", text: "", absent: false }]);
    expect(handOnly(lines, orders, new Set())).toHaveLength(2);
  });

  test("leaves what was typed by hand", () => {
    const lines = [
      typed({ uid: 1, how: "sure" }, "2,50", "2,00"),
      typed({ uid: 2, of: "vermu", name: "Vermú", absent: true, kept: true, who: { 2: 1 } }, "3,00"),
      typed({ uid: 3, of: undefined, name: "Bravas", ticket: true }, "7,00", "6,00"),
      typed({ uid: 4, of: undefined, name: "Pan" }, "1,00"),
    ];
    expect(handOnly(lines, orders, new Set([1, 3])).map(({ name, text }) => [name, text])).toEqual([["Caña", "2,50"], ["Vermú", "3,00"], ["Bravas", "7,00"], ["Pan", "1,00"]]);
  });

  test("does not give one drink the price of the bucket, nor keeps an order that is gone", () => {
    expect(handOnly([typed({ uid: 1, how: "guess", bucket: true }, "15,00", "12,00")], orders, new Set([1]))).toMatchObject([{ of: "cana", text: "" }]);
    expect(handOnly([typed({ uid: 1, of: "tercio", how: "sure" }, "2,50", "2,00")], orders, new Set([1]))).toEqual([]);
  });
});

describe("the beer without alcohol", () => {
  const sin = order("sin:cerveza 0,0", 1, "Cerveza 0,0");
  const how = (name: string, of: Drafted) => pairs([item(1, name)], [of])[0]?.[0];

  test("has its own card beside the beers, and what was ordered by its old name stays as it was", () => {
    expect(DRINKS.map(({ id }) => id).slice(0, 5)).toEqual(["cana", "doble", "tercio", "sin", "vermu"]);
    expect(OTHERS.map(({ t }) => t)).not.toContain("Cerveza sin");
    const beer = { d: "sin", t: "Cerveza 0,0" };
    const round = { n: 1, by: 1, state: "closed" as const, payer: null, cents: null, picks: { 1: beer, 2: beer, 3: { d: "otra", t: "Cerveza sin", as: "cana" } } };
    expect(listed(round).map(({ count, name }) => [count, name])).toEqual([[2, "Cervezas 0,0"], [1, "Cerveza sin"]]);
    const tab = { people: [1, 2, 3].map((id) => ({ id })), rounds: [round], payments: [], prices: {} };
    const lines = linesOf(tab, [round]);
    expect(lines.map(lineName)).toEqual(["Cervezas 0,0", "Cerveza sin"]);
    expect(lineName({ ...lines[0], n: 1 })).toBe("Cerveza 0,0");
    expect([...lineShares(tab, lines, 900).parts.values()]).toEqual([300, 300, 300]);
  });

  test("is told on a ticket however it is written", () => {
    for (const name of ["CERVEZA SIN", "CERVEZA SIN ALCOHOL", "SIN ALCOHOL", "MAHOU 0,0", "MAHOU 0.0", "CERVEZA 00", "TOSTADA 0,0", "MAHOU TOSTADA 0,0 33CL", "0,0", "0.0", "00", "TERCIO 0,0", "HEINEKEN 0,0%", "CERVEZA S/ALCOHOL", "CAÑA 0'0", "TERCIO 0´0", "CAÑA 0 0", "CAÑA 0-0", "MAHOU S/A", "TERCIO S.A."]) expect(how(name, sin), name).toBe("sure");
  });

  test("is never taken for a plain beer without saying so, nor the other way round", () => {
    for (const plain of [order("cana", 1, "Caña"), order("doble", 1, "Doble"), order("tercio", 1, "Tercio"), order("otra:mahou", 1, "Mahou")]) {
      for (const name of ["MAHOU 0,0", "TERCIO 0,0", "CAÑA SIN", "DOBLE 00", "TOSTADA 0,0", "CERVEZA SIN ALCOHOL", "CAÑA 0'0", "TERCIO 0 0", "DOBLE 0-0", "MAHOU S/A", "TERCIO S.A."]) expect(how(name, plain), `${name} / ${plain.name}`).not.toBe("sure");
    }
    for (const name of ["CAÑA", "TERCIO", "DOBLE", "CERVEZA", "MAHOU", "CERVEZA SIN GLUTEN", "TOSTADA TOMATE", "BOCADILLO SIN QUESO", "VINO SIN ALCOHOL"]) expect(how(name, sin), name).not.toBe("sure");
    expect(pairs([item(1, "TERCIO"), item(1, "MAHOU 0,0")], [sin, order("tercio", 1, "Tercio")])).toEqual([["sure", "MAHOU 0,0", "Cerveza 0,0"], ["sure", "TERCIO", "Tercio"]]);
    expect(pairs([item(1, "TOSTADA TOMATE")], [sin])).toEqual([]);
  });
});

describe("the cola with neither sugar nor caffeine", () => {
  const zero = order("refresco:coca-cola zero", 1, "Coca-Cola Zero");
  const both = order("refresco:coca-cola zero zero", 1, "Coca-Cola Zero Zero");
  const how = (name: string, of: Drafted) => pairs([item(1, name)], [of])[0]?.[0];

  test("comes right after the Zero, alone and in a cubata", () => {
    for (const list of [DRINK.get("refresco")?.kinds, DRINK.get("cubata")?.mixers]) expect(list?.[list.indexOf("Coca-Cola Zero") + 1]).toBe("Coca-Cola Zero Zero");
    expect(mixed("Ron", "Coca-Cola Zero Zero")).toBe("Ron con Coca-Cola Zero Zero");
  });

  test("is told on a ticket however it is written", () => {
    for (const name of ["COCA COLA ZERO ZERO", "COCA ZERO ZERO", "ZERO ZERO", "ZERO SIN CAFEINA", "COCA COLA ZERO SIN CAFEINA", "COCA-COLA ZERO S/CAFEINA", "COCA COLA ZERO DESCAFEINADA"]) expect(how(name, both), name).toBe("sure");
    expect(how("RON COCA COLA ZERO ZERO", order("cubata:ron con coca-cola zero zero", 1, "Ron con Coca-Cola Zero Zero"))).toBe("sure");
  });

  test("and the Zero are only a guess for each other", () => {
    expect(how("COCA COLA ZERO", both)).toBe("guess");
    expect(how("ZERO", both)).toBe("guess");
    expect(how("COCA COLA 0,0", both)).toBe("guess");
    for (const name of ["C.COLA Z/Z", "COLA Z.Z", "ZERO 0", "COCA COLA ZERO 0"]) {
      expect(how(name, both), name).toBe("guess");
      for (const other of [zero, order("refresco:coca-cola", 1, "Coca-Cola")]) expect(how(name, other), `${name} / ${other.name}`).not.toBe("sure");
    }
    expect(how("COCA COLA ZERO ZERO", zero)).toBe("guess");
    expect(how("COCA COLA ZERO SIN AZUCAR", zero)).toBe("sure");
    expect(how("COCA COLA SIN AZUCAR", zero)).toBe("sure");
    for (const name of ["COCA COLA 0,0", "COCA COLA SIN AZUCAR", "COCA COLA SIN CAFEINA", "COCA COLA ZERO ZERO"]) expect(how(name, order("refresco:coca-cola", 1, "Coca-Cola")), name).not.toBe("sure");
    expect(pairs([item(1, "COCA COLA ZERO"), item(1, "COCA COLA ZERO ZERO")], [both, zero])).toEqual([["sure", "COCA COLA ZERO", "Coca-Cola Zero"], ["sure", "COCA COLA ZERO ZERO", "Coca-Cola Zero Zero"]]);
    expect(how("ZERO SIN CAFEINA", order("cafe:descafeinado", 1, "Descafeinado"))).toBe(undefined);
    expect(nameKey("Coca-Cola Zero")).not.toBe(nameKey("Coca-Cola Zero Zero"));
  });
});

describe("what nobody ordered, before paying", () => {
  const from = (text: string, orders: Drafted[]) => {
    const ticket = readTicket(text.split("\n"))!;
    return { ticket, lines: linesFrom(ticket.items, orders, [1, 2, 3]).lines };
  };
  const ask = (text: string, orders: Drafted[]) => {
    const { ticket, lines } = from(text, orders);
    const stray = strayOf(lines, ticket.total);
    return stray && [stray.kind, stray.lines.map(({ name }) => name), stray.offers.map(({ name }) => name)];
  };

  test("is offered first as the order that is missing", () => {
    expect(ask("3 BOTELLIN 1,80 5,40\n1 COCA COLA ZERO 2,60 2,60\nTOTAL 8,00", [order("cana", 3, "Cañas"), order("refresco:coca-cola zero zero", 1, "Coca-Cola Zero Zero")])).toEqual(["same", ["BOTELLIN"], ["Cañas"]]);
    expect(ask("1 TERCIO 3,00 3,00\nTOTAL 3,00", [order("cana", 1, "Caña")])).toEqual(["same", ["TERCIO"], ["Caña"]]);
    expect(ask("1 BRAVAS 6,00 6,00\nTOTAL 6,00", [order("cana", 1, "Caña")])).toBe(null);
  });

  test("is offered as the rest of an order that is short, and only of its kind", () => {
    const two = [order("cana", 2, "Cañas", { 1: 1, 2: 1 })];
    expect(ask("1 CAÑA 2,00 2,00\n1 TERCIO 3,00 3,00\nTOTAL 5,00", two)).toEqual(["same", ["TERCIO"], ["Cañas"]]);
    expect(ask("1 CAÑA 2,00 2,00\n1 ZUMO 3,00 3,00\nTOTAL 5,00", two)).toBe(null);
    expect(ask("1 CAÑA 2,00 2,00\n1 TERCIO SIN 3,00 3,00\nTOTAL 5,00", two)).toBe(null);
    expect(ask("1 CAÑA 2,00 2,00\n4 TERCIO 3,00 12,00\n5 PAN 6,00 30,00\nTOTAL 44,00", two)?.[0]).toBe("heavy");
  });

  test("the order with as many comes first", () => {
    const { lines } = from("2 BOTELLIN 1,80 3,60\nTOTAL 3,60", [order("cana", 3, "Cañas"), order("doble", 2, "Dobles")]);
    expect(offersOf(lines.at(-1)!, lines).map(({ name }) => name)).toEqual(["Dobles", "Cañas"]);
  });

  test("is no rest of an order when its price was not read, as the order would lose its own", () => {
    const { lines } = from("1 CAÑA 2,00 2,00\n1 TERCIO 3,00 3,00\nTOTAL 5,00", [order("cana", 2, "Cañas")]);
    const tercio = lines.at(-1)!;
    expect(offersOf(tercio, lines)).toHaveLength(1);
    expect(offersOf({ ...tercio, cents: null }, lines)).toEqual([]);
  });

  test("is asked about when it is most of a ticket that is not small, and not for a tapa", () => {
    const orders = [order("cana", 1, "Caña"), order("sin:cerveza 0,0", 1, "Cerveza 0,0")];
    const ours = "1 CAÑA 2,00 2,00\n1 CERVEZA 0,0 2,50 2,50\n";
    expect(ask(`${ours}3 COPA VINO 3,00 9,00\n2 MENU DEL DIA 12,50 25,00\nTOTAL 38,50`, orders)).toEqual(["heavy", ["COPA VINO", "MENU DEL DIA"], []]);
    expect(ask(`${ours}1 RACION CROQUETAS 9,00 9,00\n1 PAN 1,00 1,00\nTOTAL 14,50`, orders)).toBe(null);
    expect(ask("6 CAÑA 2,00 12,00\n1 JAMON 14,00 14,00\nTOTAL 26,00", [order("cana", 6, "Cañas")])?.[0]).toBe("heavy");
    expect(ask("7 CAÑA 2,00 14,00\n1 JAMON 14,00 14,00\nTOTAL 28,00", [order("cana", 7, "Cañas")])).toBe(null);
  });

  test("is not asked again once somebody has said whose it is", () => {
    const { ticket, lines } = from("1 CAÑA 2,00 2,00\n2 MENU DEL DIA 12,50 25,00\nTOTAL 27,00", [order("cana", 1, "Caña")]);
    expect(strayOf(lines, ticket.total)?.kind).toBe("heavy");
    expect(strayOf(lines.map((line) => ({ ...line, ask: false })), ticket.total)).toBe(null);
  });

  test("is nothing to look at when it was free", () => {
    const { lines } = from("1 CAÑA 2,00 2,00\n1 TAPA 0,00\nTOTAL 2,00", [order("cana", 1, "Caña")]);
    expect(lines.at(-1)).toMatchObject({ name: "TAPA", cents: 0, ask: false });
    expect(pending(lines)).toEqual([]);
  });

  test("goes out of the ticket with its amount when it is not of this table", () => {
    const { ticket, lines } = from("1 CAÑA 2,00 2,00\n3 COPA VINO 3,00 9,00\n2 MENU DEL DIA 12,50 25,00\nTOTAL 36,00", [order("cana", 1, "Caña")]);
    const theirs = lines.filter(({ ask }) => ask);
    expect(without(ticket, theirs)).toMatchObject({ total: 200, off: 0, items: [{ name: "CAÑA" }] });
    expect(without({ ...ticket, discount: 100, off: 100 }, theirs)).toBe(null);
    expect(without(ticket, [{ ...theirs[0], cents: null }])).toBe(null);
  });
});

test("a count in doubt is certain when the table ordered as many", () => {
  const read = readTicket(["2 Caña 4,00", "4Vermut 14,00", "TOTAL 18,00"])!;
  expect(read.items[1].doubt).toBe("count");
  const doubtWith = (n: number) => linesFrom(read.items, [order("vermu", n, "Vermús")], [1]).lines[0].doubt;
  expect(doubtWith(4)).toBe(null);
  expect(doubtWith(3)).toBe("count");
});
