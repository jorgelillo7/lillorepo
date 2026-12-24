import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";
import { chooseLoose, exploreCovered } from "../src/engine/cover.ts";
import { explore, exploreWithCodes, shipProblems, type ExploreReport, type ExploreStore } from "../src/engine/explore.ts";
import { parseTwee } from "../src/engine/source.ts";
import { SEP } from "../src/engine/track.ts";

const text = readFileSync(new URL("./fixtures/lamps.twee", import.meta.url), "utf8");
const lamps = parseTwee(text);
/** A page with nothing to click that needs two lamps in two states at once, and the reader in a third room. */
const pit = parseTwee(text.replace(":: Room\n", ':: Room\n(if:($lamps\'s north is "out") and ($lamps\'s cellar is "trimmed") and ($at is "south"))[(goto:"Pit")]') + "\n\n:: Pit\nNothing here.\n");
/** An error page that needs a fourth visit and one lamp lit. */
const unset = parseTwee(text.replace("You are in the hall.", 'You are in the hall. (if:(visits is 4) and ($lamps\'s attic is "on"))[(print:$nothing)]'));
const options = { endVar: "code" };
const every = ["north", "south", "attic", "cellar"].map((k) => "lamps" + SEP + k).concat(["oil", "at", "#visits" + SEP + "Hall"]);
/** Enough left out to make the chapter small, and enough kept for real paths to be found. */
const leaves = ["lamps" + SEP + "north", "lamps" + SEP + "south", "lamps" + SEP + "attic", "#visits" + SEP + "Hall"];

/** What a covered report says there may be, real or not. */
function mayBe(report: ExploreReport) {
  const alarms = report.proof?.alarms ?? [];
  return {
    codes: [...Object.keys(report.endCodes), ...(report.proof?.possibleCodes ?? [])],
    reached: [...report.reached, ...(report.proof?.coveredOnly ?? [])],
    errors: [...Object.keys(report.errors), ...alarms.filter((a) => a.kind === "error").map((a) => a.passage)],
    stops: [...Object.keys(report.deadEnds), ...alarms.filter((a) => a.kind !== "error").map((a) => a.passage)],
  };
}

function expectCovers(covered: ExploreReport, exact: ExploreReport): void {
  const all = mayBe(covered);
  expect(covered.truncated).toBe(false);
  expect(all.codes).toEqual(expect.arrayContaining(Object.keys(exact.endCodes)));
  expect(all.reached).toEqual(expect.arrayContaining(exact.reached));
  expect(all.errors).toEqual(expect.arrayContaining(Object.keys(exact.errors)));
  // An ending with its code may be only possible; a page that stops the reader without one is told.
  expect([...all.stops, ...all.reached]).toEqual(expect.arrayContaining(Object.keys(exact.deadEnds)));
  if (exact.deadEnds.Pit) expect(all.stops).toContain("Pit");
}

test("with no leaf left out, the two runs give the exact exploration and nothing more", () => {
  const exact = explore(lamps, options);
  const covered = exploreCovered(lamps, options, { fixed: [] });
  expect(covered.proof).toEqual({ loose: [], covered: exact.states, alarms: [], possibleCodes: [], coveredOnly: [] });
  expect({ ...covered, proof: undefined }).toEqual({ ...exact, proof: undefined });
});

describe("a chapter explored with leaves left out", () => {
  const exact = explore(lamps, options);
  const covered = exploreCovered(lamps, options, { fixed: leaves });

  test("is covered in far fewer states, and nothing it should not have is found", () => {
    expect(covered.proof!.covered).toBeLessThan(exact.states / 10);
    expect(covered.proof!.alarms).toEqual([]);
    expect(covered.proof!.loose).toContain("$lamps's north");
    expect(covered.proof!.loose).toContain("visits of Hall");
    expect(shipProblems(covered)).toEqual([]);
  });

  test("every real code and passage is among the ones the covering run gives", () => {
    expectCovers(covered, exact);
  });

  test("what it reports as real is real, with clicks that lead there", () => {
    for (const code of Object.keys(covered.endCodes)) expect(exact.endCodes[code]).toBeGreaterThan(0);
    expect(exact.reached).toEqual(expect.arrayContaining(covered.reached));
    expect(covered.endPaths.DARK_0.at(-1)).toBe("Leave");
  });

  test("the leaves are chosen by measuring when the chapter does not fit", () => {
    // The fixture fits, so nothing is chosen; from a set given, the set stays.
    expect(chooseLoose(lamps, options)).toEqual([]);
    expect(chooseLoose(lamps, options, ["oil"])).toEqual(["oil"]);
  });
});

describe("what must stop a chapter is found with leaves left out", () => {
  test("a page with nothing to click behind two values at once: found, and confirmed by a real path", () => {
    const report = exploreCovered(pit, options, { fixed: leaves });
    expect(report.deadEndPaths.Pit.length).toBeGreaterThan(5);
    expect(report.proof!.alarms).toEqual([]);
    expect(shipProblems(report).join()).toMatch(/end without a code/);
  });

  test("an error page behind a visit count and a value: found, and confirmed", () => {
    const report = exploreCovered(unset, options, { fixed: leaves });
    expect(report.errors.Hall).toMatch(/nothing/);
    expect(shipProblems(report).join()).toMatch(/runtime error in \[Hall\]/);
  });

  test("what only the covering run finds stops the chapter too, and is said to be perhaps unreal", () => {
    // Two switches always thrown together: no reader sees them differ, the covering run does.
    const twins = parseTwee(
      `:: Start\n(if:$a is not $b)[(goto:"Pit")](link:"Throw both")[(set:$a to not $a)(set:$b to not $b)(goto:"Start")][[Out]]\n\n` +
        `:: Out\n(set:$code to "OUT")\n\n:: Pit\nNothing here.\n\n:: Setup [startup]\n(set:$a to false)(set:$b to false)(set:$code to "")`,
    );
    expect(shipProblems(explore(twins, options))).toEqual(["[Pit] is unreachable"]);
    const report = exploreCovered(twins, options, { fixed: ["a", "b"] });
    expect(report.proof!.alarms.map((a) => [a.kind, a.passage])).toEqual([["end without a code", "Pit"]]);
    expect(report.proof!.coveredOnly).toEqual(["Pit"]);
    expect(shipProblems(report).join("\n")).toMatch(/covering run ends in \[Pit\] without a code.*may be one no reader reaches/);
  });
});

describe("a covered chapter is never passed when the exact exploration would stop it", () => {
  const setup = (sets: string) => `\n\n:: Setup [startup]\n${sets}(set:$code to "")\n\n:: Out\n(set:$code to "OUT")\n`;
  /** The problems of both explorations: the covered one must have some whenever the exact one has. */
  const both = (twee: string, fixed: string[]) => {
    const story = parseTwee(twee);
    return { exact: shipProblems(explore(story, options)), covered: shipProblems(exploreCovered(story, options, { fixed })) };
  };

  test("a click one way of showing the page plays with a value it set is played again where that value is loose", () => {
    const { exact, covered } = both(
      `:: Start\n(if:$l)[(set:$x to 1)](link:"press")[(if:$x is 2)[(print:$nothing)]]\n(link:"two")[(set:$x to 2)(goto:"Start")]\n` +
        `(link:"flip")[(set:$l to not $l)(goto:"Start")]\n[[Out]]` +
        setup("(set:$x to 1)(set:$l to true)"),
      ["x", "l"],
    );
    expect(exact.join()).toMatch(/runtime error in \[Start\]/);
    expect(covered.join()).toMatch(/error in \[Start\]/);
  });

  test("a shown passage is tried again for each count a map with loose keys can give", () => {
    const { exact, covered } = both(
      `:: Start\n(set:$n to (count:(dm-values:$m),"on"))(display:"P")\n(link:"a")[(set:$m's a to "on")(goto:"Start")]\n(link:"f")[(set:$f to true)(goto:"Start")]\n[[Out]]\n\n` +
        `:: P\n(if:$n > 0)[(if:$f)[(print:$nothing)]]` +
        setup('(set:$m to (dm:"a","off","b","off"))(set:$f to false)(set:$n to 0)'),
      ["m" + SEP + "a", "f"],
    );
    expect(exact.join()).toMatch(/runtime error in \[Start\]/);
    expect(covered.join()).toMatch(/error in \[Start\]/);
  });

  test("an ending without a code stops the chapter when a code is only possible", () => {
    const { exact, covered } = both(
      `:: Start\n(if:$a < 3)[(link:"inc")[(set:$a to $a + 1)(goto:"Start")]]\n[[End]]\n\n:: End\n(if:$a is 3)[(set:$code to "WIN")]The end.` +
        `\n\n:: Setup [startup]\n(set:$a to 0)(set:$code to "")\n`,
      ["a"],
    );
    expect(exact).toEqual(["3 of 4 ways to a page with nothing to click end without a code"]);
    expect(covered.join()).toMatch(/without a code/);
  });

  test("the variable the end code is read from is never left out", () => {
    const twee = `:: Start\n(link:"good")[(set:$code to "OK")(goto:"End")]\n(link:"bad")[(goto:"End")]\n\n:: End\nThe end.\n\n:: Setup [startup]\n(set:$code to "")\n`;
    const { exact, covered } = both(twee, ["code"]);
    expect(exact).toEqual(["1 of 2 ways to a page with nothing to click end without a code"]);
    expect(covered).toEqual(exact);
    expect(exploreCovered(parseTwee(twee), options, { fixed: ["code"] }).proof!.loose).toEqual([]);
  });

  test("a counter with no end left out is cut off and reported so, not passed", () => {
    const counting = parseTwee(`:: Start\nTurn (print:$n).\n(link:"again")[(set:$n to it + 1)(goto:"Start")]\n[[Out]]` + setup("(set:$n to 0)"));
    expect(explore(counting, { ...options, maxStates: 500 }).truncated).toBe(true);
    const report = exploreCovered(counting, options, { fixed: ["n"] });
    expect(report.truncated).toBe(true);
    expect(shipProblems(report).join()).toMatch(/the results are incomplete/);
  });
});

test("whatever leaves are left out, the covering run covers the exact exploration", () => {
  let seed = 7;
  const random = () => (seed = (seed * 1103515245 + 12345) & 0x7fffffff) / 0x7fffffff;
  for (const story of [lamps, pit, unset]) {
    const exact = explore(story, options);
    for (let i = 0; i < 6; i++) {
      const fixed = every.filter(() => random() < (i % 2 ? 0.4 : 0.8));
      expectCovers(exploreCovered(story, options, { fixed }), exact);
    }
  }
});

describe("an exploration cut off goes on covered, by itself", () => {
  // Eight lamps: more states than are measured before leaves are chosen.
  const rooms = ["north", "south", "attic", "cellar", "east", "west", "loft", "yard"];
  const gated = parseTwee(
    text
      .replace('"start": "Hall"', '"start": "Door"')
      .replace('(dm:"north","off","south","off","attic","off","cellar","off")', `(dm:${rooms.map((r) => `"${r}","off"`).join(",")})`)
      .replace('"north","south","attic","cellar")', `${rooms.map((r) => `"${r}"`).join(",")})`) +
      `\n\n:: Door\n(input: bind $previous)\n[[Go on|Check]]\n\n:: Check\n(if:$previous is "KEY")[ [[In|Hall]] ](else:)[Not a code. [[Again|Door]] ]\n`,
  );
  const carry = { from: "code", to: "previous" };
  const kept = new Map<string, unknown>();
  const store: ExploreStore = { read: (key) => kept.get(key), write: (key, value) => kept.set(key, value) };

  test("exactly while it fits; then covered, with the loose leaves kept for the next code", () => {
    const lines: string[] = [];
    const report = exploreWithCodes(gated, carry, ["KEY"], { maxStates: 300, store, progress: (line) => lines.push(line) });
    expect(report.proof!.loose.length).toBeGreaterThan(0);
    expect(report.truncated).toBe(false);
    expect(shipProblems(report)).toEqual([]);
    expect(Object.keys(report.ownEndings!)).toEqual(["DARK"]);
    expect(kept.get("covering")).toBe(true);
    expect([...kept.keys()].sort()).toEqual(["code KEY", "code NO-ES-UN-CODIGO", "covering", "loose"]);
    // The wrong code is turned away at the door: that exploration fits, and stays exact.
    expect((kept.get("code NO-ES-UN-CODIGO") as ExploreReport).proof).toBeUndefined();
    expect((kept.get("code KEY") as ExploreReport).proof!.covered).toBeGreaterThan(0);
    expect(lines.join("\n")).toMatch(/too large to explore exactly/);
  }, 30_000);

  test("an exploration with too many states waiting to be played is cut off as one with too many states is", () => {
    expect(explore(lamps, options).truncated).toBe(false);
    const cut = explore(lamps, { ...options, maxWaiting: 20 });
    expect(cut.truncated).toBe(true);
    expect(cut.states).toBeLessThan(explore(lamps, options).states);
    const report = exploreWithCodes(gated, carry, ["KEY"], { maxWaiting: 20 });
    expect(report.proof!.alarms).toEqual([]);
    expect(Object.keys(report.ownEndings!)).toEqual(["DARK"]);
  }, 30_000);

  test("a second run reads what the first one kept and plays nothing", () => {
    const writes: string[] = [];
    const reading: ExploreStore = { read: store.read, write: (key) => writes.push(key) };
    const again = exploreWithCodes(gated, carry, ["KEY"], { maxStates: 300, store: reading });
    expect(again.proof!.covered).toBeGreaterThan(0);
    expect(writes).toEqual([]);
  });

  test("a code the previous chapter may only give is tried for its way in, and listed when refused", () => {
    const report = exploreWithCodes(gated, carry, ["KEY"], { maxStates: 300, store, possible: ["KEY", "GHOST"] });
    expect(report.refusedPossible).toEqual(["GHOST"]);
    expect(report.rejected).toEqual([]);
  });
});
