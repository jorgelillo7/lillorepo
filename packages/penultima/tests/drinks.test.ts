import { expect, test } from "vitest";
import { DRINKS, isOddPrice } from "../web/drinks.js";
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

test("each cola has a can of its own, and every other drink the one of its card", () => {
  expect(["coca-cola", "coca-cola zero", "coca-cola zero zero"].map((name) => looksOf(`refresco:${name}`))).toEqual(["refresco", "zero", "zerozero"]);
  expect(["refresco", "refresco:fanta naranja", "cubata:ron con coca-cola zero", "otra:coca-cola zero", "sin:cerveza 0,0"].map(looksOf)).toEqual(["refresco", "refresco", "cubata", "otra", "sin"]);
});
