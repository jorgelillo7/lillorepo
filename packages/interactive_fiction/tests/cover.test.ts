import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";
import { chooseLoose, coverAlone, exploreCovered } from "../src/engine/cover.ts";
import { EXACT, explore, exploreWithCodes, reachOf, shipProblems, type ExploreReport, type ExploreStore } from "../src/engine/explore.ts";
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
    ends: [...Object.keys(report.deadEnds), ...(report.proof?.endsOnly ?? [])],
  };
}

/** The covering run holds all of the exact exploration by itself, whatever a real path finds beside it. */
function expectCoversAlone(alone: ReturnType<typeof coverAlone>, exact: ExploreReport): void {
  const raised = (kind: string) => alone.alarms.filter((a) => a.kind === kind).map((a) => a.passage);
  expect(alone.truncated).toBe(false);
  expect(alone.reached).toEqual(expect.arrayContaining(exact.reached));
  expect(alone.codes).toEqual(expect.arrayContaining(Object.keys(exact.endCodes)));
  expect(alone.ends).toEqual(expect.arrayContaining(Object.keys(exact.deadEnds)));
  expect(raised("error")).toEqual(expect.arrayContaining(Object.keys(exact.errors)));
  if (shipProblems(exact).some((p) => /without a code/.test(p))) expect(raised("end without a code")).not.toEqual([]);
}

function expectCovers(covered: ExploreReport, exact: ExploreReport, alone?: ReturnType<typeof coverAlone>): void {
  const all = mayBe(covered);
  expect(covered.truncated).toBe(false);
  if (alone) expectCoversAlone(alone, exact);
  expect(all.codes).toEqual(expect.arrayContaining(Object.keys(exact.endCodes)));
  expect(all.reached).toEqual(expect.arrayContaining(exact.reached));
  expect(all.errors).toEqual(expect.arrayContaining(Object.keys(exact.errors)));
  expect(all.ends).toEqual(expect.arrayContaining(Object.keys(exact.deadEnds)));
  // Whatever stops the exact chapter stops the covered one, and for the same kind of reason.
  const stops = shipProblems(exact).filter((p) => !/is unreachable/.test(p));
  const told = shipProblems(covered).join("\n");
  if (stops.some((p) => /runtime error/.test(p))) expect(told).toMatch(/error in \[/);
  if (stops.some((p) => /without a code/.test(p))) expect(told).toMatch(/without a code/);
  if (stops.some((p) => /no path reaches an ending/.test(p))) expect(told).not.toBe("");
  // And what it reports as found by a real path is there.
  expect(Object.keys(exact.endCodes)).toEqual(expect.arrayContaining(Object.keys(covered.endCodes)));
  expect(exact.reached).toEqual(expect.arrayContaining(covered.reached));
  expect(Object.keys(exact.errors)).toEqual(expect.arrayContaining(Object.keys(covered.errors)));
}

test("with no leaf left out, the two runs give the exact exploration and nothing more", () => {
  const exact = explore(lamps, options);
  const covered = exploreCovered(lamps, options, { fixed: [] });
  expect(covered.proof).toEqual({ loose: [], covered: exact.states, alarms: [], possibleCodes: [], coveredOnly: [], endsOnly: [] });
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
    const exact = explore(story, options);
    expectCoversAlone(coverAlone(story, options, fixed), exact);
    return { exact: shipProblems(exact), covered: shipProblems(exploreCovered(story, options, { fixed })) };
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

  test("a passage shown twice is tried each time, from the page as the time before left it", () => {
    const { exact, covered } = both(
      `:: Start\n(set:$n to 0)(display:"P")(display:"P")\n(link:"f")[(set:$f to true)(goto:"Start")]\n[[Out]]\n\n:: P\n(set:$n to it + 1)(if:$n is 2)[(if:$f)[(print:$nothing)]]` +
        setup("(set:$f to false)(set:$n to 0)"),
      ["f"],
    );
    expect(exact.join()).toMatch(/runtime error in \[Start\]/);
    expect(covered.join()).toMatch(/error in \[Start\]/);
  });

  test("a page that counted over a map before all its values were known is played again once they are", () => {
    const { exact, covered } = both(
      `:: Start\n(if:(count:(dm-values:$m),"on") is 2)[(print:$nothing)]\n(link:"a")[(set:$m's a to "on")(goto:"Start")]\n(link:"b")[(set:$m's b to "on")(goto:"Start")]\n[[Out]]` +
        setup('(set:$m to (dm:"a","off","b","off"))'),
      ["m" + SEP + "a", "m" + SEP + "b"],
    );
    expect(exact.join()).toMatch(/runtime error in \[Start\]/);
    expect(covered.join()).toMatch(/error in \[Start\]/);
  });

  test("a shown passage that sets something by a loose value is not taken to do the same for all of them", () => {
    const { exact, covered } = both(
      `:: Start\n(display:"G")(if:$z is 1)[(print:$nothing)]\n(if:$a < 2)[(link:"more")[(set:$a to it + 1)(goto:"Start")]]\n[[Out]]\n\n:: G\n(if:$a is 2)[(set:$z to 1)]` +
        setup("(set:$a to 0)(set:$z to 0)"),
      ["a"],
    );
    expect(exact.join()).toMatch(/runtime error in \[Start\]/);
    expect(covered.join()).toMatch(/error in \[Start\]/);
  });

  test("a map copied to another variable takes every value its loose keys can hold with it", () => {
    const { exact, covered } = both(
      `:: Start\n(if:$m's a < 2)[(link:"more")[(set:$m's a to it + 1)(goto:"Start")]]\n(link:"copy")[(set:$c to $m)(goto:"Start")]\n[[Check]]\n[[Out]]\n\n` +
        `:: Check\n(if:$c's a is 2)[(print:$nothing)]\n[[Back->Start]]` +
        setup('(set:$m to (dm:"a",0))(set:$c to (dm:"a",9))'),
      ["m" + SEP + "a"],
    );
    expect(exact.join()).toMatch(/runtime error in \[Check\]/);
    expect(covered.join()).toMatch(/error in \[Check\]/);
  });

  test("a key written on the page is read back as written, not as every value it could hold", () => {
    const story = parseTwee(
      `:: Start\n(link:"on")[(set:$m's a to "on")(if:$m's a is "off")[(print:$nothing)](goto:"Start")]\n(link:"off")[(set:$m's a to "off")(goto:"Start")]\n[[Out]]` +
        setup('(set:$m to (dm:"a","off"))'),
    );
    const report = exploreCovered(story, options, { fixed: ["m" + SEP + "a"] });
    expect(report.proof!.alarms).toEqual([]);
    expect(shipProblems(report)).toEqual(shipProblems(explore(story, options)));
  });

  const maps = '(set:$m to (dm:"p","off"))(set:$j to (dm:"p","off"))(set:$k to (dm:"p","off"))';
  const moves = `(link:"p")[(set:$m's p to "on")(goto:"Start")]\n[[Out]]`;
  /** The same, with the page's own switch off again: what it does is seen on the page or not at all. */
  const movesOff = `(link:"p")[(set:$m's p to "on")(set:$g to false)(goto:"Start")]\n[[Out]]`;

  test("two states of a page that hold the same and read it from different places are both played", () => {
    const { exact, covered } = both(
      `:: Start\n(link:"copy")[(if:$g)[(set:$k to $m)](else:)[(set:$k to $j)]]\n(link:"other")[(set:$g to true)]\n(link:"read")[(if:$k's p is "on")[(print:$nothing)]]\n${movesOff}` +
        setup(maps + "(set:$g to false)"),
      ["m" + SEP + "p", "j" + SEP + "p"],
    );
    expect(exact.join()).toMatch(/runtime error in \[Start\]/);
    expect(covered.join()).toMatch(/error in \[Start\]/);
  });

  test("a shown passage that copies one map or another by a loose value is played for both", () => {
    const { exact, covered } = both(
      `:: Start\n(display:"D")(if:$k's p is "on")[(print:$nothing)]\n(link:"f")[(set:$f to true)(goto:"Start")]\n${moves}\n\n:: D\n(if:$f)[(set:$k to $m)](else:)[(set:$k to $j)]` +
        setup(maps + "(set:$f to false)"),
      ["m" + SEP + "p", "j" + SEP + "p", "k" + SEP + "p", "f"],
    );
    expect(exact.join()).toMatch(/runtime error in \[Start\]/);
    expect(covered.join()).toMatch(/error in \[Start\]/);
  });

  test("two clicks alike but for where a temp variable of theirs is read from are both played", () => {
    const { exact, covered } = both(
      `:: Start\n(link:"copy")[(set:_t to $j)(if:$g)[(set:_t to $m)](link:"read")[(if:_t's p is "on")[(print:$nothing)]]]\n(link:"other")[(set:$g to true)]\n${movesOff}` +
        setup(maps + "(set:$g to false)"),
      ["m" + SEP + "p", "j" + SEP + "p"],
    );
    expect(exact.join()).toMatch(/runtime error in \[Start\]/);
    expect(covered.join()).toMatch(/error in \[Start\]/);
  });

  test("each try of a shown passage starts from the page as it was before it", () => {
    const { exact, covered } = both(
      `:: Start\n(set:$z to 0)(display:"G")(if:$z is 0)[(print:$nothing)]\n(if:$a < 2)[(link:"more")[(set:$a to it + 1)(goto:"Start")]]\n[[Out]]\n\n:: G\n(if:$a is 0)[(set:$z to 1)]` +
        setup("(set:$a to 0)(set:$z to 0)"),
      ["a"],
    );
    expect(exact.join()).toMatch(/runtime error in \[Start\]/);
    expect(covered.join()).toMatch(/error in \[Start\]/);
  });

  test("real states alone are never reported as the whole chapter", () => {
    const story = parseTwee(`:: Start\n(if:$a < 2)[(link:"more")[(set:$a to it + 1)(goto:"Start")]]\n[[Out]]` + setup("(set:$a to 0)"));
    const report = exploreCovered(story, options, { fixed: ["a"], witnessOnly: true });
    expect(report.proof).toBeUndefined();
    expect(report.truncated).toBe(true);
  });

  test("a page whose only click does nothing for one count of a map with loose keys is a dead end", () => {
    const { exact, covered } = both(
      `:: Start\n(link:"a")[(set:$m's a to "on")(goto:"Start")]\n(link:"b")[(set:$m's b to "on")(goto:"Start")]\n[[Room]]\n\n:: Room\n(link:"go")[(if:(count:(dm-values:$m),"on") > 0)[(goto:"Out")]]` +
        setup('(set:$m to (dm:"a","off","b","off"))'),
      ["m" + SEP + "a", "m" + SEP + "b"],
    );
    expect(exact).toEqual(["1 of 4 ways to a page with nothing to click end without a code"]);
    expect(covered.join()).toMatch(/without a code/);
    // The same when for the other counts the click changes the page.
    const changing = both(
      `:: Start\n(link:"a")[(set:$m's a to "on")(goto:"Start")]\n[[Room]]\n\n:: Room\n(link:"go")[(if:(count:(dm-values:$m),"on") > 0)[(link:"on")[(goto:"Out")]]]` +
        setup('(set:$m to (dm:"a","off","b","off"))'),
      ["m" + SEP + "a", "m" + SEP + "b"],
    );
    expect(changing.covered.join()).toMatch(/without a code/);
  });

  describe("a click played in one way of showing a page is played again in another", () => {
    /** A page that reads `$q`, left out, so it is shown once for each of its values. */
    const page = (clicks: string, rest = "") =>
      `:: Start\n(if:$q)[Lit.](else:)[Dark.]\n${clicks}\n(link:"q")[(set:$q to true)(goto:"Start")]\n[[Out]]${rest}` + setup("(set:$q to false)");

    test("when a passage it shows reads the value that tells the two apart", () => {
      const { exact, covered } = both(page(`(link:"look")[(display:"D")]`, `\n\n:: D\n(if:$q)[(print:$nothing)]`), ["q"]);
      expect(exact.join()).toMatch(/runtime error in \[Start\]/);
      expect(covered.join()).toMatch(/error in \[Start\]/);
    });

    test("when it changes the page, and what it leaves there reads that value", () => {
      const { exact, covered } = both(page(`(link:"open")[(link:"in")[(if:$q)[(print:$nothing)]]]`), ["q"]);
      expect(exact.join()).toMatch(/runtime error in \[Start\]/);
      expect(covered.join()).toMatch(/error in \[Start\]/);
    });

    test("when something else was typed in", () => {
      const story = parseTwee(page(`(input: bind $word)\n(link:"say")[(if:$word is "b")[(print:$nothing)]]`));
      const typing = { ...options, inputs: { word: ["a", "b"] } };
      expect(Object.keys(explore(story, typing).errors)).toEqual(["Start"]);
      expect(coverAlone(story, typing, ["q"]).alarms.map((a) => a.kind + " in " + a.passage)).toContain("error in Start");
    });
  });

  const E = "(print:$nothing)";
  const flips = (name: string) => `(link:"${name}")[(set:$${name} to not $${name})(goto:"Start")]`;
  const twoMaps = '(set:$m to (dm:"p","off"))(set:$j to (dm:"p","off"))';
  test.each<[string, string, string[]]>([
    [
      "a shown passage after a count whose range is another in each way of showing the page",
      `:: Start\n(set:$n to (count:(dm-values:$m),"on"))(display:"P")(if:$g)[G]\n(link:"a")[(set:$m's a to "off")(goto:"Start")]\n(link:"f")[(set:$f to true)(goto:"Start")]\n${flips("g")}\n[[Out]]\n\n:: P\n(if:$n is 0)[(if:$f)[${E}]]` +
        setup('(set:$m to (dm:"a","on","b","off"))(set:$f to false)(set:$g to false)'),
      ["m" + SEP + "a", "f", "g"],
    ],
    [
      "a shown passage that reads a temp variable set from a count",
      `:: Start\n(set:_n to (count:(dm-values:$m),"on"))(display:"P")(if:$g)[G]\n(link:"a")[(set:$m's a to "on")(goto:"Start")]\n(link:"b")[(set:$m's b to "on")(goto:"Start")]\n(link:"f")[(set:$f to true)(goto:"Start")]\n${flips("g")}\n[[Out]]\n\n:: P\n(if:_n is 2)[(if:$f)[${E}]]` +
        setup('(set:$m to (dm:"a","off","b","off"))(set:$f to false)(set:$g to false)'),
      ["m" + SEP + "a", "m" + SEP + "b", "f", "g"],
    ],
    [
      "a passage shown three times in a loop",
      `:: Start\n(set:$z to 0)(for:each _i, 1, 2, 3)[(display:"P")]\n(link:"f")[(set:$f to true)(goto:"Start")]\n[[Out]]\n\n:: P\n(set:$z to it + 1)(if:$z is 3)[(if:$f)[${E}]]` + setup("(set:$f to false)(set:$z to 0)"),
      ["f"],
    ],
    [
      "a shown passage that shows another, which copies a map by a loose value",
      `:: Start\n(display:"A")(if:$k's p is "on")[${E}]\n(link:"p")[(set:$m's p to "on")(goto:"Start")]\n${flips("f")}\n[[Out]]\n\n:: A\n(display:"B")\n\n:: B\n(if:$f)[(set:$k to $m)]` +
        setup('(set:$m to (dm:"p","off"))(set:$k to (dm:"p","off"))(set:$f to false)'),
      ["m" + SEP + "p", "f"],
    ],
    [
      "a page that sets one key of a map to what it held, and a click that reads it",
      `:: Start\n(if:$l)[(set:$m's a to 1)](link:"press")[(if:$m's a is 2)[${E}]]\n(link:"two")[(set:$m's a to 2)(goto:"Start")]\n${flips("l")}\n[[Out]]` + setup('(set:$m to (dm:"a",1))(set:$l to true)'),
      ["m" + SEP + "a", "l"],
    ],
    [
      "a page that sets a whole map to what it held, and a click that reads it",
      `:: Start\n(if:$l)[(set:$m to (dm:"a",1))](link:"press")[(if:$m's a is 2)[${E}]]\n(link:"two")[(set:$m's a to 2)(goto:"Start")]\n${flips("l")}\n[[Out]]` + setup('(set:$m to (dm:"a",1))(set:$l to true)'),
      ["m" + SEP + "a", "l"],
    ],
    [
      "a temp variable a click reads, set from a loose value one way and from a number the other",
      `:: Start\n(set:_t to 1)(if:$l)[(set:_t to $x)](link:"press")[(if:_t is 2)[${E}]]\n(link:"two")[(set:$x to 2)(goto:"Start")]\n${flips("l")}\n[[Out]]` + setup("(set:$x to 1)(set:$l to false)"),
      ["x", "l"],
    ],
    [
      "one map or another put inside a map, and a click that reads through it",
      `:: Start\n(if:$l)[(set:$n's in to $m)](else:)[(set:$n's in to $j)](link:"press")[(if:$n's in's p is "on")[${E}]]\n(link:"p")[(set:$m's p to "on")(goto:"Start")]\n${flips("l")}\n[[Out]]` +
        setup(twoMaps + '(set:$n to (dm:"in",(dm:"p","off")))(set:$l to false)'),
      ["m" + SEP + "p", "j" + SEP + "p", "l"],
    ],
    [
      "one map or another put in an array, and a click that reads through it",
      `:: Start\n(if:$l)[(set:$r to (a:$m))](else:)[(set:$r to (a:$j))](link:"press")[(if:$r's 1st's p is "on")[${E}]]\n(link:"p")[(set:$m's p to "on")(goto:"Start")]\n${flips("l")}\n[[Out]]` +
        setup(twoMaps + "(set:$r to (a:))(set:$l to false)"),
      ["m" + SEP + "p", "j" + SEP + "p", "l"],
    ],
  ])("the error is found behind %s", (_name, twee, fixed) => {
    const { exact, covered } = both(twee, fixed);
    expect(exact.join()).toMatch(/runtime error in \[Start\]/);
    expect(covered.join()).toMatch(/error in \[Start\]/);
  });

  test("a counter with no end left out is cut off and reported so, not passed", () => {
    const counting = parseTwee(`:: Start\nTurn (print:$n).\n(link:"again")[(set:$n to it + 1)(goto:"Start")]\n[[Out]]` + setup("(set:$n to 0)"));
    expect(explore(counting, { ...options, maxStates: 500 }).truncated).toBe(true);
    const report = exploreCovered(counting, options, { fixed: ["n"] });
    expect(report.truncated).toBe(true);
    expect(shipProblems(report).join()).toMatch(/the results are incomplete/);
    // Nor is it chosen: left to itself, the chapter is cut off by how many clicks deep it goes.
    expect(chooseLoose(counting, options)).toEqual([]);
    const alone = exploreCovered(counting, options);
    expect(alone.proof!.loose).toEqual([]);
    expect(alone.truncated).toBe(true);
    expect(alone.states).toBeLessThan(5000);
  }, 30_000);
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

describe("generated stories", () => {
  /** A small story put together at random: a hub with moves, and pages, clicks and shown passages that read and write what the moves change. */
  function generated(random: () => number): { twee: string; leaves: string[] } {
    const int = (n: number) => Math.floor(random() * n);
    const pick = <T>(of: T[]): T => of[int(of.length)];
    const atom = () =>
      pick([
        `$a is ${int(3)}`,
        `$b > ${int(2)}`,
        "$f",
        "not $f",
        `$m's p is "on"`,
        `$m's q is "off"`,
        `(count:(dm-values:$m),"on") is ${int(3)}`,
        `visits is ${1 + int(3)}`,
        `$x is ${int(3)}`,
        `$a + $b is ${int(4)}`,
        `$k's p is "on"`,
      ]);
    const cond = () => (random() < 0.5 ? atom() : `(${atom()}) ${pick(["and", "or"])} (${atom()})`);
    const effect = () => pick([`(set:$x to ${int(3)})`, "(set:$x to $a)", "(set:$f to not $f)", `(set:$m's p to "on")`, `(set:$m's q to "off")`, "(set:$k to $m)", "(set:$x to it)"]);
    const bad = () => pick(["(print:$nothing)", '(goto:"Pit")', '(goto:"Pit")']);
    const shown: string[] = [];
    const gadget = (i: number): string => {
      switch (int(5)) {
        case 0:
          return `(if:${cond()})[${effect()}](link:"press${i}")[(if:${cond()})[${bad()}]]`;
        case 1:
          return `(link:"write${i}")[${effect()}](link:"read${i}")[(if:${cond()})[${bad()}]]`;
        case 2:
          shown.push(`:: D${i}\n` + pick([`(if:${cond()})[${effect()}]`, `(if:${cond()})[(link:"shown${i}")[${bad()}]]`, `(set:_t to $a)(link:"shown${i}")[(if:(_t is ${int(3)}) and (${cond()}))[${bad()}]]`, `Now (print:$b). (if:${cond()})[${bad()}]`]));
          return `(display:"D${i}")(if:${cond()})[${bad()}]`;
        case 3:
          return `(set:_n to (count:(dm-values:$m),"on"))(if:_n is ${int(3)})[${effect()}](if:${cond()})[${bad()}]`;
        default:
          return `(if:${cond()})[${effect()}](if:${cond()})[${bad()}]`;
      }
    };
    const gadgets = Array.from({ length: 1 + int(3) }, (_, i) => gadget(i));
    // A page of its own for what the two memories of the covering run must tell apart, so that a
    // miss there is not hidden by the same fault found on the hub. `first` holds for the values
    // the story starts with and `later` does not, which is the order the covering run tries them in.
    const first = () => pick(["not $f", "$a is 0", "$b is 0", `$m's q is "off"`]);
    const later = () => pick(["$f", "$a > 0", "$b > 0", `$m's q is "on"`]);
    const lab = pick([
      // Sets a value to what it already held, and a click reads it.
      () => `(if:${first()})[(set:$x to 0)](link:"press")[(if:$x is ${1 + int(2)})[(print:$nothing)]]`,
      // The same with a whole map.
      () => `(if:${first()})[(set:$k to (dm:"p","off","q","off"))](link:"press")[(if:$k's p is "on")[(print:$nothing)]]`,
      // A shown passage reads a count taken before it.
      () => {
        shown.push(`:: Counted\n(if:$x is ${1 + int(2)})[(if:${later()})[(print:$nothing)]]`);
        return `(set:$x to (count:(dm-values:$m),"on"))(display:"Counted")`;
      },
      // A passage shown twice goes by how often.
      () => {
        shown.push(`:: Twice\n(set:$x to it + 1)(if:$x is 2)[(if:${later()})[(print:$nothing)]]`);
        return `(set:$x to 0)(display:"Twice")(display:"Twice")`;
      },
    ])();
    const room = Array.from({ length: 1 + int(2) }, (_, i) => `(link:"leave${i}")[(if:${cond()})[(goto:"${pick(["Out", "Start"])}")]]`).join("\n");
    const out = pick([`(set:$code to "C" + (str:$a))`, `(if:${cond()})[(set:$code to "C" + (str:$b))]`, `(if:${cond()})[(set:$code to "ONE")](else:)[(set:$code to "TWO")]`]);
    const twee =
      `:: Start\nTurn (print:visits).\n${gadgets.join("\n")}\n` +
      `(if:$a < 2)[(link:"a+")[(set:$a to it + 1)(goto:"Start")]]\n(if:$b < 2)[(link:"b+")[(set:$b to it + 1)(goto:"Start")]]\n` +
      `(link:"f")[(set:$f to not $f)(goto:"Start")]\n(link:"p")[(set:$m's p to "on")(goto:"Start")]\n(link:"q")[(set:$m's q to "on")(goto:"Start")]\n` +
      `(link:"x")[(set:$x to $a)(goto:"Start")]\n(link:"k")[(set:$k to $m)(goto:"Start")]\n[[Out]]\n[[Room]]\n[[Lab]]\n\n` +
      `:: Out\n${out}\n\n:: Room\n${room}\n\n:: Lab\n${lab}\n[[Start]]\n\n:: Pit\nNothing here.\n\n${shown.join("\n\n")}\n\n` +
      `:: Setup [startup]\n(set:$a to 0)(set:$b to 0)(set:$f to false)(set:$x to 0)(set:$m to (dm:"p","off","q","off"))(set:$k to (dm:"p","off","q","off"))(set:$code to "")\n`;
    return { twee, leaves: ["a", "b", "f", "x", "m" + SEP + "p", "m" + SEP + "q", "k" + SEP + "p", "k", "#visits" + SEP + "Start"] };
  }

  // FUZZ=2000 plays that many stories: the way to look for a miss after a change to the covering run.
  const stories = Number(process.env.FUZZ ?? 100);
  test(
    "whatever the story and the leaves left out, the covering run stops what the exact one stops",
    () => {
      // mulberry32, in 32-bit integer steps: a multiplication in doubles loses bits and comes round after a few thousand draws.
      let seed = Number(process.env.FUZZ_SEED ?? 11) | 0;
      const random = () => {
        seed = (seed + 0x6d2b79f5) | 0;
        let x = Math.imul(seed ^ (seed >>> 15), 1 | seed);
        x = (x + Math.imul(x ^ (x >>> 7), 61 | x)) ^ x;
        return ((x ^ (x >>> 14)) >>> 0) / 4294967296;
      };
      const told = new Set<string>();
      let broken = 0;
      for (let i = 0; i < stories; i++) {
        const { twee, leaves } = generated(random);
        told.add(twee);
        const story = parseTwee(twee);
        const exact = explore(story, { ...options, maxStates: 30_000 });
        expect(exact.truncated).toBe(false);
        if (shipProblems(exact).some((p) => !/is unreachable/.test(p))) broken++;
        for (let j = 0; j < 2; j++) {
          const fixed = leaves.filter(() => random() < (j ? 0.35 : 0.7));
          try {
            expectCovers(exploreCovered(story, options, { fixed }), exact, coverAlone(story, options, fixed));
          } catch (e) {
            throw new Error(`story ${i}, left out ${JSON.stringify(fixed)}:\n${twee}\n${(e as Error).message}`);
          }
        }
      }
      // As many stories as were asked for, or the generator is going round.
      expect(told.size).toBe(stories);
      // Both kinds must be among them, or the check says nothing.
      expect(broken).toBeGreaterThan(stories / 10);
      expect(broken).toBeLessThan(stories);
    },
    stories * 3000,
  );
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
    // A chapter of a series is held to that limit with nothing asked for; here it is made small.
    expect(EXACT.waiting).toBe(500_000);
    EXACT.waiting = 20;
    try {
      const report = exploreWithCodes(gated, carry, ["KEY"]);
      expect(report.proof!.alarms).toEqual([]);
      expect(Object.keys(report.ownEndings!)).toEqual(["DARK"]);
    } finally {
      EXACT.waiting = 500_000;
    }
  }, 30_000);

  test("where a wrong code gets to counts what only its covering run reaches", () => {
    const report = exploreCovered(lamps, options, { fixed: [] });
    const onlyCovered = { ...report, reached: ["Door"], proof: { ...report.proof!, coveredOnly: ["Check"] } };
    expect([...reachOf(onlyCovered)].sort()).toEqual(["Check", "Door"]);
    expect([...reachOf(explore(lamps, options))].sort()).toEqual([...explore(lamps, options).reached].sort());
  });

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
