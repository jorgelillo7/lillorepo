import { describe, expect, test } from "vitest";
import { addressOf, valueAt } from "../src/engine/address.ts";
import { explore, shipProblems } from "../src/engine/explore.ts";
import { Runtime, destinationOf, type Action, type GameOverRule } from "../src/engine/runtime.ts";
import { parseTwee } from "../src/engine/source.ts";

const rule: GameOverRule = { variable: "state's calm", below: 1, passage: "The End" };

/** A story written for these tests: calm kept in a datamap, a footer with a hidden link as an author's own Harlowe build needs one. */
const story = parseTwee(`:: StoryData
{"start": "Start"}

:: Setup [startup]
(set:$state to (dm:"calm", 1))(set:$seen to 0)

:: Footer [footer]
{(if:$state's calm < 1 and (passage:)'s name is not "The End")[<span class="divert" hidden>(link-goto:"over", "The End")</span>]}

:: Start
The corridor.
(link:"Scream")[(set:$state's calm to 0)(goto:"Hall")]
[[Walk on|Hall]]

:: Hall
The whole text of the hall.
[[Door|Room]]
(link-goto:"Stairs", "Room")
(link:"Hide")[(set:$seen to 1)(goto:"Room")]

:: Room
Nothing to choose here.

:: The End
It is over.
(link:"Start again")[(restart:)]
`);

const click = (rt: Runtime, vars: Record<string, never> | ReturnType<Runtime["start"]>, page: ReturnType<Runtime["visit"]>, label: string) => {
  const action = page.actions.find((a) => a.label === label) as Action;
  return destinationOf(page, action) ?? rt.reveal(vars, action as Extract<Action, { kind: "reveal" }>).goto;
};

describe("an address into the story's state", () => {
  test("a variable, or a key inside its datamaps, is named as the story writes it", () => {
    expect(addressOf("sanity")).toEqual({ variable: "sanity", keys: [] });
    expect(addressOf("$state's sanity")).toEqual({ variable: "state", keys: ["sanity"] });
    const vars = { n: 3, state: { kind: "datamap" as const, entries: { calm: 2, bag: ["Key"], deep: { kind: "datamap" as const, entries: { x: 1 } } } } };
    expect(valueAt(vars, "n")).toBe(3);
    expect(valueAt(vars, "state's calm")).toBe(2);
    expect(valueAt(vars, "$state's bag")).toEqual(["Key"]);
    expect(valueAt(vars, "state's deep's x")).toBe(1);
  });

  test("a variable never set, a key the datamap lacks and a key asked of something else read as nothing", () => {
    const vars = { n: 3, state: { kind: "datamap" as const, entries: { calm: 2 } } };
    expect(valueAt(vars, "missing")).toBeUndefined();
    expect(valueAt(vars, "missing's calm")).toBeUndefined();
    expect(valueAt(vars, "state's bag")).toBeUndefined();
    expect(valueAt(vars, "n's calm")).toBeUndefined();
    expect(valueAt(vars, "toString")).toBeUndefined();
  });
});

describe("a link the page hides", () => {
  const actions = (text: string) => {
    const rt = new Runtime(parseTwee(`:: Start\n${text}\n\n:: B\nEnd.`));
    return rt.visit(rt.start(), "Start").actions.map((a) => a.label);
  };

  test("only a link inside an element with the hidden attribute is left out, and the links after it are choices again", () => {
    expect(actions('<span hidden>[[In|B]]</span> [[After|B]]')).toEqual(["After"]);
    expect(actions('<div hidden="until-found"><div>[[In|B]]</div>[[Still in|B]]</div>[[After|B]]')).toEqual(["After"]);
  });

  test("a class or a title that says hidden, and an element with no content, hide nothing", () => {
    expect(actions('<span class="a hidden b" title=\'so hidden \'>[[Shown|B]]</span>')).toEqual(["Shown"]);
    expect(actions('<img hidden src="x.png"> [[One|B]] <br hidden> [[Two|B]]')).toEqual(["One", "Two"]);
  });
});

describe("the Game Over rule", () => {
  test("below the threshold the passage shows in full, and every kind of link leads to the Game Over passage", () => {
    const rt = new Runtime(story, { gameOver: rule });
    const vars = rt.start();
    const start = rt.visit(vars, "Start");
    expect(start.diverted).toBeUndefined();
    expect(click(rt, vars, start, "Scream")).toBe("Hall");

    const hall = rt.visit(vars, "Hall");
    expect(hall.html).toContain("The whole text of the hall.");
    expect(hall.diverted).toBe("The End");
    expect(hall.actions.map((a) => a.label)).toEqual(["Door", "Stairs", "Hide"]);
    for (const a of hall.actions) expect(destinationOf(hall, a)).toBe("The End");
  });

  test("the targets a diverted page renders are the story's own, so the room keeps its things", () => {
    const rt = new Runtime(story, { gameOver: rule });
    const vars = rt.start();
    vars.state = { kind: "datamap", entries: { calm: 0 } };
    expect(rt.visit(vars, "Hall").actions.filter((a) => a.kind === "link").map((a) => a.target)).toEqual(["Room", "Room"]);
  });

  test("a diverted link's own effects do not run", () => {
    const report: string[] = [];
    explore(story, { gameOver: rule, onVisit: (passage, vars) => report.push(`${passage}:${valueAt(vars, "state's calm")}:${vars.seen}`) });
    expect(report).toContain("The End:0:0");
    expect(report).not.toContain("The End:0:1");
    expect(report).not.toContain("Room:0:1");
    expect(report).not.toContain("Room:0:0");
  });

  test("the rule does not apply inside the Game Over passage: its restart link still runs", () => {
    const rt = new Runtime(story, { gameOver: rule });
    const vars = rt.start();
    vars.state = { kind: "datamap", entries: { calm: 0 } };
    const over = rt.visit(vars, "The End");
    expect(over.diverted).toBeUndefined();
    const again = over.actions[0];
    expect(destinationOf(over, again)).toBeUndefined();
    expect(rt.reveal(vars, again as Extract<Action, { kind: "reveal" }>).restart).toBe(true);
  });

  test("at the threshold, with no rule, or where the story does not keep the variable, links go where they say", () => {
    const at = new Runtime(story, { gameOver: rule });
    const vars = at.start();
    expect(at.visit(vars, "Hall").diverted).toBeUndefined();

    const none = new Runtime(story);
    const low = none.start();
    low.state = { kind: "datamap", entries: { calm: 0 } };
    expect(none.visit(low, "Hall").diverted).toBeUndefined();

    const plain = parseTwee(":: Start\n[[Go|B]]\n\n:: B\nEnd.");
    const rt = new Runtime(plain, { gameOver: rule });
    expect(rt.visit(rt.start(), "Start").diverted).toBeUndefined();
  });

  test("a link inside an element the page hides is not a choice: a diverted passage with no link of its own is a dead end", () => {
    const rt = new Runtime(story, { gameOver: rule });
    const vars = rt.start();
    vars.state = { kind: "datamap", entries: { calm: 0 } };
    const room = rt.visit(vars, "Room");
    expect(room.html).toContain("over");
    expect(room.actions).toEqual([]);

    const report = explore(story, { gameOver: rule });
    expect(report.errors).toEqual({});
    expect(report.deadEnds).toEqual({ Room: 2 });
    expect(Object.values(report.deadEndPaths).flat()).not.toContain("over");
  });

  test("the explorer follows the rule: the Game Over passage is reached only through it, and the chapter may ship", () => {
    const without = explore(story);
    expect(without.unreached).toEqual(["The End"]);
    const report = explore(story, { gameOver: rule });
    expect(report.unreached).toEqual([]);
    expect(report.visited).toContain("The End");
    expect(shipProblems(report)).toEqual([]);
  });

  test("a story that falls below the threshold without the Game Over passage fails loudly", () => {
    const broken = parseTwee(':: Start\n[[Go|B]]\n\n:: B\nEnd.\n\n:: Setup [startup]\n(set:$state to (dm:"calm", 0))');
    const report = explore(broken, { gameOver: rule });
    expect(report.errors.Start).toMatch(/no passage named "The End"/);
  });
});

describe("a (link:) that lowers the number and stays on the page", () => {
  /** The author's D-05: the text stays, and the next click of any kind leads to the Game Over passage. */
  const inPlace = parseTwee(`:: StoryData
{"start": "Start"}

:: Setup [startup]
(set:$state to (dm:"calm", 1))(set:$seen to 0)

:: Start
The corridor.
(link:"Breathe")[(set:$state's calm to 0)You can't breathe. (link:"Run")[(set:$seen to 1)(goto:"Room")]]
[[Walk on|Room]]
(link-goto:"Stairs", "Room")

:: Room
Nothing to choose here.

:: The End
It is over.
`);

  test("the next click, on the page or in what the hook revealed, leads to the Game Over passage and runs nothing", () => {
    const rt = new Runtime(inPlace, { gameOver: rule });
    for (const label of ["Run", "Walk on", "Stairs"]) {
      const vars = rt.start();
      const page = rt.visit(vars, "Start");
      expect(page.diverted).toBeUndefined();
      const breathe = page.actions.find((a) => a.label === "Breathe") as Extract<Action, { kind: "reveal" }>;
      const revealed = rt.reveal(vars, breathe);
      expect(revealed.html).toContain("You can't breathe.");
      expect(revealed.diverted).toBe("The End");
      const next = [...page.actions, ...revealed.actions].find((a) => a.label === label) as Action;
      expect(destinationOf(revealed, next)).toBe("The End");
      expect(valueAt(vars, "seen")).toBe(0);
    }
  });

  test("a hook that leaves the number at the threshold diverts nothing", () => {
    const rt = new Runtime(inPlace, { gameOver: { ...rule, below: 0 } });
    const vars = rt.start();
    const page = rt.visit(vars, "Start");
    const revealed = rt.reveal(vars, page.actions.find((a) => a.label === "Breathe") as Extract<Action, { kind: "reveal" }>);
    expect(revealed.diverted).toBeUndefined();
  });

  test("the explorer follows it: the Game Over passage is reached through the hook", () => {
    const report = explore(inPlace, { gameOver: rule });
    expect(report.visited).toContain("The End");
    expect(report.unreached).toEqual([]);
  });
});
