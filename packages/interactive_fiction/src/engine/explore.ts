/** Plays every path through a chapter and reports what a reader can and cannot reach. */

import type { Carry } from "../contract.ts";
import { Runtime, VISITS, destinationOf, remaining, type Action, type GameOverRule, type Rendered, type Vars } from "./runtime.ts";
import { exploreCovered, type Proof } from "./cover.ts";
import { ownEnding } from "./discoveries.ts";
import { isDataMap } from "./values.ts";
import type { Story } from "./source.ts";
import { toText } from "./values.ts";

export interface ExploreOptions {
  /**
   * Values tried for each variable bound to an `(input:)`. A variable not listed is tried empty
   * and with every string the story compares it with (`$v is "0812"`): the answers it accepts.
   */
  inputs?: Record<string, string[]>;
  /** Variables set right after startup, as the reader does with a carried code. */
  preset?: Vars;
  /** Variable whose value at a dead end is the chapter's end code. */
  endVar?: string;
  /** Stop after this many distinct (passage, state) pairs. */
  maxStates?: number;
  /** Stop, cut off, once more states than this wait to be played: they are what fills memory. */
  maxWaiting?: number;
  /** The series' Game Over rule, followed as the reader follows it. */
  gameOver?: GameOverRule;
  /** Called with every distinct (passage, state) pair, before it is rendered. */
  onVisit?: (passage: string, vars: Vars) => void;
  /** Ends the exploration at the first page it says yes to, by the passage landed on and the state it was entered with; what the report then lacks says nothing. */
  stopAt?: (passage: string, vars: Vars) => boolean;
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
  /** With a carried code, the codes that let the reader into no passage a wrong one does not. */
  rejected?: string[];
  /** With a carried code, the codes played in full when not all were: the sample. */
  sampled?: string[];
  /** With a carried code, the endings its end codes stand for. */
  ownEndings?: Record<string, number>;
  /** The shortest path to each of {@link ownEndings}. */
  ownEndingPaths?: Record<string, string[]>;
  /**
   * Set when the chapter was too large to explore exactly ({@link exploreCovered}): every other
   * field is then of real states found, not of all there are, and this says what is proved of the rest.
   */
  proof?: Proof;
  /** Codes the previous chapter may give, with no real path found to them, that this one treats like a wrong code. */
  refusedPossible?: string[];
}

/** Where a long exploration keeps what it has done, so one cut short goes on from there. */
export interface ExploreStore {
  read(key: string): unknown;
  write(key: string, value: unknown): void;
}

export interface LongOptions {
  store?: ExploreStore;
  /** Called with a line to show while a long exploration goes on. */
  progress?: (line: string) => void;
}

/**
 * Visit counts past this one are one state to the explorer, so a passage the reader can return to
 * forever is explored a finite number of times; a story telling visits 1 to 4 apart is still told apart.
 */
export const VISITS_EXPLORED = 3;

/** How many states the hooks that stay on one page may leave before the exploration is cut off. */
export const PAGE_STATES = 5000;

/** Each value's fingerprint, kept per value: states share their unchanged values, so a big table is hashed once. */
const fingerprints = new WeakMap<object, string>();

export function fingerprint(v: Vars[string]): string {
  if (typeof v !== "object" || v === null) return JSON.stringify(v);
  let f = fingerprints.get(v);
  if (f === undefined) {
    f = digest(JSON.stringify(v));
    fingerprints.set(v, f);
  }
  return f;
}

/** A state as a short key: a digest of each variable's name and fingerprint, so a million states fit in memory. */
function stateKey(passage: string, vars: Vars): string {
  const parts = Object.keys(vars)
    .sort()
    .map((k) => JSON.stringify(k) + "=" + (k === VISITS ? JSON.stringify(capped(vars[k])) : fingerprint(vars[k])));
  return digest(passage + "\u0000" + parts.join(","));
}

/** Two 53-bit hashes of `text`. */
export function digest(text: string): string {
  return hash53(text, 0).toString(36) + ":" + hash53(text, 0x9e3779b9).toString(36);
}

function hash53(text: string, seed: number): number {
  let h1 = 0xdeadbeef ^ seed;
  let h2 = 0x41c6ce57 ^ seed;
  for (let i = 0; i < text.length; i++) {
    const c = text.charCodeAt(i);
    h1 = Math.imul(h1 ^ c, 2654435761);
    h2 = Math.imul(h2 ^ c, 1597334677);
  }
  h1 = Math.imul(h1 ^ (h1 >>> 16), 2246822507) ^ Math.imul(h2 ^ (h2 >>> 13), 3266489909);
  h2 = Math.imul(h2 ^ (h2 >>> 16), 2246822507) ^ Math.imul(h1 ^ (h1 >>> 13), 3266489909);
  return 4294967296 * (2097151 & h2) + (h1 >>> 0);
}

/** What tells one choice of a page from another: what it says and does, the temp variables it does it with, and the named hooks it goes with. */
function choiceKey(action: Action): string {
  if (action.kind === "link") return JSON.stringify([action.label, action.target, action.hooks]);
  return JSON.stringify([action.label, fingerprint(action.body as never), Object.entries(action.temps).map(([k, v]) => [k, fingerprint(v)]), action.hooks]);
}

function capped(counts: Vars[string]): Vars[string] {
  if (!isDataMap(counts)) return counts;
  const entries = Object.fromEntries(Object.entries(counts.entries).map(([k, n]) => [k, typeof n === "number" ? Math.min(n, VISITS_EXPLORED) : n]));
  return { kind: "datamap", entries };
}

/** A state to change without touching `vars`: the runtime never changes a value in place, only which value a variable holds. */
function clone(vars: Vars): Vars {
  return { ...vars };
}

/** The empty string and every string literal the story compares `$name` with, either way round. */
export function answersFor(story: Story, name: string): string[] {
  const found = new Set<string>([""]);
  const variable = "$" + name;
  const quoted = /(["'])((?:(?!\1).)*)\1/g;
  for (const p of story.passages) {
    for (const m of p.text.matchAll(quoted)) {
      const before = p.text.slice(0, m.index).trimEnd();
      const after = p.text.slice(m.index + m[0].length).trimStart();
      const left = /(\S+)\s+is(?:\s+not)?$/.exec(before);
      const right = /^is(?:\s+not)?\s+(\$[\w]+)/.exec(after);
      if (left?.[1] === variable || right?.[1] === variable) found.add(m[2]);
    }
  }
  return [...found];
}

/** Every combination of input values, as variable assignments. */
export function inputCombos(names: string[], inputs: (name: string) => string[]): Vars[] {
  let combos: Vars[] = [{}];
  for (const name of [...new Set(names)]) {
    const values = inputs(name);
    combos = combos.flatMap((c) => values.map((v) => ({ ...c, [name]: v })));
  }
  return combos;
}

export function explore(story: Story, options: ExploreOptions = {}): ExploreReport {
  const rt = new Runtime(story, { gameOver: options.gameOver });
  const displayed = new Set<string>();
  rt.onDisplay = (name) => displayed.add(name);
  const maxStates = options.maxStates ?? 4_000_000;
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
  /** States left by hooks that stay on their page, over the whole story. */
  let inPage = 0;
  const answers = new Map<string, string[]>();
  const inputValues = (name: string): string[] => {
    const given = options.inputs?.[name];
    if (given) return given;
    if (!answers.has(name)) answers.set(name, answersFor(story, name));
    return answers.get(name)!;
  };

  const enqueue = (passage: string, vars: Vars, path: string[]) => {
    const key = stateKey(passage, vars);
    if (seen.has(key)) return;
    if (seen.size >= maxStates) {
      truncated = true;
      return;
    }
    seen.add(key);
    queue.push({ passage, vars, path });
  };

  /**
   * Every way off a rendered page, nearest first: each of its choices, and, when a `(link:)` hook
   * stays on the page, each choice there is once it has run, with the state it left.
   */
  const leave = (page: Rendered, vars: Vars, path: string[]) => {
    const steps = [{ diverted: page.diverted, vars, actions: page.actions, path }];
    const tried = new Set<string>();
    for (const step of steps) {
      // Choices that only show text: they change nothing for the others, so what follows them is not played again.
      const idle: string[] = [];
      for (const action of step.actions) {
        const here = [...step.path, action.label];
        const branch = clone(step.vars);
        const to = destinationOf(step, action);
        if (to !== undefined || action.kind === "link") {
          enqueue(to!, branch, here);
          continue;
        }
        const out = rt.reveal(branch, action);
        if (out.restart) {
          enqueue(story.start, clone(initial), here);
          continue;
        }
        if (out.goto) {
          enqueue(out.goto, branch, here);
          continue;
        }
        const diverted = out.diverted ?? step.diverted;
        const same = diverted === step.diverted && Object.keys(branch).every((k) => branch[k] === step.vars[k]);
        if (same && !out.actions.length && !out.emptied) {
          idle.push(action.label);
          continue;
        }
        const actions = [...remaining(step.actions.filter((a) => a !== action), out.emptied), ...out.actions];
        const key = `${diverted}\u0000${actions.map(choiceKey).sort().join("\u0000")}\u0000${stateKey("", branch)}`;
        if (tried.has(key)) continue;
        if (tried.size >= PAGE_STATES || inPage >= maxStates) {
          truncated = true;
          continue;
        }
        tried.add(key);
        inPage++;
        steps.push({ diverted, vars: branch, actions, path: here });
      }
      if (idle.length === step.actions.length) {
        deadEnds[page.passage] = (deadEnds[page.passage] ?? 0) + 1;
        deadEndPaths[page.passage] ??= [...step.path, ...idle];
      }
    }
  };

  enqueue(story.start, initial, []);
  for (let head = 0; head < queue.length; head++) {
    if (options.maxWaiting !== undefined && queue.length - head > options.maxWaiting) {
      truncated = true;
      break;
    }
    const { passage, vars, path } = queue[head];
    // Free what has been played; the queue only grows at its end.
    (queue as unknown[])[head] = undefined;
    options.onVisit?.(passage, clone(vars));
    try {
      // Rendering is deterministic: one render gives the page and the state every choice starts from.
      const after = clone(vars);
      const first = rt.visit(after, passage);
      if (options.stopAt?.(first.passage, vars)) break;
      reached.add(first.passage);
      if (first.actions.length === 0) {
        deadEnds[first.passage] = (deadEnds[first.passage] ?? 0) + 1;
        deadEndPaths[first.passage] ??= path;
        if (options.endVar) {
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
      for (const preset of inputCombos(first.inputs, inputValues)) {
        const typed = Object.values(preset).map((v) => `«${toText(v)}»`);
        leave(first, { ...after, ...preset }, [...path, ...typed]);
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
 * So may one in `expected`, the chapter's own list; one listed there that is reached, or that the
 * chapter does not have, is a problem, so the list cannot go stale. In a chapter with a `proof`,
 * what its covering run found and no real path confirmed is a problem too: it cannot be told from
 * a real one.
 */
export function shipProblems(report: ExploreReport, shared: ReadonlySet<string> = new Set(), expected: readonly string[] = []): string[] {
  const problems: string[] = [];
  if (report.truncated) problems.push(`exploration stopped at ${report.states} states: the results are incomplete`);
  for (const [passage, message] of Object.entries(report.errors)) problems.push(`runtime error in [${passage}]: ${message}`);
  for (const passage of report.unreached) if (!shared.has(passage) && !expected.includes(passage)) problems.push(`[${passage}] is unreachable`);
  for (const passage of expected) {
    if (!report.unreached.includes(passage)) problems.push(`[${passage}] is listed as unreached, but it is reached or the chapter does not have it`);
  }
  const ends = Object.values(report.deadEnds).reduce((a, b) => a + b, 0);
  if (!ends) problems.push("no path reaches an ending");
  const coded = Object.values(report.endCodes).reduce((a, b) => a + b, 0);
  // A chapter ends with codes if one was found, or if its covering run gives one that may exist.
  const codes = coded > 0 || (report.proof?.possibleCodes.length ?? 0) > 0;
  if (codes && coded < ends) problems.push(`${ends - coded} of ${ends} ways to a page with nothing to click end without a code`);
  for (const alarm of report.proof?.alarms ?? []) {
    if (alarm.kind === "end without a code" && !codes) continue;
    const what = alarm.kind === "error" ? `meets an error in [${alarm.passage}] (${alarm.message})` : `ends in [${alarm.passage}] without a code`;
    problems.push(
      `the covering run ${what}, and no real path to it was found: it may be one no reader reaches. ` +
        `Its clicks were ${alarm.path.join(" → ") || "none"}: play them, and where a page stops matching is the value that run assumed`,
    );
  }
  return problems;
}

/** The previous chapter's end codes this chapter treats like a wrong one: an accepted code lets the reader reach more. */
export function rejectedCodes(story: Story, carry: Carry, previous: string[], gameOver?: GameOverRule): string[] {
  return rejectedIn(exploreWithCodes(story, carry, previous, { gameOver }), previous);
}

/** The codes a report from {@link exploreWithCodes} shows let in nowhere a wrong one is not. */
export function rejectedIn(report: ExploreReport, previous: string[]): string[] {
  return previous.filter((code) => report.rejected?.includes(code));
}

/**
 * Where an exploration may get to, by a real path or not. A code is let in only past all a wrong
 * code reaches: leaving out what only its covering run reaches would let in a code the chapter refuses.
 */
export function reachOf(report: ExploreReport): Set<string> {
  return new Set([...report.reached, ...(report.proof?.coveredOnly ?? [])]);
}

/**
 * The state a code lets the reader in with: the first one in a passage a wrong code never reaches,
 * `beyond` being those it does. Undefined when the chapter refuses the code. How many passages the
 * code reaches would not tell: a chapter may answer a near miss at more length than plain nonsense.
 */
export function entryOf(story: Story, carry: Carry, code: string, beyond: ReadonlySet<string>, options: Pick<ExploreOptions, "gameOver" | "preset"> = {}): Vars | undefined {
  let entry: Vars | undefined;
  explore(story, {
    ...options,
    maxStates: PROBE_STATES,
    inputs: { [carry.to]: [code] },
    stopAt: (passage, vars) => {
      if (beyond.has(passage)) return false;
      entry = clone(vars);
      return true;
    },
  });
  return entry;
}

/**
 * A chapter explored with the previous chapter's codes, plus a wrong one, as one report.
 *
 * Every code is tried up to where the chapter lets it in ({@link entryOf}), which says whether it is
 * accepted and with what state. With more than {@link EVERY_CODE_UP_TO}
 * codes, only a sample is then played in full: codes chosen until every pair of values the codes
 * carry in (each variable and datamap key of that state) is played together at least once. The
 * code itself and anything that differs with every code (the words it is made of) are not counted.
 * `everyCode` plays them all. Each exploration is run on its own, so memory stays at one's.
 *
 * `possible` are codes the previous chapter may give with no real path found to them: each is only
 * tried for its way in, and the ones refused are listed (`refusedPossible`), not counted as rejected.
 */
export function exploreWithCodes(
  story: Story,
  carry: Carry,
  previous: string[],
  options: Omit<ExploreOptions, "inputs" | "endVar"> & LongOptions & { everyCode?: boolean; possible?: string[] } = {},
): ExploreReport {
  const { everyCode, onVisit, store, progress, possible = [], ...rest } = options;
  const whole = wholeWith(story, { store, progress });
  const run = (code: string, at: string) => whole(`code ${code}`, { ...rest, onVisit, endVar: carry.from, inputs: { [carry.to]: [code] } }, at);
  const wrong = run(WRONG_CODE, "a wrong code");
  const beyond = reachOf(wrong);
  const entries = new Map<string, Vars>();
  for (const code of previous) {
    const entry = entryOf(story, carry, code, beyond, rest);
    if (entry) entries.set(code, entry);
  }
  const accepted = previous.filter((code) => entries.has(code));
  const sample = everyCode || accepted.length <= EVERY_CODE_UP_TO ? accepted : coveringSample(accepted, entries, carry.to);
  const parts = [{ code: WRONG_CODE, report: wrong }, ...sample.map((code, i) => ({ code, report: run(code, `code ${i + 1} of ${sample.length}`) }))];
  const refusedPossible = possible.filter((code) => !entryOf(story, carry, code, beyond, rest));
  return {
    ...mergeReports(parts),
    rejected: previous.filter((code) => !entries.has(code)),
    sampled: sample.length < accepted.length ? sample : undefined,
    ...(refusedPossible.length ? { refusedPossible } : {}),
  };
}

/**
 * States the exact exploration of a chapter in a series may have waiting before it is taken not
 * to fit: each holds its own state and path, so a chapter where most of what is reached is still
 * to be played runs out of memory long before it runs out of states. Held in an object so that a
 * test can make it small.
 */
export const EXACT = { waiting: 500_000 };

/**
 * An exploration that always ends: exactly while that fits, and from the first one cut off, in a
 * covering run and a witness run ({@link exploreCovered}), with the loose leaves chosen once and
 * kept for the explorations that follow. Each is kept in `store` under its `name`, so the same
 * one is not played twice; with `onVisit` every page is wanted, so nothing is read from there and
 * only the real states are played.
 */
function wholeWith(story: Story, { store, progress }: LongOptions): (name: string, options: ExploreOptions, at?: string) => ExploreReport {
  let covering = store?.read("covering") === true;
  const loose = (store?.read("loose") as string[] | undefined) ?? [];
  const took: number[] = [];
  return (name, options, at = name) => {
    const kept = options.onVisit ? undefined : (store?.read(name) as ExploreReport | undefined);
    if (kept) return kept;
    const started = Date.now();
    let said = started;
    let report = covering ? undefined : explore(story, { ...options, maxWaiting: EXACT.waiting });
    if (report?.truncated) {
      covering = true;
      store?.write("covering", true);
      progress?.(`${at}: too large to explore exactly (${report.states} states and more), so it is covered instead`);
      report = undefined;
    }
    report ??= exploreCovered(story, options, {
      loose,
      witnessOnly: Boolean(options.onVisit),
      tick: (states) => {
        if (Date.now() - said < 60_000) return;
        said = Date.now();
        progress?.(`${at}: ${states} states, ${minutes(said - started)} so far`);
      },
    });
    if (covering) store?.write("loose", loose);
    if (!options.onVisit) store?.write(name, report);
    took.push(Date.now() - started);
    const each = took.reduce((a, b) => a + b, 0) / took.length;
    const left = /^code (\d+) of (\d+)$/.exec(at);
    const more = left ? Number(left[2]) - Number(left[1]) : 0;
    progress?.(`${at}: ${report.states} states${report.proof ? `, ${report.proof.covered} covered` : ""} in ${minutes(Date.now() - started)}${more ? `; about ${minutes(each * more)} for the ${more} left` : ""}`);
    return report;
  };
}

function minutes(ms: number): string {
  return ms < 90_000 ? `${Math.round(ms / 1000)} s` : `${Math.round(ms / 60_000)} min`;
}

/** States a code is tried for before the chapter is taken to refuse it. */
export const PROBE_STATES = 5_000;

/** Up to this many codes accepted, every one is played in full. */
export const EVERY_CODE_UP_TO = 8;

/** The leaves of a state, as `path` → value text: every variable and every datamap key inside it. */
function leaves(vars: Vars, skip: string): Map<string, string> {
  const out = new Map<string, string>();
  const walk = (path: string, v: Vars[string]) => {
    if (isDataMap(v)) for (const [k, x] of Object.entries(v.entries)) walk(`${path}'s ${k}`, x);
    else out.set(path, JSON.stringify(v));
  };
  for (const [k, v] of Object.entries(vars)) if (k !== skip && k !== VISITS) walk(k, v);
  return out;
}

/** Codes chosen greedily until every pair of carried-in values that some code has is in one chosen. */
function coveringSample(codes: string[], entries: Map<string, Vars>, carried: string): string[] {
  const states = new Map(codes.map((c) => [c, leaves(entries.get(c)!, carried)]));
  const distinct = new Map<string, Set<string>>();
  for (const s of states.values()) for (const [path, v] of s) (distinct.get(path) ?? distinct.set(path, new Set()).get(path)!).add(v);
  // A leaf the same for all says nothing; one different for every code is the code's own words.
  const told = [...distinct].filter(([, values]) => values.size > 1 && values.size < codes.length).map(([path]) => path).sort();
  const pairsOf = (code: string): Set<string> => {
    const s = states.get(code)!;
    const values = told.map((path) => `${path}=${s.get(path) ?? "-"}`);
    const pairs = new Set<string>(values);
    for (let i = 0; i < values.length; i++) for (let j = i + 1; j < values.length; j++) pairs.add(`${values[i]}&${values[j]}`);
    return pairs;
  };
  const left = new Map(codes.map((c) => [c, pairsOf(c)]));
  const uncovered = new Set([...left.values()].flatMap((p) => [...p]));
  const chosen: string[] = [];
  while (uncovered.size) {
    let best = "";
    let gain = 0;
    for (const [code, pairs] of left) {
      let g = 0;
      for (const p of pairs) if (uncovered.has(p)) g++;
      if (g > gain) [best, gain] = [code, g];
    }
    chosen.push(best);
    for (const p of left.get(best)!) uncovered.delete(p);
    left.delete(best);
  }
  return codes.filter((c) => chosen.includes(c));
}

function mergeReports(parts: { code: string; report: ExploreReport }[]): ExploreReport {
  const reachedAll = new Set(parts.flatMap(({ report }) => report.reached));
  const visited = new Set(parts.flatMap(({ report }) => report.visited));
  const unreached = [...new Set(parts.flatMap(({ report }) => report.unreached))].filter((n) => !reachedAll.has(n)).sort();
  const sum = (pick: (r: ExploreReport) => Record<string, number>, key: (k: string, code: string) => string = (k) => k) => {
    const out: Record<string, number> = {};
    for (const { code, report } of parts) for (const [k, n] of Object.entries(pick(report))) out[key(k, code)] = (out[key(k, code)] ?? 0) + n;
    return out;
  };
  const shortest = (pick: (r: ExploreReport) => Record<string, string[]>, key: (k: string, code: string) => string = (k) => k) => {
    const out: Record<string, string[]> = {};
    for (const { code, report } of parts) {
      for (const [k, p] of Object.entries(pick(report))) {
        const at = key(k, code);
        if (!out[at] || p.length < out[at].length) out[at] = p;
      }
    }
    return out;
  };
  return {
    states: parts.reduce((n, { report }) => n + report.states, 0),
    truncated: parts.some(({ report }) => report.truncated),
    reached: [...reachedAll].sort(),
    visited: [...visited].sort(),
    unreached,
    deadEnds: sum((r) => r.deadEnds),
    endCodes: sum((r) => r.endCodes),
    endPaths: shortest((r) => r.endPaths),
    deadEndPaths: shortest((r) => r.deadEndPaths),
    errors: Object.assign({}, ...parts.map(({ report }) => report.errors)),
    ownEndings: sum((r) => r.endCodes, (c) => ownEnding(c)),
    ownEndingPaths: shortest((r) => r.endPaths, (c) => ownEnding(c)),
    ...mergeProofs(parts.map(({ report }) => report), reachedAll),
  };
}

/** The proofs of several explorations as one: what any of them found real is no longer only possible. */
function mergeProofs(reports: ExploreReport[], reached: ReadonlySet<string>): { proof?: Proof } {
  const proofs = reports.flatMap((r) => (r.proof ? [r.proof] : []));
  if (!proofs.length) return {};
  const real = new Set(reports.flatMap((r) => Object.keys(r.endCodes)));
  const alarms = new Map(proofs.flatMap((p) => p.alarms).map((a) => [`${a.kind}\u0000${a.passage}`, a]));
  return {
    proof: {
      loose: [...new Set(proofs.flatMap((p) => p.loose))].sort(),
      covered: proofs.reduce((n, p) => n + p.covered, 0),
      alarms: [...alarms.values()],
      possibleCodes: [...new Set(proofs.flatMap((p) => p.possibleCodes))].filter((c) => !real.has(c)).sort(),
      coveredOnly: [...new Set(proofs.flatMap((p) => p.coveredOnly))].filter((p) => !reached.has(p)).sort(),
      endsOnly: [...new Set(proofs.flatMap((p) => p.endsOnly))].filter((p) => !reports.some((r) => p in r.deadEnds)).sort(),
    },
  };
}

/** A code no chapter produces: how a chapter treats a wrong code is the baseline for an accepted one. */
export const WRONG_CODE = "NO-ES-UN-CODIGO";

/**
 * Explore a series' chapters in order, the first `count` of them (all by default). A chapter that
 * asks for the previous one's end code is tried with every code that chapter can produce, plus a
 * wrong one, one code at a time. `gameOver` is the series' rule, if it has one. `long` gives each
 * chapter its store and says where progress is shown.
 */
export function exploreSeries(
  stories: Story[],
  carry: Carry | undefined,
  onVisit?: (chapter: number, passage: string, vars: Vars) => void,
  gameOver?: GameOverRule,
  count = stories.length,
  long: { store?: (chapter: number) => ExploreStore; progress?: (chapter: number, line: string) => void } = {},
): ExploreReport[] {
  const reports: ExploreReport[] = [];
  let previous: string[] = [];
  let possible: string[] = [];
  for (const [i, story] of stories.slice(0, count).entries()) {
    const options = { gameOver, onVisit: onVisit && ((p: string, v: Vars) => onVisit(i, p, v)) };
    const kept: LongOptions = { store: long.store?.(i), progress: long.progress && ((line) => long.progress!(i, line)) };
    const report =
      carry && previous.length ? exploreWithCodes(story, carry, previous, { ...options, ...kept, possible }) : wholeWith(story, kept)("from the start", { ...options, endVar: carry?.from });
    reports.push(report);
    previous = Object.keys(report.endCodes);
    possible = report.proof?.possibleCodes ?? [];
  }
  return reports;
}
