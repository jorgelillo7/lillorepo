import { describe, expect, test } from "vitest";
import { readTicket } from "../web/ticket.js";

const read = (text: string) => readTicket(text.trim().split("\n"));
const brief = (text: string) => read(text)?.items.map(({ n, name, cents, doubt }) => [n, name, cents, ...(doubt ? [doubt] : [])]);

describe("the lines of a ticket", () => {
  test("reads quantity, name, price and amount, and nothing of what is round them", () => {
    const ticket = read(`
BAR EL INVENTO
FACTURA SIMPLIFICADA 0042
MESA 7   01/02/2030 13:05
UD DESCRIPCION   PRECIO IMPORTE
 3 CAÑA            1,80    5,40
 1 BRAVAS          6,90    6,90
TOTAL             12,30 EUR
BASE IMP 11,18  IVA 10%  1,12
TARJETA           12,30
Le atendió: NADIE`);
    expect(ticket).toMatchObject({ total: 1230, off: 0, discount: 0, tax: false, notax: false });
    expect(ticket?.items).toEqual([
      { name: "CAÑA", n: 3, cents: 540, unit: 180, doubt: null },
      { name: "BRAVAS", n: 1, cents: 690, unit: 690, doubt: null },
    ]);
  });

  test("parts two amounts read as one, and keeps the figures of a name", () => {
    expect(brief("3 Cubo Lager 6 Quintos    9,0027,00\nTOTAL: 27.0€")).toEqual([[3, "Cubo Lager 6 Quintos", 2700]]);
  });

  test("gives an amount back the comma it lost", () => {
    expect(brief("2 Kas Limon   240 4,80\nTOTAL 4,80")).toEqual([[2, "Kas Limon", 480]]);
    expect(brief("2 Kas Limon   2,40 480\n1 Pan 1,00 1,00\nTOTAL 5,80")).toEqual([[2, "Kas Limon", 480], [1, "Pan", 100]]);
  });

  test("leaves out the specks before the quantity and round the name", () => {
    expect(brief("|  A   1  Tostada 12   3,50 3,50\n! 2 T- Mosto 2,00 4,00 |\n]   TOTAL 7,50")).toEqual([[1, "Tostada 12", 350], [2, "Mosto", 400]]);
    expect(brief("74 Quinto   2,00 8,00\nTOTAL 8,00")).toEqual([[4, "Quinto", 800]]);
  });

  test("reads tickets with no price of one, with no quantity, or with it after the name", () => {
    expect(brief("3 Cañas 5,40\n1 Pan 1,00\nTOTAL 6,40")).toEqual([[3, "Cañas", 540], [1, "Pan", 100]]);
    expect(brief("Caña 1,80\nVermut casero 3,50\nTOTAL 5,30")).toEqual([[1, "Caña", 180], [1, "Vermut casero", 350]]);
    expect(brief("Cañas x4 7,20\nPan 1,00\nTOTAL 8,20")).toEqual([[4, "Cañas", 720], [1, "Pan", 100]]);
    expect(brief("CAÑA\n3 x 1,80  5,40\nBRAVAS\n1 x 6,00  6,00\nTOTAL 11,40")).toEqual([[3, "CAÑA", 540], [1, "BRAVAS", 600]]);
  });

  test("joins a name cut in two lines, whichever has the amount", () => {
    expect(brief("1 Croquetas caseras de\n  setas (6 uds)   9,50\n2 Caña 2,00 4,00\nTOTAL 13,50")?.[0]).toEqual([1, "Croquetas caseras de setas (6 uds)", 950]);
    expect(brief("1 Croquetas caseras 9,50\n  de setas\n2 Caña 2,00 4,00\nTOTAL 13,50")?.[0]).toEqual([1, "Croquetas caseras de setas", 950]);
  });

  test("adds up the same thing asked for twice", () => {
    expect(brief("Doble 3,10\nDoble 3,10\nAgua 1,80\nTOTAL 8,00")).toEqual([[2, "Doble", 620], [1, "Agua", 180]]);
  });

  test("does not take 2x1 for a quantity", () => {
    expect(brief("2x1 Mojito 8,00\n1 Pan 1,00\nTOTAL 9,00")?.[0].slice(1)).toEqual(["2x1 Mojito", 800]);
  });
});

describe("the sums of a ticket", () => {
  test("puts an amount right when only one way adds up, and says so", () => {
    expect(brief("2 Caña 1,80 8,60\n1 Pan 1,20 1,20\nTOTAL 4,80")).toEqual([[2, "Caña", 360, "fixed"], [1, "Pan", 120]]);
    expect(brief("3 Caña 1,80\n2 Pan 1,00\nTOTAL 7,40")).toEqual([[3, "Caña", 540, "fixed"], [2, "Pan", 200, "fixed"]]);
  });

  test("puts right how many there are when the amount and the price of one say it, but not in a 2x1", () => {
    expect(brief("4 Tostada 1,10 1,10\n2 Pan 1,00 2,00\nTOTAL 3,10")?.[0]).toEqual([1, "Tostada", 110, "count"]);
    expect(brief("2 Mojito 2x1 8,00 8,00\n2 Pan 1,00 2,00\nTOTAL 10,00")?.[0]).toEqual([2, "Mojito 2x1", 800]);
  });

  test("repairs nothing when several ways would do", () => {
    const ticket = read("1 Caña 2,120\n1 Pan 1,120\nTOTAL 3,32");
    expect(ticket?.items.map(({ doubt }) => doubt)).toEqual(["amount", "amount"]);
    expect(ticket?.off).not.toBe(0);
  });

  test("marks the line whose units by price are not its amount, with no total to tell", () => {
    expect(brief("2 Caña 1,80 3,60\n2 Pan 1,20 9,40")).toEqual([[2, "Caña", 360], [2, "Pan", 940, "sum"]]);
  });

  test("works out the only amount missing, and leaves two of them empty", () => {
    expect(brief("2 Caña 1,80 3,60\n1 Bravas\nTOTAL 9,60")).toEqual([[2, "Caña", 360], [1, "Bravas", 600, "fixed"]]);
    expect(brief("2 Caña 1,80 3,60\n1 Bravas\n1 Tortilla\nTOTAL 19,60")?.slice(1)).toEqual([[1, "Bravas", null, "price"], [1, "Tortilla", null, "price"]]);
  });

  test("says what is off, the discount and the VAT charged apart", () => {
    expect(read("2 Mojito 8,00 16,00\n1 Pan 1,00 1,00\nDTO. 2X1 -8,00\nTOTAL 9,00")).toMatchObject({ discount: 800, off: 0 });
    expect(read("2 Caña 2,00 4,00\n1 Tortilla 6,00 6,00\nSUBTOTAL 10,00\nIVA 10% 1,00\nTOTAL 11,00")).toMatchObject({ off: 100, tax: true });
    expect(read("2 Caña 2,00 4,00\nTOTAL 4,00\nIVA NO INCLUIDO")).toMatchObject({ off: 0, notax: true });
    expect(read("2 Caña 2,00 4,00\n1 Pan 1,00 1,00\nTOTAL 9,00")).toMatchObject({ off: 400, tax: false });
  });

  test("takes the total from the line below, or from what was paid by card, never from the cash handed over", () => {
    expect(read("2 Caña 2,00 4,00\nTOTAL\n4,00 €")?.total).toBe(400);
    expect(read("2 Caña 2,00 4,00\nTARJETA 4,00")?.total).toBe(400);
    expect(read("2 Caña 2,00 4,00\nEFECTIVO 4,00")?.total).toBe(null);
  });
});

describe("what is not a ticket", () => {
  test("is said to be nothing", () => {
    expect(read("Queridos amigos\nhoy he pensado en el mar\ny en 1998 cosas")).toBe(null);
    expect(read("")).toBe(null);
    expect(read("xx 5,56\nd8 595,30 óe 21")).toBe(null);
  });
});
