import { describe, expect, test } from "vitest";
// @ts-expect-error: a plain browser module without types
import { byPerson } from "../web/people.js";

const gifts = [
  { id: "a", title: "A" },
  { id: "b", title: "B" },
  { id: "c", title: "C" },
  { id: "d", title: "D" },
];
const claim = (id: string, name: string | null, reservedAt: string, boughtAt: string | null = null) => ({
  id,
  name,
  reservedAt,
  boughtAt,
});

describe("claims by person", () => {
  test("groups by name, ignoring case and spaces, and splits bought from reserved", () => {
    const groups = byPerson(gifts, [
      claim("a", "yo", "2026-12-01", "2026-12-02"),
      claim("b", " Yo ", "2026-12-03"),
      claim("c", "Tía Ana", "2026-12-01", "2026-12-04"),
    ]);
    expect(groups.map((g: { name: string }) => g.name)).toEqual(["Tía Ana", "yo"]);
    const yo = groups[1];
    expect(yo.bought.map((x: { gift: { id: string } }) => x.gift.id)).toEqual(["a"]);
    expect(yo.reserved.map((x: { gift: { id: string } }) => x.gift.id)).toEqual(["b"]);
  });

  test("puts claims with no name under «Sin nombre», newest first, and skips gifts that are gone", () => {
    const groups = byPerson(gifts, [
      claim("a", null, "2026-12-01", "2026-12-02"),
      claim("d", "", "2026-12-01", "2026-12-05"),
      claim("gone", null, "2026-12-01", "2026-12-06"),
    ]);
    expect(groups).toHaveLength(1);
    expect(groups[0].name).toBe("Sin nombre");
    expect(groups[0].bought.map((x: { gift: { id: string } }) => x.gift.id)).toEqual(["d", "a"]);
  });

  test("whoever bought more comes first", () => {
    const groups = byPerson(gifts, [
      claim("a", "Ana", "2026-12-01"),
      claim("b", "Luis", "2026-12-01", "2026-12-02"),
    ]);
    expect(groups.map((g: { name: string }) => g.name)).toEqual(["Luis", "Ana"]);
  });
});
