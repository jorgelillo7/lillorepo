import { expect, test } from "vitest";
import { DRINKS, OTHERS, isOddLine, isOddPrice } from "../web/drinks.js";
import { looksOf } from "../web/icons.js";

test("a price nobody charges for a drink is told, and no usual one is", () => {
  const odd: [string, number][] = [["refresco:coca-cola", 2800], ["refresco", 20], ["cubata:ron con coca-cola", 25], ["cubata", 150], ["cana", 1600], ["cafe", 1500], ["agua", 5], ["vino", 4500]];
  for (const [of, cents] of odd) expect(isOddPrice(of, cents), `${of} ${cents}`).toBe(true);
  // From a village bar to a club at New Year's Eve.
  const usual: Record<string, number[]> = { cana: [100, 150, 800], doble: [180, 1000], tercio: [150, 1200], sin: [150, 900], vermu: [150, 900], vino: [100, 2500], refresco: [100, 1000], mosto: [100, 600], cubata: [350, 800, 2500], agua: [50, 800], cafe: [80, 600] };
  expect(Object.keys(usual).sort()).toEqual(DRINKS.map(({ id }) => id).sort());
  for (const [id, prices] of Object.entries(usual)) for (const cents of prices) expect(isOddPrice(id, cents), `${id} ${cents}`).toBe(false);
});

test("what was free, has no price or is no drink of the menu is never odd", () => {
  expect(isOddPrice("cana", 0)).toBe(false);
  expect(isOddPrice("cana", null)).toBe(false);
  expect(isOddPrice(undefined, 9000)).toBe(false);
  expect(isOddPrice("otra:mariscada", 9000)).toBe(false);
});

test("whatever is offered by name has a drawing of its own, and what is written takes the one of its card", () => {
  const offered = [...DRINKS.filter(({ mixers }) => !mixers).flatMap(({ id, kinds = [] }) => kinds.map((t) => `${id}:${t.toLocaleLowerCase("es")}`)), ...OTHERS.map(({ t }) => `otra:${t.toLocaleLowerCase("es")}`)];
  const same = (of: string) => offered.filter((other) => looksOf(other) === looksOf(of));
  expect(offered.filter((of) => same(of).length > 1)).toEqual(["vino:vino tinto", "vino:crianza"]);
  expect(offered.filter((of) => looksOf(of) === looksOf("otra"))).toEqual([]);
  for (const [of, card] of [["refresco:coca-cola", "refresco"], ["vino:crianza", "vino"], ["cubata:ron con coca-cola zero", "cubata"], ["otra:coca-cola zero", "otra"], ["sin:cerveza 0,0", "sin"], ["gone:x", "otra"]]) expect(looksOf(of)).toBe(looksOf(card));
});

test("a bucket or a bottle between several is not judged as one drink, and one for each is", () => {
  expect(isOddLine({ of: "tercio", n: 1, cents: 1800, who: { 1: 1, 2: 2, 3: 2 } })).toBe(false);
  expect(isOddLine({ of: "vino", n: 1, cents: 4500, who: { 1: 1, 2: 1 } })).toBe(false);
  expect(isOddLine({ of: "refresco", n: 2, cents: 5600, who: { 1: 1, 2: 1 } })).toBe(true);
  expect(isOddLine({ of: "refresco", n: 2, cents: null, who: { 1: 1, 2: 1 } })).toBe(false);
});
