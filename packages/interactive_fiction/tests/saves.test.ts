// @vitest-environment happy-dom
import { readFileSync } from "node:fs";
import { beforeEach, describe, expect, test } from "vitest";
import { advance, finish, isStale, outcomeOf, undo, withCarriedCode, withNewVariables } from "../src/app/progression.ts";
import { lastPlayed, load, loadCodes, loadFound, store } from "../src/app/save.ts";
import { Runtime } from "../src/engine/runtime.ts";
import { parseTwee } from "../src/engine/source.ts";

/**
 * What the 2D reader left in the browser after the fixture series was played in it: chapter 1 to
 * its ending "KEY", chapter 2 one choice in. Captured from that reader, not written by hand.
 */
const saved2d = JSON.parse(readFileSync("tests/fixtures/saves-2d.json", "utf8")) as Record<string, string>;
const chapter = (file: string) => new Runtime(parseTwee(readFileSync(`tests/fixtures/stories/demo/${file}`, "utf8")));
const carry = { from: "code", to: "previous" };

describe("a game saved by the 2D reader, opened by the 3D one", () => {
  beforeEach(() => {
    localStorage.clear();
    for (const [key, value] of Object.entries(saved2d)) localStorage.setItem(key, value);
  });

  test("a game saved by the 2D reader resumes at its passage, with its undo steps", () => {
    const rt = chapter("02.twee");
    const saved = load("demo", "02")!;
    expect(saved.passage).toBe("Check");
    expect(isStale(saved, new Set(rt.story.passages.map((p) => p.name)), "another-version")).toBe(false);
    const progress = withNewVariables(saved, rt.start());
    const vars = structuredClone(progress.vars);
    const page = rt.visit(vars, progress.passage);
    // The code typed in the 2D reader is still in the state the passage renders from.
    expect(page.actions.map((a) => a.label)).toEqual(["Knock", "Listen first"]);
    const back = undo(progress)!;
    expect(back.passage).toBe("Start");
    expect(back.vars.previous).toBe("KEY");
    expect(undo(back)).toBeNull();

    const finished = load("demo", "01")!;
    expect([finished.passage, finished.finished, finished.code]).toEqual(["Door", true, "KEY"]);
    expect(finished.undo.map((u) => u.choice)).toEqual(["Take the key", "Pick it up"]);
  });

  test("the 2D reader's codes, discoveries and last chapter are read as they are", () => {
    expect(loadCodes("demo")).toEqual({ "01": "KEY" });
    expect(lastPlayed()).toEqual({ series: "demo", chapter: "02" });
    expect(loadFound("demo")).toEqual({
      "01": { endings: ["KEY"], passages: ["Start", "Key", "Door"] },
      "02": { endings: [], passages: ["Start", "Check"] },
    });
  });

  test("a move adds a step to the 2D reader's history instead of replacing it", () => {
    const rt = chapter("02.twee");
    let progress = withCarriedCode(withNewVariables(load("demo", "02")!, rt.start()), carry, loadCodes("demo")["01"]);
    const vars = structuredClone(progress.vars);
    const page = rt.visit(vars, progress.passage);
    progress = advance(progress, (page.actions[0] as { target: string }).target, vars, page.actions[0].label);
    const after = structuredClone(progress.vars);
    progress = finish(progress, outcomeOf(rt.visit(after, progress.passage), after, carry));
    store("demo", "02", progress);

    const again = load("demo", "02")!;
    expect(again.undo.map((u) => [u.passage, u.choice])).toEqual([
      ["Start", "Go on"],
      ["Check", "Knock"],
    ]);
    expect([again.passage, again.finished, again.code]).toEqual(["Shut", true, "STAY"]);
    // The keys are the 2D reader's own: nothing was written anywhere else.
    expect(Object.keys(localStorage).sort()).toEqual(Object.keys(saved2d).sort());
  });
});
