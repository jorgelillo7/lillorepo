/**
 * A chapter too large to explore state by state, explored in two runs that say together what the
 * exact exploration says alone.
 *
 * Some leaves of the state (a variable, or one key of a datamap) are left out of the state key:
 * the loose ones. The covering run answers every read of a loose leaf with each value that leaf
 * ever holds, so it plays every state a reader can be in, and some no reader can. What it never
 * finds does not exist: an error page, a page with nothing to click and no code. What it does
 * find may not exist either, so it proves absence only. The witness run plays real states only,
 * a few for each key, and so gives what does exist, each with the clicks that lead to it.
 *
 * Which leaves are loose changes how long the runs take and how much the covering run overstates,
 * never whether it covers; they are chosen by measuring ({@link chooseLoose}).
 */

import { Runtime, VISITS, destinationOf, remaining, type Action, type Rendered, type Vars } from "./runtime.ts";
import { PAGE_STATES, VISITS_EXPLORED, answersFor, digest, fingerprint, inputCombos, type ExploreOptions, type ExploreReport } from "./explore.ts";
import { isDataMap, toText, type Value } from "./values.ts";
import type { Story } from "./source.ts";
import { SEP, addToDomain, at, beginFrame, forks, newTracking, peek, peekValue, provenance, provenanceOf, sanitize, trackVars, withRun, type Run, type Tracking, type Working } from "./track.ts";

/** Something the covering run found that must not be there. */
export interface Alarm {
  kind: "error" | "end without a code";
  passage: string;
  message: string;
  /** The clicks that led to it in the run that found it. */
  path: string[];
}

/** What the covering run adds to a report made of real states. */
export interface Proof {
  /** The leaves left out of the state key, as the story writes them (`$map's key`). */
  loose: string[];
  /** States of the covering run. */
  covered: number;
  /** What the covering run found and no real state confirmed. */
  alarms: Alarm[];
  /** End codes the covering run gives and no real path was found for. */
  possibleCodes: string[];
  /** Passages the covering run reaches and no real path was found for. */
  coveredOnly: string[];
  /** Passages the covering run ends in, with a code or without, and no real path was found ending there. */
  endsOnly: string[];
}

/** States the covering run may reach before it is cut off. */
const COVER_STATES = 400_000;
/** States the witness run may reach. */
const WITNESS_STATES = 1_500_000;
/**
 * Clicks to a state before a run is cut off. Each state holds the clicks that lead to it, so a
 * chapter that can go on counting fills memory with them long before it reaches a limit of states.
 */
const PATH_CLICKS = 2_000;
/** How many real states the witness run plays for each key, tried in turn until nothing is left to find. */
const WITNESSES = [1, 4, 16];
/** States a measuring run plays before the leaves are chosen. */
const MEASURED = 60_000;
/**
 * What a click did from a page, by the values the page was shown with that it read: asked again
 * with the same ones from a page that is the same, it does the same.
 */
type Memo = Map<string, { on: [string, string][]; idle: boolean }[]>;

/** A leaf read by more than this share of the pages is not worth leaving out: each read multiplies the page. */
const READ_OFTEN = 0.35;
/** Values a loose leaf may hold before the covering run gives up: a counter with no end would never stop adding one. */
const LEAF_VALUES = 100;

type Mode = "cover" | "witness" | "measure";

interface Played extends ExploreReport {
  alarms: Alarm[];
  renders: number;
}

interface PlayOptions {
  maxStates: number;
  /** Witness run: how many states that differ only in loose leaves are played. */
  witnesses?: number;
  onState?: (passage: string, vars: Vars) => void;
  /** Called now and then with the states reached so far. */
  tick?: (states: number) => void;
}

const NONE: ReadonlyMap<string, Value> = new Map();
const NO_PATHS: ReadonlySet<string> = new Set();

/** Every path that has a loose path under it: a datamap there is keyed key by key. */
function prefixesOf(loose: ReadonlySet<string>): Set<string> {
  const out = new Set<string>();
  for (const p of loose) {
    const parts = p.split(SEP);
    for (let i = 1; i < parts.length; i++) out.add(parts.slice(0, i).join(SEP));
  }
  return out;
}

const masked = new WeakMap<object, { at: string; print: string }>();

/** A value's fingerprint without its loose leaves. */
function maskedPrint(v: Value, path: string, loose: ReadonlySet<string>, prefixes: ReadonlySet<string>): string {
  if (loose.has(path)) return "?";
  if (!prefixes.has(path) || !isDataMap(v)) return fingerprint(v);
  const known = masked.get(v);
  if (known && known.at === path) return known.print;
  const parts = Object.keys(v.entries).map((k) => JSON.stringify(k) + "=" + maskedPrint(v.entries[k], path + SEP + k, loose, prefixes));
  const print = digest(parts.join(","));
  masked.set(v, { at: path, print });
  return print;
}

function cappedVisits(counts: Value, loose: ReadonlySet<string>): Value {
  if (!isDataMap(counts)) return counts;
  const entries: Record<string, Value> = {};
  for (const [k, n] of Object.entries(counts.entries)) if (!loose.has(VISITS + SEP + k)) entries[k] = typeof n === "number" ? Math.min(n, VISITS_EXPLORED) : n;
  return { kind: "datamap", entries };
}

/** A state as a short key that leaves the loose leaves out; with none loose, the exact explorer's key. */
function stateKey(passage: string, vars: Vars, loose: ReadonlySet<string>, prefixes: ReadonlySet<string>): string {
  const parts = Object.keys(vars)
    .sort()
    .map((k) => JSON.stringify(k) + "=" + (k === VISITS ? JSON.stringify(cappedVisits(vars[k], loose)) : maskedPrint(vars[k], k, loose, prefixes)));
  return digest(passage + "\u0000" + parts.join(","));
}

/** As the exact explorer's, over temp variables that may be read through a handle: two that look alike and are read differently are two choices. */
function choiceKey(action: Action): string {
  if (action.kind === "link") return JSON.stringify([action.label, action.target, action.hooks]);
  return JSON.stringify([action.label, fingerprint(action.body as never), Object.entries(action.temps).map(([k, v]) => [k, JSON.stringify(peekValue(v)), provenanceOf(v)]), action.hooks]);
}

function play(story: Story, options: ExploreOptions, mode: Mode, T: Tracking, more: PlayOptions): Played {
  const rt = new Runtime(story, { gameOver: options.gameOver });
  const displayed = new Set<string>();
  rt.onDisplay = (name) => displayed.add(name);
  const { maxStates } = more;
  const tracked = mode !== "witness";
  const cover = mode === "cover";
  // A measuring run reads real values only: it follows the reads to count them.
  const runT: Tracking = cover ? T : { ...T, loose: new Set() };
  const loose = T.loose;
  const prefixes = prefixesOf(loose);
  const domains = cover ? [...loose].filter((p) => !p.startsWith(VISITS + SEP)) : [];
  const initial = { ...rt.start(), ...(options.preset ?? {}) };
  const seen = new Set<string>();
  const witnesses = mode === "witness" ? (more.witnesses ?? 1) : 1;
  const perKey = new Map<string, number>();
  const queue: { passage: string; vars: Vars; path: string[]; at?: number; reads?: Set<string> }[] = [];
  const reached = new Set<string>();
  const deadEnds: Record<string, number> = {};
  const endCodes: Record<string, number> = {};
  const endPaths: Record<string, string[]> = {};
  const deadEndPaths: Record<string, string[]> = {};
  const errors: Record<string, string> = {};
  const alarms = new Map<string, Alarm>();
  let truncated = false;
  /** A loose leaf holds more values than can be covered: the run stops there. */
  let overflow = false;
  let inPage = 0;
  let renders = 0;
  let frames = 0;
  let frameReads = new Set<string>();
  const answers = new Map<string, string[]>();
  const inputValues = (name: string): string[] => options.inputs?.[name] ?? answers.get(name) ?? answers.set(name, answersFor(story, name)).get(name)!;
  const pageStates = PAGE_STATES * (cover ? 20 : 1);

  const alarm = (kind: Alarm["kind"], passage: string, message: string, path: string[]) => {
    const key = kind + "\u0000" + passage;
    if (!alarms.has(key)) alarms.set(key, { kind, passage, message, path });
  };
  const failed = (passage: string, e: unknown, path: string[]) => {
    errors[passage] = (e as Error).message;
    alarm("error", passage, (e as Error).message, path);
  };

  const enqueue = (passage: string, vars: Vars, path: string[]) => {
    for (const p of domains) {
      const v = at(vars, p);
      if (v === undefined) continue;
      addToDomain(T, p, v);
      if (T.dom.get(p)!.values.length > LEAF_VALUES) overflow = truncated = true;
    }
    if (overflow) return;
    let key = stateKey(passage, vars, loose, prefixes);
    if (witnesses > 1) {
      // The first state of a key goes by the key; the next ones by their exact key as well.
      const n = perKey.get(key) ?? 0;
      if (n >= witnesses) return;
      const exact = key + "\u0002" + stateKey(passage, vars, NO_PATHS, NO_PATHS);
      if (seen.has(exact)) return;
      if (seen.size < maxStates) perKey.set(key, n + 1);
      if (n) key = exact;
      else seen.add(exact);
    }
    if (seen.has(key)) return;
    if (seen.size >= maxStates || path.length > PATH_CLICKS) {
      truncated = true;
      return;
    }
    seen.add(key);
    queue.push({ passage, vars, path });
  };

  /** `fn` once on the plain runtime, or once for every combination of the loose values it reads. */
  const each = (base: ReadonlyMap<string, Value>, fn: (run: Run | undefined) => void, used?: Set<string>) => {
    if (!tracked) return fn(undefined);
    forks(
      runT,
      base,
      (run) => {
        try {
          fn(run);
        } finally {
          for (const k of run.choices.keys()) frameReads.add(k);
          for (const k of run.touched) frameReads.add(k);
        }
      },
      used,
    );
  };
  const inRun = <R>(run: Run | undefined, w: Working, fn: (vars: Vars) => R): R => (run ? withRun(run, w, () => fn(trackVars(w))) : fn(w.vars));
  const plain = (run: Run | undefined, w: Working): Vars => (run ? withRun(run, w, () => sanitize(w)) : w.vars);
  const copy = (w: Working): Working => ({ vars: { ...w.vars }, written: new Set(w.written) });

  /**
   * Every way off a rendered page, as the exact explorer leaves it. `choices` are the loose values
   * the page was shown with: its clicks go on with the same ones, each played for every value of
   * what else it reads.
   *
   * A covering run shows one page many ways, and most of its clicks read few of the values that
   * tell those ways apart. `memo` holds what each click of the page as first shown did, under
   * `sig`: all that the page holds, and where each value in it is read from. A click is not played
   * again from a page with the same `sig` and the same values for what the click read of them.
   */
  const leave = (page: Rendered, w0: Working, path0: string[], choices0: ReadonlyMap<string, Value>, memo?: Memo, sig?: string) => {
    const steps = [{ diverted: page.diverted, w: w0, actions: page.actions, path: path0, choices: choices0 }];
    const tried = new Set<string>();
    for (const step of steps) {
      const idle: string[] = [];
      for (const [index, action] of step.actions.entries()) {
        const here = [...step.path, action.label];
        const to = destinationOf(step, action);
        const slot = `${sig}\u0000${index}`;
        const known = memo && step === steps[0] ? (memo.get(slot) ?? memo.set(slot, []).get(slot)!) : undefined;
        const hit = known?.find((k) => k.on.every(([p, print]) => JSON.stringify(step.choices.get(p)) === print));
        if (hit) {
          if (hit.idle) idle.push(action.label);
          continue;
        }
        const used = new Set<string>();
        const remember = (isIdle: boolean) => known?.push({ on: [...used].filter((p) => step.choices.has(p)).map((p) => [p, JSON.stringify(step.choices.get(p))]), idle: isIdle });
        if (to !== undefined || action.kind === "link") {
          each(step.choices, (run) => enqueue(to!, plain(run, copy(step.w)), here), used);
          remember(false);
          continue;
        }
        // Whether it only shows text for some value of what it reads: enough for the page to be a possible dead end.
        let anyIdle = false;
        let stays = false;
        each(step.choices, (run) => {
          const b = copy(step.w);
          let out;
          renders++;
          try {
            out = inRun(run, b, (vars) => rt.reveal(vars, action));
          } catch (e) {
            // A real page that fails is given up, as the exact explorer gives it up; a covered one goes on with its other values.
            if (!tracked) throw e;
            failed(page.passage, e, here);
            return;
          }
          if (out.restart || out.goto) {
            if (out.restart) enqueue(story.start, { ...initial }, here);
            else enqueue(out.goto!, plain(run, b), here);
            return;
          }
          const diverted = out.diverted ?? step.diverted;
          const same = diverted === step.diverted && Object.keys(b.vars).every((k) => b.vars[k] === step.w.vars[k]) && (!run || run.choices.size === step.choices.size);
          if (same && !out.actions.length && !out.emptied) {
            anyIdle = true;
            return;
          }
          stays = true;
          const choices = run ? run.choices : NONE;
          const actions = [...remaining(step.actions.filter((a) => a !== action), out.emptied), ...out.actions];
          const state = stateKey("", run ? peek(b) : b.vars, NO_PATHS, NO_PATHS);
          const chosen = [...choices].map(([k, v]) => k + "=" + JSON.stringify(v)).sort().join(",");
          // What tells two states of the page apart: what they hold, where it is read from, and the values given so far.
          const key = `${diverted}\u0000${actions.map(choiceKey).sort().join("\u0000")}\u0000${state}\u0000${run ? provenance(b) : ""}\u0000${chosen}`;
          if (tried.has(key)) return;
          if (tried.size >= pageStates || inPage >= maxStates * (cover ? 20 : 1)) {
            truncated = true;
            return;
          }
          tried.add(key);
          inPage++;
          steps.push({ diverted, w: b, actions, path: here, choices });
        }, used);
        // A click that changes the page is played from each state it leaves, so it is not remembered.
        if (!stays) remember(anyIdle);
        if (anyIdle) idle.push(action.label);
      }
      if (idle.length === step.actions.length) {
        deadEnds[page.passage] = (deadEnds[page.passage] ?? 0) + 1;
        deadEndPaths[page.passage] ??= [...step.path, ...idle];
        if (options.endVar) alarm("end without a code", page.passage, "every choice only shows text, and there is no code", step.path);
      }
    }
  };

  const frame = (head: number) => {
    const item = queue[head];
    const { passage, vars, path } = item;
    if (cover) {
      // Kept, to be played again if a leaf it read turns out to hold more values.
      item.at = T.clock;
      item.reads = frameReads = new Set();
    } else (queue as unknown[])[head] = undefined;
    if (++frames % 2000 === 0) more.tick?.(seen.size);
    more.onState?.(passage, vars);
    if (mode === "witness") options.onVisit?.(passage, { ...vars });
    beginFrame();
    const memo: Memo = new Map();
    const asides: Working["asides"] = new Map();
    each(NONE, (run) => {
      const w: Working = { vars: { ...vars }, written: new Set(), asides };
      let first: Rendered;
      renders++;
      try {
        first = inRun(run, w, (v) => rt.visit(v, passage));
      } catch (e) {
        return failed(passage, e, path);
      }
      reached.add(first.passage);
      try {
        if (first.actions.length === 0) {
          deadEnds[first.passage] = (deadEnds[first.passage] ?? 0) + 1;
          deadEndPaths[first.passage] ??= path;
          if (!options.endVar) return;
          const code = plain(run, w)[options.endVar];
          if (code !== undefined && toText(code) !== "") {
            const c = toText(code);
            endCodes[c] = (endCodes[c] ?? 0) + 1;
            endPaths[c] ??= path;
          } else alarm("end without a code", first.passage, "nothing to click and no code", path);
          return;
        }
        // With something typed in, the page is not the one first shown.
        const sig =
          run && !first.inputs.length
            ? [first.passage, first.diverted, ...first.actions.map(choiceKey), stateKey("", peek(w), NO_PATHS, NO_PATHS), provenance(w)].join("\u0000")
            : undefined;
        for (const preset of inputCombos(first.inputs, inputValues)) {
          const typed = Object.values(preset).map((v) => `«${toText(v)}»`);
          const typedIn: Working = { vars: { ...w.vars, ...preset }, written: new Set([...w.written, ...Object.keys(preset)]) };
          leave(first, typedIn, [...path, ...typed], run ? run.choices : NONE, sig === undefined ? undefined : memo, sig);
        }
      } catch (e) {
        failed(passage, e, path);
      }
    });
  };

  enqueue(story.start, initial, []);
  let head = 0;
  for (;;) {
    for (; head < queue.length && !overflow; head++) frame(head);
    if (!cover || truncated) break;
    // A page that read a loose leaf before all its values were known is played again with all of them.
    let again = 0;
    for (let i = 0; i < head; i++) {
      const item = queue[i];
      if (overflow) break;
      for (const p of item.reads!) {
        if ((T.grewAt.get(p) ?? 0) > item.at!) {
          again++;
          frame(i);
          break;
        }
      }
    }
    if (!again && head >= queue.length) break;
  }

  const all = story.passages.filter((p) => !["startup", "header", "footer"].some((tag) => p.tags.includes(tag))).map((p) => p.name);
  const reachedAll = new Set([...reached, ...displayed]);
  return {
    states: seen.size - (witnesses > 1 ? perKey.size : 0),
    truncated,
    reached: [...reachedAll].sort(),
    visited: [...reached].sort(),
    unreached: all.filter((n) => !reachedAll.has(n)).sort(),
    deadEnds,
    endCodes,
    endPaths,
    deadEndPaths,
    errors,
    alarms: [...alarms.values()],
    renders,
  };
}

function hash32(text: string, seed: number): number {
  let h = 0x811c9dc5 ^ seed;
  for (let i = 0; i < text.length; i++) h = Math.imul(h ^ text.charCodeAt(i), 16777619);
  return (h ^ (h >>> 13)) >>> 0;
}

const flats = new WeakMap<object, [string, string][]>();

/** A value's leaves as [path under it, value text], kept per datamap: states share the ones they did not change. */
function flat(v: Value, visits: boolean): [string, string][] {
  if (!isDataMap(v) || !Object.keys(v.entries).length) return [["", JSON.stringify(v)]];
  if (visits) return Object.entries(v.entries).map(([k, n]) => [SEP + k, String(typeof n === "number" ? Math.min(n, VISITS_EXPLORED) : n)]);
  let f = flats.get(v);
  if (!f) {
    f = Object.entries(v.entries).flatMap(([k, x]) => flat(x, false).map(([p, text]) => [SEP + k + p, text] as [string, string]));
    flats.set(v, f);
  }
  return f;
}

/**
 * The leaves to leave out of the key, starting from `start`: the chapter is played up to
 * {@link MEASURED} states with those already chosen, and while that is not all of it, the leaves
 * whose absence merges most of the states seen are added, among those few pages read.
 */
export function chooseLoose(story: Story, options: ExploreOptions, start: readonly string[] = []): string[] {
  const loose = new Set(start);
  for (;;) {
    const T = newTracking(loose, VISITS_EXPLORED + 1);
    T.reads = new Map();
    // One state in `every` is sampled, each leaf's value as two 32-bit hashes in a column of its own.
    const every = Math.max(1, Math.floor(MEASURED / 20_000));
    const size = Math.ceil(MEASURED / every) + 1;
    const columns = new Map<string, { a: Uint32Array; b: Uint32Array }>();
    const firsts = new Map<string, { a: number; b: number; from: number }>();
    const passages: number[] = [];
    let n = 0;
    let states = 0;
    const r = play(story, options, "measure", T, {
      maxStates: MEASURED,
      onState: (passage, vars) => {
        if (states++ % every) return;
        passages.push(hash32(passage, 1));
        for (const [name, v] of Object.entries(vars)) {
          for (const [rest, text] of flat(v, name === VISITS)) {
            const path = name + rest;
            const a = hash32(path + "=" + text, 7) | 1;
            const b = hash32(path + "=" + text, 99);
            const first = firsts.get(path);
            if (!first) {
              firsts.set(path, { a, b, from: n });
              continue;
            }
            let c = columns.get(path);
            if (!c) {
              // A leaf gets a column only once it is seen to vary.
              if (first.a === a && first.b === b) continue;
              columns.set(path, (c = { a: new Uint32Array(size), b: new Uint32Array(size) }));
              c.a.fill(first.a, first.from, n);
              c.b.fill(first.b, first.from, n);
            }
            c.a[n] = a;
            c.b[n] = b;
          }
        }
        n++;
      },
    });
    if (!r.truncated) return [...loose];
    const rate = (p: string) => (T.reads!.get(p) ?? 0) / Math.max(1, r.renders);
    // Not the end code's variable, and not a leaf with more values than a covering run takes: a counter, mostly.
    const few = (p: string) => new Set(columns.get(p)!.a.subarray(0, n)).size <= LEAF_VALUES;
    const names = [...columns.keys()].filter((p) => !loose.has(p));
    const fit = new Set(keepEnd(names, options).filter(few));
    // A sampled state is the sum of its columns, so a state without one leaf is a subtraction away.
    const sumA = new Uint32Array(n);
    const sumB = new Uint32Array(n);
    for (const p of names) {
      const c = columns.get(p)!;
      for (let i = 0; i < n; i++) {
        sumA[i] = (sumA[i] + c.a[i]) >>> 0;
        sumB[i] = (sumB[i] + c.b[i]) >>> 0;
      }
    }
    for (let i = 0; i < n; i++) sumA[i] = (sumA[i] + passages[i]) >>> 0;
    const distinct = (without?: string): number => {
      const c = without ? columns.get(without)! : undefined;
      const keys = new Set<number>();
      for (let i = 0; i < n; i++) keys.add((((sumA[i] - (c ? c.a[i] : 0)) >>> 0) % 2097152) * 4294967296 + ((sumB[i] - (c ? c.b[i] : 0)) >>> 0));
      return keys.size;
    };
    const chosen: string[] = [];
    let now = distinct();
    for (let pick = 0; pick < 8; pick++) {
      let best = "";
      let fewest = now;
      for (const p of names) {
        if (chosen.includes(p) || !fit.has(p) || rate(p) > READ_OFTEN) continue;
        const count = distinct(p);
        if (count < fewest) [best, fewest] = [p, count];
      }
      // After the first, a leaf must merge a tenth of the states to be worth its reads.
      if (!best || now / fewest < (pick ? 1.1 : 1.01)) break;
      chosen.push(best);
      const c = columns.get(best)!;
      for (let i = 0; i < n; i++) {
        sumA[i] = (sumA[i] - c.a[i]) >>> 0;
        sumB[i] = (sumB[i] - c.b[i]) >>> 0;
      }
      now = fewest;
    }
    if (!chosen.length) return [...loose];
    for (const p of chosen) loose.add(p);
  }
}

/** A leaf's path as the story writes it. */
function written(path: string): string {
  const [name, ...keys] = path.split(SEP);
  return name === VISITS ? `visits of ${keys.join("'s ")}` : ["$" + name, ...keys].join("'s ");
}

/** The end code is read at each ending as it is: its variable stays in the key. */
function keepEnd(loose: string[], options: ExploreOptions): string[] {
  return loose.filter((path) => path.split(SEP)[0] !== options.endVar);
}

/**
 * What the covering run gives by itself, with no real state beside it. A real path can find what
 * the covering run missed, so a check of the covering run reads this and not the report.
 */
export function coverAlone(story: Story, options: ExploreOptions, loose: string[]): { truncated: boolean; reached: string[]; codes: string[]; ends: string[]; alarms: Alarm[] } {
  const cover = play(story, options, "cover", newTracking(keepEnd(loose, options), VISITS_EXPLORED + 1), { maxStates: COVER_STATES });
  return { truncated: cover.truncated, reached: cover.reached, codes: Object.keys(cover.endCodes), ends: Object.keys(cover.deadEnds), alarms: cover.alarms };
}

export interface CoverOptions {
  /** The leaves to start from, and where the ones used are left: a chapter's are chosen once and kept for its other codes. */
  loose?: string[];
  /** Leaves to use as they are, none chosen. */
  fixed?: string[];
  /** Only real states, a few for each key: what a caller that wants the pages, not the proof, asks for. */
  witnessOnly?: boolean;
  tick?: (states: number) => void;
}

/**
 * The report of {@link explore} for a chapter it cannot finish: every field is of real states, from
 * the witness run, and `proof` says what the covering run adds. `truncated` is whether the
 * covering run was cut off, which leaves nothing proved.
 */
export function exploreCovered(story: Story, options: ExploreOptions = {}, more: CoverOptions = {}): ExploreReport {
  const loose = keepEnd(more.fixed ?? chooseLoose(story, options, more.loose), options);
  if (more.loose) more.loose.splice(0, more.loose.length, ...loose);
  const tracking = () => newTracking(loose, VISITS_EXPLORED + 1);
  const cover = more.witnessOnly ? undefined : play(story, options, "cover", tracking(), { maxStates: COVER_STATES, tick: more.tick });
  const confirmed = (w: Played) => (a: Alarm) => w.alarms.some((b) => b.kind === a.kind && b.passage === a.passage);
  let witness!: Played;
  for (const witnesses of more.witnessOnly ? [WITNESSES[1]] : WITNESSES) {
    witness = play(story, options, "witness", tracking(), { maxStates: WITNESS_STATES, witnesses, tick: more.tick });
    // More real states are only worth it to confirm what a whole covering run found.
    if (!cover || cover.truncated || (cover.reached.every((p) => witness.reached.includes(p)) && cover.alarms.every(confirmed(witness)))) break;
  }
  const { alarms: _alarms, renders: _renders, ...report } = witness;
  // A few real states for each key are never all of the chapter.
  if (!cover) return { ...report, truncated: true };
  return {
    ...report,
    truncated: cover.truncated,
    proof: {
      loose: loose.map(written).sort(),
      covered: cover.states,
      alarms: cover.alarms.filter((a) => !confirmed(witness)(a)),
      possibleCodes: Object.keys(cover.endCodes).filter((c) => !(c in witness.endCodes)).sort(),
      coveredOnly: cover.reached.filter((p) => !witness.reached.includes(p)),
      endsOnly: Object.keys(cover.deadEnds).filter((p) => !(p in witness.deadEnds)).sort(),
    },
  };
}
