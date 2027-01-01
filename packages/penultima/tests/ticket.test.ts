import { describe, expect, test } from "vitest";
import { agreed, hasLooseCounts, readTicket } from "../web/ticket.js";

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

describe("a difference the ticket does not explain", () => {
  const explained = (text: string) => {
    const ticket = read(text)!;
    return ticket.off === 0 || ticket.tax;
  };

  test("a line with how many and an amount is something sold, whatever its words", () => {
    expect(brief("2 CAÑA 2,00 4,00\n1 PROMO CUBO 12,00 12,00\nTOTAL 16,00")).toEqual([[2, "CAÑA", 400], [1, "PROMO CUBO", 1200]]);
    expect(brief("2 Caña 2,00 4,00\n1 Pizza base fina 9,00 9,00\nTOTAL 13,00")).toEqual([[2, "Caña", 400], [1, "Pizza base fina", 900]]);
    expect(read("2 Caña 2,00 4,00\n1 CAFE DESC. 1,50 1,50\nTOTAL 5,50")).toMatchObject({ discount: 0, off: 0, items: [{}, { name: "CAFE DESC.", cents: 150 }] });
    expect(brief("Caña 2,00\nPizza base fina 9,00\nCafe desc. 1,50\nTOTAL 12,50")).toEqual([[1, "Caña", 200], [1, "Pizza base fina", 900], [1, "Cafe desc.", 150]]);
  });

  test("a discount does not hide a line that was lost", () => {
    expect(read("3 Caña 2,00 6,00\nDTO -1,00\nTOTAL 11,00")).toMatchObject({ discount: 100, off: 600, tax: false });
  });

  test("the rate, the base or any other number of the VAT is not its quota", () => {
    expect(explained("2 Caña 2,00 4,00\nTOTAL 14,00\nIVA 10,00 12,73 1,27")).toBe(false);
    expect(explained("2 Caña 2,00 4,00\nTOTAL 14,00\nIVA 10,00 % 1,27")).toBe(false);
    expect(explained("2 Caña 2,00 4,00\nTOTAL 13,00\nIVA 9,00")).toBe(false);
    expect(explained("2 Caña 2,00 4,00\nIVA INCLUIDO\nIVA 10% 0,40\nTOTAL 4,40")).toBe(false);
    expect(read("2 Caña 2,00 4,00\n1 Tapa 1,20 9,40\nIVA 4,00 % 1,00\nTOTAL 17,40")?.items[1].doubt).toBe("sum");
  });

  test("a VAT that would explain it is not taken for it unless the ticket says it goes apart", () => {
    expect(read("2 Caña 2,00 4,00\nIVA 10% 0,40\nTOTAL 4,40")).toMatchObject({ off: 40, tax: false, vat: true });
    expect(read("2 Caña 2,00 4,00\nBASE 4,00 IVA 10% 0,40\nTOTAL 4,40")).toMatchObject({ off: 40, tax: false, vat: true });
    expect(read("2 Caña 2,00 4,00\nSUBTOTAL 4,00\nIVA 10% 0,40\nTOTAL 4,40")).toMatchObject({ off: 40, tax: true, vat: false });
    expect(read("2 Caña 2,00 4,00\nIVA 10% 0,40\nTOTAL 4,40\nPRECIOS SIN IVA")).toMatchObject({ off: 40, tax: true });
    expect(read("2 Caña 2,00 4,00\nTOTAL 9,00")).toMatchObject({ tax: false, vat: false });
  });

  test("the VAT of two rates is its two quotas over what the lines add up to", () => {
    expect(read("2 Copa 5,00 10,00\n1 Racion 20,00 20,00\nSUBTOTAL 30,00\nBASE 10,00 IVA 21% 2,10\nBASE 20,00 IVA 10% 2,00\nTOTAL 34,10")).toMatchObject({ off: 410, tax: true });
    expect(explained("2 Copa 5,00 10,00\n1 Pan 5,00 5,00\nBASE 10,00 IVA 21% 2,10\nBASE 20,00 IVA 10% 2,00\nTOTAL 34,10")).toBe(false);
  });

  test("the card pays part of it: the total that was read stays", () => {
    expect(read("2 Caña 2,00 4,00\nTOTAL 16,00\nTARJETA 4,00\nEFECTIVO 12,00")).toMatchObject({ total: 1600, off: 1200 });
    expect(read("2 Caña 2,00 4,00\nTARJETA 4,00\nTARJETA 12,00")?.total).toBe(null);
    expect(read("2 Caña 2,00 4,00\nTARJETA 4,00\nEFECTIVO 12,00")?.total).toBe(null);
  });

  test("keeps the doubt of a line whose price does not go into an amount that adds up", () => {
    expect(brief("2 Caña 1,80 4,10\n1 Pan 1,00 1,00\nTOTAL 5,10")?.[0]).toEqual([2, "Caña", 410, "sum"]);
  });
});

describe("what is misread and still adds up", () => {
  const doubts = (text: string) => read(text)?.items.map(({ doubt }) => doubt);

  test("the VAT line with its letters spoiled is not something sold", () => {
    for (const line of ["0VA 10% 1,00", "IV0A 10 % 1,00", "9V4 10,00% 1,00", "x 10% 1,00"]) expect(read(`2 Caña 2,00 4,00\n1 Tortilla 6,00 6,00\n${line}\nTOTAL 11,00`), line).toMatchObject({ off: 100, tax: true, items: [{}, { name: "Tortilla" }] });
    expect(read("1 Tortilla 6,00 6,00\n1 Vino 5,00 5,00\nVA 10% 1,00\nTOTAL 11,00")).toMatchObject({ off: 0, tax: false, items: [{}, { name: "Vino" }] });
    // The rate spoiled too: under a subtotal, nothing sold is a tenth of the rest.
    for (const line of ["IVA910% 1,00", "I1A 0% 1,00", "IVA10 1,00"]) expect(read(`2 Caña 2,00 4,00\n1 Tortilla 6,00 6,00\nSUBTOTAL 10,00\n${line}\nTOTAL 11,00`), line).toMatchObject({ off: 100, tax: true, items: [{}, {}] });
    expect(read("2 Caña 2,00 4,00\n1 Tortilla 6,00 6,00\n1 Pan 1,00 1,00\nTOTAL 11,00")?.items).toHaveLength(3);
    // The rate has to be the one of what is sold, and a beer without alcohol has none.
    expect(brief("Caña 2,00\nTostada 10% 3,00\nTOTAL 5,00")).toHaveLength(2);
    expect(brief("1 Mahou 0,0% 3,00\nTOTAL 3,00")).toHaveLength(1);
  });

  test("how many is in doubt when the amount does not part into so many", () => {
    expect(brief("4 Tinto 21,20\n9 Doble 49,80\nTOTAL 71,00")).toEqual([[4, "Tinto", 2120], [9, "Doble", 4980, "count"]]);
    // The bar's other prices end in 0 or 5.
    expect(doubts("4 Tinto 21,20\n2 Agua 3,00\n6 Doble 9,96\nTOTAL 34,16")).toEqual([null, null, "count"]);
    expect(doubts("4 Tinto 7,96\n2 Agua 2,98\n6 Doble 9,96\nTOTAL 20,90")).toEqual([null, null, null]);
  });

  test("how many is in doubt when each would be nearly free", () => {
    expect(doubts("2 Caña 4,00\n78 Gin Tonic 23,40\nTOTAL 27,40")).toEqual([null, "count"]);
    expect(doubts("2 Caña 4,00\n10 Pan 5,00\nTOTAL 9,00")).toEqual([null, null]);
  });

  test("how many is in doubt when its figure is stuck to the name", () => {
    expect(doubts("Radler 7,60\n4ortilla 4,00\nTOTAL 11,60")).toEqual([null, "count"]);
    expect(brief("2 Caña 4,00\n4.Fanta 8,00\nTOTAL 12,00")).toEqual([[2, "Caña", 400], [4, "Fanta", 800, "count"]]);
    expect(doubts("2 Caña 4,00\n363oca Cola 7,80\nTOTAL 11,80")).toEqual([null, "count"]);
    // The price of one says it, or every line is printed so.
    expect(doubts("Radler 7,60\n4Tortilla 1,00 4,00\nTOTAL 11,60")).toEqual([null, null]);
    expect(doubts("2Caña 4,00\n4Tortilla 4,00\nTOTAL 8,00")).toEqual([null, null]);
    expect(doubts("Radler 7,60\n7up 2,30\nTOTAL 9,90")).toEqual([null, null]);
  });

  test("how many is in doubt when the ticket says it of all the others, ones too", () => {
    expect(doubts("1 Caña 2,00\n2 Agua 3,00\nDoble 9,00\nTOTAL 14,00")).toEqual([null, null, "count"]);
    expect(doubts("Caña 2,00\n2 Agua 3,00\nDoble 3,00\nTOTAL 8,00")).toEqual([null, null, null]);
  });

  test("how many is put right when the total says the amount and the price of one goes into it", () => {
    expect(brief("35Cafe 5,30 1590\n1 Pan 1,00 1,00\nTOTAL 16,90")?.[0]).toEqual([3, "Cafe", 1590, "count"]);
  });

  test("the price of one with figures before it is the one that makes the amount", () => {
    expect(read("RIOJA 1 13,55 3,55\nCLARA 4 613,55 14,20\nPAN 2 71,20 2,40\nTOTAL 20,15")?.items).toEqual([
      { name: "RIOJA", n: 1, cents: 355, unit: 355, doubt: null },
      { name: "CLARA", n: 4, cents: 1420, unit: 355, doubt: null },
      { name: "PAN", n: 2, cents: 240, unit: 120, doubt: null },
    ]);
  });

  test("how many is read after the name when the ticket has it there", () => {
    const text = "TERCIO 1 5,70 5,70\nDOBLE 4 5,30 21,20\nAGUA MINERAL 6 4,58 2700\nTOTAL 53,90";
    expect(brief(text)).toEqual([[1, "TERCIO", 570], [4, "DOBLE", 2120], [6, "AGUA MINERAL", 2700, "sum"]]);
    // With no price of one, a number after the name is a part of it.
    expect(brief("TOSTADA 12 3,50\nMAHOU 5 3,00\nTOTAL 6,50")).toEqual([[1, "TOSTADA 12", 350], [1, "MAHOU 5", 300]]);
  });

  test("how many is in doubt when only this line has neither that nor the price of one", () => {
    expect(doubts("CLARA\n5220\n1 PAN 4,70 4,70\n2 AGUA 3,00 6,00\nCOLA 1,45\nTOTAL 12,15")).toEqual([null, null, "count"]);
    expect(doubts("PAN 1,00\nAGUA 3,00\n2 COLA 1,50 3,00\nTOTAL 7,00")).toEqual([null, null, null]);
  });

  test("the same when what most of the others have is lost here", () => {
    expect(doubts("ee PAN 52,20\nDNERA 4,70\n1 AGUA 3,00 3,00\n2 COLA 1,45 2,90\nTOTAL 62,80")).toEqual(["count", "count", null, null]);
  });

  test("reads how many by the price of one written together, or with a dash to the name", () => {
    expect(brief("2--TERCIO 10,70\n3 PAN 3,00\nTOTAL 13,70")).toEqual([[2, "TERCIO", 1070], [3, "PAN", 300]]);
    expect(brief("CLARA LIMON\n6x8,70 52,20\nPAN\n1x4,70 4,70\nTOTAL 56,90")).toEqual([[6, "CLARA LIMON", 5220], [1, "PAN", 470]]);
  });

  test("another reading that counts differently leaves it in doubt", () => {
    const [one, two] = ["4", "1"].map((n) => read(`6 DOBLE 29,10\n${n} TERCIO 4,80\nTOTAL 33,90`)!);
    expect(hasLooseCounts(one)).toBe(true);
    expect(agreed(one, two).items.map(({ n, doubt }) => [n, doubt])).toEqual([[6, null], [4, "count"]]);
    expect(agreed(one, one)).toEqual(one);
    // A reading that is not of the same amounts says nothing.
    expect(agreed(one, read("1 PAN 2,00\n1 AGUA 3,00\nTOTAL 5,00"))).toEqual(one);
    expect(agreed(one, null)).toEqual(one);
    expect(hasLooseCounts(read("2 PAN 2,00 4,00\n1 AGUA 3,00 3,00\nTOTAL 7,00")!)).toBe(false);
    expect(hasLooseCounts(read("PAN 2,00\nAGUA 3,00\nTOTAL 5,00")!)).toBe(false);
  });

  test("a total that neither the lines nor the VAT with its base say is not taken", () => {
    expect(read("PAN 4,25\nVINO 20,15\nTOTAL 74,40\nBASE 22,18 IVA 10% 2,22")).toMatchObject({ total: 2440, off: 0, other: 7440 });
    expect(read("PAN 4,25\nVINO 20,15\nTOTAL 74,40\nTARJETA 24,40")).toMatchObject({ total: 7440, off: 5000 });
  });

  test("a comma read as a bar is one, and half a portion is not", () => {
    expect(brief("MOSTO 6/30\nPAN 3,70\nTOTAL 10,00")).toEqual([[1, "MOSTO", 630], [1, "PAN", 370]]);
    expect(brief("1/2 BRAVAS 3,70\nPAN 2,00\nTOTAL 5,70")?.map((line) => line[2])).toEqual([370, 200]);
  });

  test("a price stuck to its name is read", () => {
    expect(brief("Ron Cola1,00\nRioja 7,10\nTOTAL 8,10")).toEqual([[1, "Ron Cola", 100], [1, "Rioja", 710]]);
    expect(brief("Mahou0,0 3,00\nRioja 7,10\nTOTAL 10,10")?.[0].slice(1)).toEqual(["Mahou0,0", 300]);
  });

  test("another total said twice elsewhere is told", () => {
    const lines = "1 Agua 1,00\n1 Pan 2,50\nTOTAL 3,50\n";
    expect(read(`${lines}BASE 12,27 IVA 10% 1,23\nTARJETA 13,50`)).toMatchObject({ total: 350, off: 0, other: 1350 });
    expect(read(`${lines}BASE 12,27 IVA 10% 1,23\nEFECTIVO 20,00\nCAMBIO 6,50`)).toMatchObject({ other: 1350 });
    // One alone may be the one misread, or what one of them paid.
    expect(read(`${lines}TARJETA 13,50`)?.other).toBe(null);
    expect(read(`${lines}BASE 3,18 IVA 10% 0,32\nTARJETA 13,50`)?.other).toBe(null);
    expect(read(`${lines}BASE 3,18 IVA 10% 0,32\nTARJETA 3,50`)?.other).toBe(null);
  });
});

test("the 0,0 of a beer is its name and not an amount", () => {
  expect(read("1 Cerveza 3,50 3,50\n1 Mahou 0.0 3,00 3,00\n2 Estrella 0,0 6,00\nTOTAL 12,50")?.items).toMatchObject([{}, { name: "Mahou 0.0", cents: 300, doubt: null }, { name: "Estrella 0,0", n: 2, cents: 600 }]);
  expect(read("1 Tostada 0,0 3,00 3,00\n2 0,0 3,50 7,00\n1 Cerveza 00 2,50\n1 Mahou 0,O 3,00 3,00\n1 Heineken 0,0% 3,00\n1 Coca Cola Zero Zero 2,50\nTOTAL 21,00")).toMatchObject({
    off: 0,
    items: [{ name: "Tostada 0,0", n: 1, cents: 300 }, { name: "0,0", n: 2, cents: 700 }, { name: "Cerveza 00", cents: 250 }, { name: "Mahou 0,O", cents: 300 }, { name: "Heineken 0,0%", cents: 300 }, { name: "Coca Cola Zero Zero", cents: 250 }],
  });
});

test("what was paid in cash is not something sold, and what was free has no doubt", () => {
  for (const paid of ["METALICO 5,00", "Metálico 5,00", "CONTADO 5,00", "AL CONTADO 5,00"]) expect(brief(`2 Caña 2,00 4,00\n1 Pan 1,00 1,00\n${paid}`), paid).toHaveLength(2);
  expect(read("2 Caña 2,00 4,00\n1 Pan 1,00 1,00\nCONTADO 5,00")?.total).toBe(null);
  expect(brief("2 Caña 2,00 4,00\n1 Tapa 0,00 0,00\n2 Pan 0,00 0,00")).toEqual([[2, "Caña", 400], [1, "Tapa", 0], [2, "Pan", 0]]);
  expect(brief("2 Caña 2,00 4,00\n1 Tapa 2,00 0,00")?.[1]).toEqual([1, "Tapa", 0, "sum"]);
});

describe("what was paid before, on account", () => {
  const lines = "4 Caña 2,00 8,00\n2 Menu 15,00 30,00\n";

  test("is neither a discount nor something sold, and the bill stays whole", () => {
    for (const words of ["ENTREGA A CUENTA", "ENTREGADO A CUENTA", "A CUENTA", "ANTICIPO", "SEÑAL", "Señal reserva", "PAGO A CUENTA", "ENTREGA"]) {
      for (const amount of ["20,00", "-20,00"]) expect(read(`${lines}${words} ${amount}\nTOTAL 38,00`), `${words} ${amount}`).toMatchObject({ total: 3800, off: 0, discount: 0, advance: 2000, items: [{}, {}] });
    }
    expect(read(`${lines}TOTAL 38,00\nENTREGA A CUENTA -20,00\nPENDIENTE 18,00`)).toMatchObject({ total: 3800, off: 0, advance: 2000 });
  });

  test("goes back into a total printed without it", () => {
    expect(read(`${lines}ENTREGA A CUENTA -20,00\nTOTAL 18,00`)).toMatchObject({ total: 3800, off: 0, advance: 2000 });
    expect(read(`${lines}ANTICIPO 20,00\nTOTAL A PAGAR 18,00\nTARJETA 18,00`)).toMatchObject({ total: 3800, off: 0, advance: 2000 });
    // With a line lost it is not known which of the two it is.
    expect(read(`2 Menu 15,00 30,00\nENTREGA A CUENTA -20,00\nTOTAL 18,00`)).toMatchObject({ total: 1800, advance: 2000, off: -1200 });
  });

  test("is not the cash handed over, nor something with those words", () => {
    expect(read(`${lines}TOTAL 38,00\nENTREGADO 50,00\nCAMBIO 12,00`)?.advance).toBe(0);
    expect(read(`${lines}TOTAL 38,00\nENTREGA 50,00\nCAMBIO 12,00`)?.advance).toBe(0);
    // Nor when nothing says what was given back, or it says so with another word.
    const cash = "1 Pan 4,50 4,50\n2 Caña 3,00 6,00\nTOTAL 10,50\n";
    for (const end of ["ENTREGA 10,50", "ENTREGA 20,00", "ENTREGA 20,00\nVUELTA 9,50", "ENTREGA 20,00\nSU VUELTA 9,50", "ENTREGA 20,00\nA DEVOLVER 9,50", "ENTREGA 20,00\nCAMB1O 9,50", "ENTREGA 5,00\nTARJETA 5,50\nCAMBIO 0,00"]) {
      expect(read(cash + end), end).toMatchObject({ total: 1050, off: 0, discount: 0, advance: 0 });
    }
    expect(read("1 Pan 4,50 4,50\n2 Caña 3,00 6,00\nENTREGA 20,00\nTOTAL 10,50")).toMatchObject({ total: 1050, off: 0, advance: 0 });
    expect(read(`${cash}ENTREGA 5,00`)).toMatchObject({ total: 1050, off: 0, advance: 500 });
    expect(brief("1 Atún vuelta y vuelta 12,00 12,00\n1 Pan 1,00 1,00\nTOTAL 13,00")).toEqual([[1, "Atún vuelta y vuelta", 1200], [1, "Pan", 100]]);
    expect(read(`${lines}1 Tarta Señal 4,00 4,00\nTOTAL 42,00`)).toMatchObject({ off: 0, advance: 0, items: [{}, {}, { cents: 400 }] });
    expect(read(`${lines}TOTAL 38,00`)?.advance).toBe(0);
  });
});

describe("the total by its other names", () => {
  test("with the VAT in it", () => {
    expect(read("2 Caña 2,00 4,00\nTOTAL (IVA INCLUIDO) 13,00")).toMatchObject({ total: 1300, off: 900 });
    expect(read("2 Caña 2,00 4,00\nTotal IVA incl.: 4,00")?.total).toBe(400);
    for (const line of ["TOTAL 13,00 (IVA INCLUIDO)", "TOTAL 13,00 € IVA INCL.", "Total: 13,00 € I.V.A. incluido", "TOTAL 13,00 IVA 10% INCLUIDO", "TOTAL 13,00 € (Impuestos incluidos)"]) expect(read(`2 Caña 2,00 4,00\n${line}`)?.total, line).toBe(1300);
    expect(read("2 Caña 2,00 4,00\nTOTAL IVA 0,36\nTOTAL 4,00")?.total).toBe(400);
  });

  test("as an amount alone, when nothing else is the total", () => {
    expect(read("1 Caña 2,00 2,00\n1 Pan 1,00 1,00\nIMPORTE 3,00")).toMatchObject({ total: 300, off: 0, items: [{}, {}] });
    expect(read("1 Caña 2,00 2,00\nIMPORTE 2,00\nTOTAL 9,00")).toMatchObject({ total: 900, off: 700 });
    expect(read("1 Caña 2,00 2,00\nTOTAL 2,00\nTOTAL PUNTOS 150,00")?.total).toBe(200);
  });
});

describe("what is not a ticket", () => {
  test("is said to be nothing", () => {
    expect(read("Queridos amigos\nhoy he pensado en el mar\ny en 1998 cosas")).toBe(null);
    expect(read("")).toBe(null);
    expect(read("xx 5,56\nd8 595,30 óe 21")).toBe(null);
  });
});

test("something on the house is one, not none", () => {
  const ticket = readTicket(["2 CAÑA 2,00 4,00", "PAN 1,00 0,00", "TOTAL 4,00"]);
  expect(ticket).toMatchObject({ off: 0, items: [{ n: 2, cents: 400 }, { name: "PAN", n: 1, cents: 0 }] });
});
