import { describe, expect, test } from "vitest";
import {
  ambienceFor,
  conditionFor,
  conditionOf,
  documentFor,
  inventoryOf,
  isSting,
  TITLE_DEFAULTS,
  titleLook,
  validateGame,
  type GameConfig,
} from "../src/engine/game.ts";
import type { Story } from "../src/engine/source.ts";
import { variablesSet } from "../src/engine/validate.ts";

const story: Story = {
  title: "t",
  start: "A",
  format: "Harlowe",
  formatVersion: "3.3.9",
  stylesheet: "",
  passages: [
    { name: "Setup", tags: ["startup"], text: "(set:$calm to 4)(set:$bag to (a:))" },
    { name: "A", tags: ["floor-3"], text: "She picks up a rusty knife from the floor." },
    { name: "Diary", tags: [], text: "Page one." },
  ],
};

const config: GameConfig = {
  title: { image: "scenes/key.jpg" },
  audio: { default: "drone", rooms: { cell: "hum" }, tags: { "floor-3": "wind" }, stings: [{ chapter: "01", passage: "A" }] },
  documents: [{ chapter: "01", passage: "Diary", title: "Diary" }],
  condition: {
    variable: "calm",
    states: [
      { value: 4, label: "Normal", level: "fine" },
      { value: 1, label: "Pánico", level: "critical" },
    ],
  },
  inventory: { variable: "bag", items: { Knife: { quote: { chapter: "01", passage: "A", text: "a rusty knife" } } } },
};

describe("game helpers", () => {
  test("the condition is the author's own state for the variable's value", () => {
    expect(conditionFor(config, 1)?.label).toBe("Pánico");
    expect(conditionFor(config, 7)).toBeUndefined();
    expect(conditionFor({}, 4)).toBeUndefined();
  });

  test("the inventory is read from the story's array, and absent when the chapter has none", () => {
    expect(inventoryOf(config, { bag: ["Knife"] })).toEqual(["Knife"]);
    expect(inventoryOf(config, {})).toBeUndefined();
  });

  test("the condition and the inventory may live inside a datamap, and a chapter without it has neither", () => {
    const nested: GameConfig = { condition: { ...config.condition!, variable: "state's calm" }, inventory: { variable: "$state's bag" } };
    const vars = { state: { kind: "datamap" as const, entries: { calm: 1, bag: ["Knife"] } } };
    expect(conditionOf(nested, vars)?.label).toBe("Pánico");
    expect(inventoryOf(nested, vars)).toEqual(["Knife"]);
    expect(conditionOf(nested, { state: { kind: "datamap", entries: {} } })).toBeUndefined();
    expect(conditionOf(nested, {})).toBeUndefined();
    expect(inventoryOf(nested, { state: 3 })).toBeUndefined();
    expect(conditionOf(config, { calm: 4 })?.label).toBe("Normal");
  });

  test("ambience comes from the room, then the passage's tags, then the default", () => {
    expect(ambienceFor(config, "cell", ["floor-3"])).toBe("hum");
    expect(ambienceFor(config, undefined, ["floor-3"])).toBe("wind");
    expect(ambienceFor(config, undefined, [])).toBe("drone");
    expect(ambienceFor({}, undefined, [])).toBe("silence");
  });

  test("stings and documents fire only on the passages configured for them", () => {
    expect(isSting(config, "01", "A")).toBe(true);
    expect(isSting(config, "01", "Diary")).toBe(false);
    expect(isSting(config, "01", "Hall", ["A"])).toBe(true);
    expect(isSting(config, "01", "Hall", ["Diary"])).toBe(false);
    expect(documentFor(config, "01", "Diary")?.title).toBe("Diary");
    expect(documentFor(config, "02", "Diary")).toBeUndefined();
  });
});

describe("game config validation", () => {
  const chapters = { "01": story };
  const vars = variablesSet(story);

  test("a consistent config passes", () => {
    expect(validateGame(config, chapters, vars, () => true)).toEqual([]);
  });

  test("missing passages, unset variables, unknown sounds, changed quotes and missing art are errors", () => {
    const broken: GameConfig = {
      title: { image: "nope.jpg" },
      audio: { default: "screams" as never, stings: [{ chapter: "01", passage: "Nowhere" }] },
      documents: [{ chapter: "02", passage: "Diary", title: "Diary" }],
      condition: { variable: "sanity", states: [] },
      inventory: { variable: "bag", items: { Knife: { quote: { chapter: "01", passage: "A", text: "a shiny knife" } } } },
      gameOver: { variable: "state's sanity", below: "1" as never, passage: "The End" },
    };
    expect(validateGame(broken, chapters, vars, (p) => p !== "nope.jpg")).toEqual([
      'title: image "nope.jpg" not found.',
      'audio: unknown ambience "screams".',
      'audio sting: passage "Nowhere" not found in chapter 01.',
      'document "Diary": passage "Diary" not found in chapter 02.',
      "condition: no chapter sets $sanity.",
      'inventory item "Knife": the quote is no longer in "A".',
      "game over: no chapter sets $state.",
      "game over: `below` must be a number.",
      'game over: no chapter has a passage named "The End".',
    ]);
  });

  test("an address into a datamap is checked by its variable, and a Game Over rule by its passage", () => {
    const nested: GameConfig = {
      condition: { variable: "bag's calm", states: [] },
      inventory: { variable: "$bag's items" },
      gameOver: { variable: "calm", below: 1, passage: "Diary" },
    };
    expect(validateGame(nested, chapters, vars, () => true)).toEqual([]);
  });
});

describe("a series dresses its title screen", () => {
  const problems = (title: GameConfig["title"]) => validateGame({ title }, { "01": story }, new Set(), () => true);

  test("a series that says nothing gets the reader's own look, and one that chooses gets its choices", () => {
    expect(titleLook({})).toEqual(TITLE_DEFAULTS);
    expect(titleLook({ title: { warning: "w" } })).toEqual({ accent: "#c9a24a", side: "left", backdrop: "room" });
    expect(titleLook({ title: { image: "key.jpg", accent: "#7fd1c7", side: "right", backdrop: "picture" } })).toEqual({ accent: "#7fd1c7", side: "right", backdrop: "picture" });
  });

  test("a title with no image is shown over the room, whatever backdrop it asks for", () => {
    expect(titleLook({ title: { backdrop: "picture" } }).backdrop).toBe("room");
  });

  test("the reader's own accent, and a series' legible one, pass", () => {
    expect(problems({ accent: TITLE_DEFAULTS.accent })).toEqual([]);
    expect(problems({ image: "key.jpg", accent: "#B99CF0", side: "right", backdrop: "picture", tagline: "One line.", warning: "w" })).toEqual([]);
  });

  test("an accent that is not #rrggbb, or too dark to read on the page, is an error", () => {
    expect(problems({ accent: "teal" })).toEqual(['title: accent "teal" is not a colour written as #rrggbb.']);
    expect(problems({ accent: "#abc" })).toEqual(['title: accent "#abc" is not a colour written as #rrggbb.']);
    expect(problems({ accent: "#5a2d82" })).toEqual(['title: accent "#5a2d82" is too dark to read on the page (2.1:1, needs 4.5:1).']);
  });

  test("an unknown side or backdrop, a picture backdrop with no image and a tagline longer than a line are errors", () => {
    expect(problems({ side: "centre" as never, backdrop: "video" as never })).toEqual([
      'title: side "centre" is not one of left, right.',
      'title: backdrop "video" is not one of room, picture.',
    ]);
    expect(problems({ backdrop: "picture" })).toEqual(['title: backdrop "picture" needs an image.']);
    expect(problems({ tagline: "x".repeat(91) })).toEqual(["title: the tagline is 91 characters long; it is one line, of 90 at most."]);
    expect(problems({ tagline: 3 as never })).toEqual(["title: tagline must be text."]);
  });
});
