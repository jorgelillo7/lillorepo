import { expect, test } from "vitest";
import { achievements, discoveriesOf, ownEnding, summarize } from "../src/engine/discoveries.ts";
import type { ExploreReport } from "../src/engine/explore.ts";

const report = (endCodes: Record<string, number>, deadEnds: Record<string, number>): ExploreReport => ({
  states: 1,
  truncated: false,
  reached: ["A", "B", "C"],
  visited: ["A", "B"],
  unreached: [],
  deadEnds,
  endCodes,
  endPaths: {},
  deadEndPaths: {},
  errors: {},
});

test("a chapter's endings are its end codes, or its ending passages when it has none", () => {
  expect(discoveriesOf(report({ ZED: 1, ALPHA: 2 }, { End: 3 }))).toEqual({ kind: "codes", endings: ["ALPHA", "ZED"], passages: 2 });
  expect(discoveriesOf(report({}, { Fin: 2 }))).toEqual({ kind: "passages", endings: ["Fin"], passages: 2 });
});

test("the summary hides the endings not found yet and counts what was seen", () => {
  const s = summarize({ kind: "codes", endings: ["A", "B", "C"], passages: 10 }, { endings: ["B"], passages: ["x", "y", "y"] });
  expect(s).toEqual({ endings: [null, "B", null], endingsFound: 1, passagesSeen: 2, passagesTotal: 10 });
});

test("achievements come from finishing, finding every ending and seeing every passage", () => {
  const list = achievements(
    [
      { id: "01", title: "Uno", discoveries: { kind: "passages", endings: ["Fin"], passages: 2 } },
      { id: "02", title: "Dos", discoveries: { kind: "codes", endings: ["A", "B"], passages: 3 } },
    ],
    { "01": { endings: ["Fin"], passages: ["p", "q"] }, "02": { endings: ["A"], passages: ["p"] } },
    new Set(["01"]),
  );
  expect(list.map((a) => [a.id, a.done])).toEqual([
    ["01:done", true],
    ["01:explored", true],
    ["02:done", false],
    ["02:endings", false],
    ["02:explored", false],
    ["series:done", false],
  ]);
});

test("a code that extends the one it was entered with stands for the chapter's own first word", () => {
  expect(ownEnding("HELP_UNARMED_4_SNOW", "HELP")).toBe("UNARMED");
  expect(ownEnding("MY-WAY_PAST_2_FOG", "MY-WAY")).toBe("PAST");
  expect(ownEnding("HELP", undefined)).toBe("HELP");
  expect(ownEnding("HELPFUL", "HELP")).toBe("HELPFUL");
  expect(ownEnding("OTHER_X", "HELP")).toBe("OTHER_X");
});

test("a chapter entered with codes counts its own endings, not every code", () => {
  const r = { ...report({ HELP_UNARMED_4_SNOW: 1, SPEED_UNARMED_3_WIND: 1, HELP_PAST_2_FOG: 1 }, { End: 3 }), ownEndings: { UNARMED: 2, PAST: 1 } };
  expect(discoveriesOf(r).endings).toEqual(["PAST", "UNARMED"]);
});
