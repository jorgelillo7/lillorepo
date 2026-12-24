import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";
import { answersFor, explore, exploreSeries, exploreWithCodes, rejectedCodes, rejectedIn, sharedPassages, shipProblems } from "../src/engine/explore.ts";
import { parseTwee } from "../src/engine/source.ts";

const mini = parseTwee(readFileSync(new URL("./fixtures/mini.twee", import.meta.url), "utf8"));

test("every path is played: end codes, dead ends and unreachable passages are reported", () => {
  const report = explore(mini, { endVar: "code", inputs: { name: ["Ana"] } });
  expect(report.errors).toEqual({});
  expect(Object.keys(report.endCodes).sort()).toEqual(["KEY", "LOST"]);
  expect(Object.keys(report.deadEnds)).toEqual(["Door"]);
  expect(report.unreached).toEqual(["Orphan"]);
  expect(report.truncated).toBe(false);
  expect(report.endPaths.LOST).toEqual(["Leave"]);
  expect(report.endPaths.KEY).toEqual(["Take a key", "Pick it up"]);
  expect(report.deadEndPaths.Door).toEqual(["Leave"]);
});

test("a loop between passages terminates once a state repeats", () => {
  const report = explore(mini, { endVar: "code", maxStates: 1000 });
  expect(report.states).toBeLessThan(1000);
});

test("a story whose state grows forever is cut off and says so", () => {
  const counter = parseTwee(":: Start\n(set:$n to it + 1)[[Again|Start]]\n\n:: Setup [startup]\n(set:$n to 0)");
  const report = explore(counter, { maxStates: 50 });
  expect(report.truncated).toBe(true);
  expect(report.states).toBe(50);
});

const fixture = (name: string) => parseTwee(readFileSync(new URL(`./fixtures/stories/demo/${name}`, import.meta.url), "utf8"));

test("a chapter whose every path ends, with a code where it ends with codes, has nothing to fix", () => {
  const reports = exploreSeries([fixture("01.twee"), fixture("02.twee")], { from: "code", to: "previous" });
  expect(reports.map((r) => shipProblems(r))).toEqual([[], []]);
});

test("a (restart:) leads back to the first passage with the state of a fresh start", () => {
  const story = parseTwee(
    ':: Start\n(if:$n is 0)[ [[Go|Over]] ](else:)[never]\n\n:: Over\n(set:$n to 1)(link:"Again")[(restart:)]\n\n:: Setup [startup]\n(set:$n to 0)',
  );
  const report = explore(story);
  expect(report.errors).toEqual({});
  expect(report.states).toBe(2);
  expect(report.deadEnds).toEqual({});
});

test("a passage another chapter also has is shared code: a chapter that does not use it may still ship", () => {
  const library = ":: Lib\nshared\n\n:: Spare\nshared too";
  const one = parseTwee(`:: Start\nEnd.\n\n:: Orphan\nnobody comes here\n\n${library}`);
  const two = parseTwee(`:: Start\n(display:"Lib")\n\n:: Orphan\nanother text under the same name\n\n${library}`);
  expect(sharedPassages([one, two])).toEqual([new Set(["Lib", "Spare"]), new Set(["Lib", "Spare"])]);
  const report = explore(one);
  expect(report.unreached).toEqual(["Lib", "Orphan", "Spare"]);
  expect(shipProblems(report, sharedPassages([one, two])[0])).toEqual(["[Orphan] is unreachable"]);
  expect(sharedPassages([one])).toEqual([new Set()]);
});

test("a passage listed as unreached may stay so, and the list may not go stale", () => {
  const report = explore(parseTwee(":: Start\nEnd.\n\n:: Later\nnot yet\n\n:: Orphan\nnobody comes here"));
  expect(shipProblems(report, new Set(), ["Later"])).toEqual(["[Orphan] is unreachable"]);
  expect(shipProblems(report, new Set(), ["Later", "Orphan", "Start", "Gone"])).toEqual([
    "[Start] is listed as unreached, but it is reached or the chapter does not have it",
    "[Gone] is listed as unreached, but it is reached or the chapter does not have it",
  ]);
});

test("an unreachable passage, a runtime error, a cut-off exploration and an ending without a code each stop a chapter shipping", () => {
  const problems = shipProblems(explore(mini, { endVar: "code", inputs: { name: ["Ana"] } }));
  expect(problems).toEqual(["[Orphan] is unreachable"]);

  const uncoded = parseTwee(':: Start\n[[Win|A]] [[Wander|B]]\n\n:: A\n(set:$code to "WON")Done.\n\n:: B\nNothing here.\n\n:: Setup [startup]\n(set:$code to "")');
  expect(shipProblems(explore(uncoded, { endVar: "code" }))).toEqual(["1 of 2 ways to a page with nothing to click end without a code"]);

  const counter = parseTwee(":: Start\n(set:$n to it + 1)[[Again|Start]]\n\n:: Setup [startup]\n(set:$n to 0)");
  expect(shipProblems(explore(counter, { maxStates: 50 }))).toEqual([
    "exploration stopped at 50 states: the results are incomplete",
    "no path reaches an ending",
  ]);

  const report = explore(fixture("01.twee"), { endVar: "code" });
  expect(shipProblems({ ...report, errors: { Key: "boom" } })).toEqual(["runtime error in [Key]: boom"]);
});

test("a code of the previous chapter that the next treats like a wrong one is named", () => {
  const carry = { from: "code", to: "previous" };
  expect(rejectedCodes(fixture("02.twee"), carry, ["KEY", "LOST"])).toEqual([]);
  expect(rejectedCodes(fixture("02.twee"), carry, ["KEY", "GHOST"])).toEqual(["GHOST"]);
});

test("a passage that counts its visits is explored a bounded number of times, each count told apart", () => {
  const back = parseTwee(":: Start\n(print: visits)[[Room]]\n\n:: Room\n[[Start]]");
  const report = explore(back, { maxStates: 1000 });
  expect(report.truncated).toBe(false);
  expect(report.errors).toEqual({});
  expect(report.states).toBeLessThan(20);
});

test("a field the story checks against a string is tried empty and with that string, so the path behind it is played", () => {
  const lock = parseTwee(
    ':: Start\n(input: bind $combo)(link:"Try")[(if: $combo is "0812")[(go-to:"Open")](else:)[(go-to:"Shut")]]\n\n:: Open\nopen\n\n:: Shut\n[[Start]]\n\n:: Setup [startup]\n(set:$combo to "")',
  );
  expect(answersFor(lock, "combo")).toEqual(["", "0812"]);
  const report = explore(lock);
  expect(report.unreached).toEqual([]);
  expect(report.deadEndPaths.Open).toEqual(["«0812»", "Try"]);
});

test("a chapter explored one carried code at a time reports which codes it refuses", () => {
  const carry = { from: "code", to: "previous" };
  const report = exploreWithCodes(fixture("02.twee"), carry, ["KEY", "GHOST"]);
  expect(rejectedIn(report, ["KEY", "GHOST"])).toEqual(["GHOST"]);
});

test("a code refused at more length than nonsense is still refused", () => {
  const carry = { from: "code", to: "previous" };
  const door = parseTwee(
    ':: Start\n(input: bind $previous)[[Give|Check]]\n\n:: Check\n(if: $previous is "KEY")[ [[In]] ](else-if: $previous is "KEE")[(display: "Near")(display: "Far") [[Back|Start]] ](else:)[ [[Back|Start]] ]\n\n' +
      ':: Near\nalmost\n\n:: Far\nbut no\n\n:: In\n(set:$code to "DONE")\n\n:: Setup [startup]\n(set:$previous to "")(set:$code to "")',
  );
  expect(rejectedCodes(door, carry, ["KEY", "KEE"])).toEqual(["KEE"]);
});

test("a chapter that checks the code and sends the reader on by itself tells a refused one too", () => {
  const door = parseTwee(
    ':: Start\n(input: bind $previous)[[Give|Check]]\n\n:: Check\n(if: $previous is "KEY")[(go-to: "In")](else:)[(go-to: "No")]\n\n:: In\n(set:$code to "DONE")\n\n:: No\n[[Start]]\n\n:: Setup [startup]\n(set:$previous to "")(set:$code to "")',
  );
  expect(rejectedCodes(door, { from: "code", to: "previous" }, ["KEY", "GHOST"])).toEqual(["GHOST"]);
});

describe("codes carried into a chapter", () => {
  // Twelve codes, each carrying in a knife, a mood and a light; only one pair opens a passage.
  const knives = ["kept", "lost", "used"];
  const moods = ["calm", "sad"];
  const lights = ["on", "off"];
  const combos = knives.flatMap((k) => moods.flatMap((m) => lights.map((l) => [k, m, l])));
  const codes = combos.map((c) => c.join("-").toUpperCase());
  const set = combos.map((c, i) => `(if: $previous is "${codes[i]}")[(set:$knife to "${c[0]}")(set:$mood to "${c[1]}")(set:$light to "${c[2]}")]`).join("\n");
  const story = parseTwee(
    `:: Start\n(input: bind $previous)(link:"Give")[\n${set}\n(if: $knife is "")[(go-to:"Start")](else:)[(go-to:"Hall")]]\n\n` +
      `:: Hall\n(if: $knife is "used" and $mood is "sad")[ [[Secret]] ][[Out]]\n\n:: Secret\n[[Out]]\n\n:: Out\n(set:$code to "DONE_" + $previous)\n\n` +
      `:: Setup [startup]\n(set:$previous to "")(set:$knife to "")(set:$mood to "")(set:$light to "")(set:$code to "")`,
  );
  const carry = { from: "code", to: "previous" };

  test("past a handful of codes, a sample with every pair of carried-in values is played in full, and still reaches what one pair opens", () => {
    const report = exploreWithCodes(story, carry, codes);
    expect(report.sampled!.length).toBeLessThan(codes.length);
    expect(report.unreached).toEqual([]);
    expect(rejectedIn(report, codes)).toEqual([]);
    expect(report.ownEndings).toEqual({ DONE: expect.any(Number) });
  });

  test("every code can still be played in full", () => {
    const report = exploreWithCodes(story, carry, codes, { everyCode: true });
    expect(report.sampled).toBeUndefined();
    expect(Object.keys(report.endCodes)).toHaveLength(codes.length);
  });
});

test("after a (link:) hook that stays on the page, the choices left are played with the state it left", () => {
  const story = parseTwee(
    ':: Start\n(link:"Talk")[(set:$talked to true)Hello.] (link:"Look")[A wall.] [[Leave|Door]]\n\n:: Door\n(if:$talked)[(set:$code to "FRIEND")](else:)[(set:$code to "ALONE")]\n\n:: Setup [startup]\n(set:$talked to false)(set:$code to "")',
  );
  const report = explore(story, { endVar: "code" });
  expect(report.endPaths).toEqual({ ALONE: ["Leave"], FRIEND: ["Talk", "Leave"] });
});

test("a choice in a hook that another choice emptied is not played", () => {
  const story = parseTwee(
    ':: Start\n|ways>[[[Leave|Door]]](link:"Talk")[(set:$talked to true)(replace:?ways)[](link:"Run")[(goto:"Woods")]]\n\n:: Door\n(if:$talked)[(display:"Never")]\n\n:: Woods\nTrees.\n\n:: Never\nno\n\n:: Setup [startup]\n(set:$talked to false)',
  );
  const report = explore(story);
  expect(report.errors).toEqual({});
  expect(report.unreached).toEqual(["Never"]);
  expect(report.deadEndPaths).toEqual({ Door: ["Leave"], Woods: ["Talk", "Run"] });
});

const SETUP = ':: Setup [startup]\n(set:$x to 0)(set:$code to "")';

test("a choice that only shows more choices leaves the others to be played with them there", () => {
  const story = parseTwee(
    `:: Start\n(link:"Look")[(if:$x is 0)[ [[Door]] ]](link:"Take")[(set:$x to 1)]\n\n:: Door\n(if:$x is 1)[(set:$code to "OPEN")](else:)[(set:$code to "SHUT")]\n\n${SETUP}`,
  );
  expect(explore(story, { endVar: "code" }).endPaths).toEqual({ SHUT: ["Look", "Door"], OPEN: ["Look", "Take", "Door"] });
});

test("a page whose choices all run out on it is a dead end, without a code", () => {
  const emptied = parseTwee(`:: Start\n|w>[ [[Door]] ](link:"Eat")[(replace:?w)[]Gone.]\n\n:: Door\n(set:$code to "OUT")\n\n${SETUP}`);
  const report = explore(emptied, { endVar: "code" });
  expect(report.deadEndPaths).toEqual({ Start: ["Eat"], Door: ["Door"] });
  expect(shipProblems(report).join()).toMatch(/end without a code/);
  const texts = explore(parseTwee(`:: Start\n(link:"A")[a](link:"B")[b]\n\n${SETUP}`));
  expect(texts.deadEndPaths).toEqual({ Start: ["A", "B"] });
});

test("hooks that stay on a page and never stop changing the state are cut off, and it says so", () => {
  const story = parseTwee(`:: Start\n(display:"Menu")\n\n:: Menu\n(link:"More")[(set:$x to it + 1)(display:"Menu")]\n\n${SETUP}`);
  expect(explore(story, { maxStates: 100 }).truncated).toBe(true);
  expect(explore(story).truncated).toBe(true);
});

test("the same choice in a hook that can be emptied and out of it are two choices", () => {
  const story = parseTwee(
    `:: Start\n|m>[(link:"A")[(replace:?k)[]|h>[ [[Go]] ](display:"C")]]|k>[(link:"B")[(replace:?m)[] [[Go]] (display:"C")]]\n\n:: C\n(link:"C")[(set:$x to 1)(replace:?h)[]]\n\n:: Go\n(if:$x is 1)[(set:$code to "LATE")](else:)[(set:$code to "SOON")]\n\n${SETUP}`,
  );
  expect(explore(story, { endVar: "code" }).endPaths.LATE).toEqual(["B", "C", "Go"]);
});
