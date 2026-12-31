import { describe, expect, test } from "vitest";
import { alike, couldBe, linesFrom, matchTicket, namesKnown, nameKey } from "../web/match.js";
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

  test("offers for a line only the orders it could be", () => {
    const [red, beer] = [order("vino:vino tinto", 1, "Vino tinto"), order("cana", 1, "Caña")];
    expect([red, beer].map((one) => couldBe("Copa de Rioja", one))).toEqual([true, false]);
    expect(couldBe("Mojito", beer)).toBe(true);
    expect(couldBe("Bravas", beer)).toBe(false);
  });

  test("does not take food for a drink", () => {
    expect(pairs([item(2, "Caña de lomo")], [order("cana", 2, "Cañas")])).toEqual([]);
    expect(pairs([item(1, "Tortilla")], [order("otra:clara", 1, "Clara")])).toEqual([]);
  });

  test("remembers what the table said a name was", () => {
    const known = namesKnown([{ name: "Rubia Especial", of: "tercio" }, { name: "Cañas", of: "cana" }, { name: "Pan" }]);
    expect([...known]).toEqual([[nameKey("rubia especial"), "tercio"]]);
    expect(pairs([item(4, "RUBIA ESPECIAL")], [order("tercio", 2, "Tercios"), order("cana", 2, "Cañas")], known)).toEqual([["sure", "RUBIA ESPECIAL", "Tercios"]]);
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

  test("adds up to the ticket, whatever fits", () => {
    const items = [item(2, "Caña", 361), item(4, "Cubo Lager", 2801), item(3, "Combinados", 2000), item(1, "Pan", 77)];
    const orders = [order("doble", 5, "Dobles"), order("cubata:ron", 1, "Ron"), order("cubata:gin", 2, "Gin"), order("cana", 2, "Cañas")];
    expect(total(linesFrom(items, orders, everybody).lines)).toBe(361 + 2801 + 2000 + 77);
  });
});
