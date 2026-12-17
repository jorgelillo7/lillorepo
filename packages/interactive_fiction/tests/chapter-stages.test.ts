import { describe, expect, test } from "vitest";
import { nextEntry, nextStage, stagesOf, type Facts } from "../scripts/chapter-stages.ts";
import { asFinal } from "../scripts/series.ts";

const published: Facts = {
  listed: true,
  draft: false,
  textProblems: [],
  webProblems: [],
  scenes: ["hall"],
  plannedImages: [],
  questions: [],
  scenesWithoutWorld: [],
  scenesWithoutPin: [],
  notPublishable: [],
  live: "same",
};
const state = (f: Partial<Facts>, name: string) => stagesOf({ ...published, ...f }).find((s) => s.name === name)?.state;

describe("where a chapter stands", () => {
  test("a chapter the site already shows has nothing left", () => {
    const stages = stagesOf(published);
    expect(stages.every((s) => s.state === "done")).toBe(true);
    expect(nextStage(stages)).toBeUndefined();
  });

  test("a chapter whose folder has just arrived starts with a quick play and is missing everything else", () => {
    const stages = stagesOf({ ...published, listed: false, draft: true, scenes: null, live: "missing", notPublishable: ["another branch"] });
    expect(nextStage(stages)?.name).toBe("Quick play");
    expect(stages.filter((s) => s.state === "todo").map((s) => s.name)).toEqual(["Listed in series.json", "Pictures", "Clickable areas, art bible, game layer", "3D rooms", "Draft flag off", "On the published branch", "Live"]);
  });

  test("what is broken comes before what is left, whatever its place", () => {
    const stages = stagesOf({ ...published, live: "older", draft: true, webProblems: ["a hotspot without an area"] });
    expect(nextStage(stages)?.name).toBe("Clickable areas, art bible, game layer");
  });

  test("the gate counts as passed only when it ran or this very version is live", () => {
    expect(state({ live: "older" }, "Full gate")).toBe("not run");
    expect(state({ live: undefined }, "Full gate")).toBe("not run");
    expect(state({ live: "older", gate: true }, "Full gate")).toBe("done");
    expect(state({ gate: false }, "Full gate")).toBe("broken");
  });

  test("a gate passed earlier counts for the same content, and is asked for again after a change", () => {
    expect(state({ live: "older", passedBefore: { commit: "abc1234", same: true } }, "Full gate")).toBe("done");
    expect(state({ live: "older", passedBefore: { commit: "abc1234", same: false } }, "Full gate")).toBe("not run");
  });

  test("a room that is not pinned, an open question and the draft flag are each left to do", () => {
    expect(state({ scenesWithoutPin: ["hall"] }, "3D rooms")).toBe("todo");
    expect(state({ questions: ["hall: how many doors?"] }, "Questions for the author")).toBe("todo");
    expect(state({ draft: true }, "Draft flag off")).toBe("todo");
  });
});

describe("a chapter not listed yet", () => {
  test("is read from the last chapter's sources with its own number, as a draft", () => {
    const last = { id: "03", source: ["shared/style", "Part 3/src"], scenes: "03-scenes.json" };
    expect(nextEntry([last], "04")).toEqual({ id: "04", source: ["shared/style", "Part 4/src"], draft: true });
  });

  test("is not guessed when the sources do not carry the chapter's number", () => {
    expect(nextEntry([{ id: "03", source: "Part 13/src" }], "04")).toBeUndefined();
    expect(nextEntry([], "01")).toBeUndefined();
  });
});

describe("a draft checked as final", () => {
  const chapters = [
    { id: "01", source: "a" },
    { id: "02", source: "b", draft: true },
  ];

  test("only the chapters named lose their draft flag", () => {
    expect(asFinal(chapters, { STORIES_FINAL: "02" })[1].draft).toBe(false);
    expect(asFinal(chapters, { STORIES_FINAL: "01" })[1].draft).toBe(true);
    expect(asFinal(chapters, {})).toBe(chapters);
  });

  test("a public deploy refuses it", () => {
    expect(() => asFinal(chapters, { STORIES_FINAL: "02", STORIES_PUBLISH: "1" })).toThrow("not for a public deploy");
  });
});
