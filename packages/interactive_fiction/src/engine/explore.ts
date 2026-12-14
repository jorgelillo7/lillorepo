/** Plays every path through a chapter and reports what a reader can and cannot reach. */

import type { Carry } from "../contract.ts";
import { Runtime, VISITS, destinationOf, type Action, type GameOverRule, type Rendered, type Vars } from "./runtime.ts";
import { isDataMap } from "./values.ts";
import type { Story } from "./source.ts";
import { toText } from "./values.ts";

export interface ExploreOptions {
  /** Values tried for each variable bound to an `(input:)`. */
  inputs?: Record<string, string[]>;
  /** Variables set right after startup, as the reader does with a carried code. */
  preset?: Vars;
  /** Variable whose value at a dead end is the chapter's end code. */
  endVar?: string;
  /** Stop after this many distinct (passage, state) pairs. */
  maxStates?: number;
  /** The series' Game Over rule, followed as the reader follows it. */
  gameOver?: GameOverRule;
  /** Called with every distinct (passage, state) pair, before it is rendered. */
  onVisit?: (passage: string, vars: Vars) => void;
}

export interface ExploreReport {
  states: number;
  truncated: boolean;
  /** Passages reached, including those only shown through (display:). */
  reached: string[];
  /** Passages a reader lands on (not counting ones only displayed inside others). */
  visited: string[];
  unreached: string[];
  /** Passages with nothing to click, with how often they were reached. */
  deadEnds: Record<string, number>;
  /** End code → number of distinct end states producing it. */
  endCodes: Record<string, number>;
  /** End code → the shortest list of clicks (link labels, input values) that reaches it. */
  endPaths: Record<string, string[]>;
  /** Dead-end passage → the shortest list of clicks that reaches it. */
  deadEndPaths: Record<string, string[]>;
  /** Runtime errors, by passage. */
  errors: Record<string, string>;
}

/**
 * Visit counts past this one are one state to the explorer, so a passage the reader can return to
 * forever is explored a finite number of times; a story telling visits 1 to 4 apart is still told apart.
 */
export const VISITS_EXPLORED = 3;

function stable(vars: Vars): string {
  return JSON.stringify(
    Object.keys(vars)
      .sort()
      .map((k) => [k, k === VISITS ? capped(vars[k]) : vars[k]]),
  );
}

function capped(counts: Vars[string]): Vars[string] {
  if (!isDataMap(counts)) return counts;
  const entries = Object.fromEntries(Object.entries(counts.entries).map(([k, n]) => [k, typeof n === "number" ? Math.min(n, VISITS_EXPLORED) : n]));
  return { kind: "datamap", entries };
}

function clone(vars: Vars): Vars {
  return structuredClone(vars);
}

/** Every combination of input values, as variable assignments. */
function inputCombos(names: string[], inputs: Record<string, string[]>): Vars[] {
  let combos: Vars[] = [{}];
  for (const name of [...new Set(names)]) {
    const values = inputs[name] ?? [""];
    combos = combos.flatMap((c) => values.map((v) => ({ ...c, [name]: v })));
  }
  return combos;
}

export function explore(story: Story, options: ExploreOptions = {}): ExploreReport {
  const rt = new Runtime(story, { gameOver: options.gameOver });
  const displayed = new Set<string>();
  rt.onDisplay = (name) => displayed.add(name);
  const maxStates = options.maxStates ?? 200_000;
  const initial = { ...rt.start(), ...(options.preset ?? {}) };
  const seen = new Set<string>();
  const queue: { passage: string; vars: Vars; path: string[] }[] = [];
  const reached = new Set<string>();
  const deadEnds: Record<string, number> = {};
  const endCodes: Record<string, number> = {};
  const endPaths: Record<string, string[]> = {};
  const deadEndPaths: Record<string, string[]> = {};
  const errors: Record<string, string> = {};
  let truncated = false;

  const enqueue = (passage: string, vars: Vars, path: string[]) => {
    const key = passage + "\u0000" + stable(vars);
    if (seen.has(key)) return;
    if (seen.size >= maxStates) {
      truncated = true;
      return;
    }
    seen.add(key);
    queue.push({ passage, vars, path });
  };

  // Follow one action from a rendered page; a `(link:)` that reveals more links recurses.
  const follow = (page: Pick<Rendered, "diverted">, vars: Vars, action: Action, path: string[]) => {
    const here = [...path, action.label];
    const to = destinationOf(page, action);
    if (to !== undefined || action.kind === "link") {
      enqueue(to!, vars, here);
      return;
    }
    const out = rt.reveal(vars, action);
    if (out.restart) {
      enqueue(story.start, clone(initial), here);
      return;
    }
    if (out.goto) {
      enqueue(out.goto, vars, here);
      return;
    }
    if (out.actions.length === 0) return;
    for (let i = 0; i < out.actions.length; i++) {
      // Replay the reveal on a fresh copy so siblings do not share mutations.
      const branch = clone(vars);
      const again = rt.reveal(branch, action);
      follow(again.diverted ? again : page, branch, again.actions[i], here);
    }
  };

  enqueue(story.start, initial, []);
  while (queue.length) {
    const { passage, vars, path } = queue.shift()!;
    options.onVisit?.(passage, clone(vars));
    try {
      const first = rt.visit(clone(vars), passage);
      reached.add(first.passage);
      if (first.actions.length === 0) {
        deadEnds[first.passage] = (deadEnds[first.passage] ?? 0) + 1;
        deadEndPaths[first.passage] ??= path;
        if (options.endVar) {
          const after = clone(vars);
          rt.visit(after, passage);
          const code = after[options.endVar];
          if (code !== undefined && toText(code) !== "") {
            const c = toText(code);
            endCodes[c] = (endCodes[c] ?? 0) + 1;
            // Breadth-first, so the first path to a code is a shortest one.
            endPaths[c] ??= path;
          }
        }
        continue;
      }
      for (const preset of inputCombos(first.inputs, options.inputs ?? {})) {
        for (let i = 0; i < first.actions.length; i++) {
          // Re-render on a fresh copy per action: rendering mutates state.
          const branch = clone(vars);
          const page = rt.visit(branch, passage);
          Object.assign(branch, preset);
          const typed = Object.values(preset).map((v) => `«${toText(v)}»`);
          follow(page, branch, page.actions[i], [...path, ...typed]);
        }
      }
    } catch (e) {
      errors[passage] = (e as Error).message;
    }
  }

  const all = story.passages
    .filter((p) => !["startup", "header", "footer"].some((tag) => p.tags.includes(tag)))
    .map((p) => p.name);
  const reachedAll = new Set([...reached, ...displayed]);
  return {
    states: seen.size,
    truncated,
    reached: [...reachedAll].sort(),
    visited: [...reached].sort(),
    unreached: all.filter((n) => !reachedAll.has(n)).sort(),
    deadEnds,
    endCodes,
    endPaths,
    deadEndPaths,
    errors,
  };
}

/**
 * For each chapter, the passages another chapter of the series also has, name and text alike:
 * code the author keeps in one place and compiles into several chapters.
 */
export function sharedPassages(stories: Story[]): Set<string>[] {
  const chapters = new Map<string, Set<number>>();
  stories.forEach((story, i) => {
    for (const p of story.passages) {
      const key = `${p.name}\u0000${p.text}`;
      chapters.set(key, (chapters.get(key) ?? new Set()).add(i));
    }
  });
  return stories.map((story) => new Set(story.passages.filter((p) => chapters.get(`${p.name}\u0000${p.text}`)!.size > 1).map((p) => p.name)));
}

/**
 * What must be fixed before a chapter ships, empty when it may: an exploration cut short, a runtime
 * error, a passage nobody can reach, no ending at all, or — in a chapter that ends with codes — a
 * page with nothing to click and no code, which a reader sees as a path not written yet. A passage
 * in `shared` may go unreached: it is another chapter's code too, and this one need not use it.
 */
export function shipProblems(report: ExploreReport, shared: ReadonlySet<string> = new Set()): string[] {
  const problems: string[] = [];
  if (report.truncated) problems.push(`exploration stopped at ${report.states} states: the results are incomplete`);
  for (const [passage, message] of Object.entries(report.errors)) problems.push(`runtime error in [${passage}]: ${message}`);
  for (const passage of report.unreached) if (!shared.has(passage)) problems.push(`[${passage}] is unreachable`);
  const ends = Object.values(report.deadEnds).reduce((a, b) => a + b, 0);
  if (!ends) problems.push("no path reaches an ending");
  const coded = Object.values(report.endCodes).reduce((a, b) => a + b, 0);
  if (coded && coded < ends) problems.push(`${ends - coded} of ${ends} ways to a page with nothing to click end without a code`);
  return problems;
}

/** The previous chapter's end codes this chapter treats like a wrong one: an accepted code lets the reader reach more. */
export function rejectedCodes(story: Story, carry: Carry, previous: string[], gameOver?: GameOverRule): string[] {
  const reach = (code: string) => explore(story, { endVar: carry.from, inputs: { [carry.to]: [code] }, gameOver }).reached.length;
  const wrong = reach(WRONG_CODE);
  return previous.filter((code) => reach(code) <= wrong);
}

/** A code no chapter produces: how a chapter treats a wrong code is the baseline for an accepted one. */
export const WRONG_CODE = "NO-ES-UN-CODIGO";

/**
 * Explore a series' chapters in order. A chapter that asks for the previous
 * one's end code is tried with every code that chapter can produce, plus a
 * wrong one. `gameOver` is the series' rule, if it has one.
 */
export function exploreSeries(
  stories: Story[],
  carry: Carry | undefined,
  onVisit?: (chapter: number, passage: string, vars: Vars) => void,
  gameOver?: GameOverRule,
): ExploreReport[] {
  const reports: ExploreReport[] = [];
  let previous: string[] = [];
  for (const [i, story] of stories.entries()) {
    const inputs = carry && previous.length ? { [carry.to]: [...previous, WRONG_CODE] } : {};
    const report = explore(story, { endVar: carry?.from, inputs, gameOver, onVisit: onVisit && ((p, v) => onVisit(i, p, v)) });
    reports.push(report);
    previous = Object.keys(report.endCodes);
  }
  return reports;
}
