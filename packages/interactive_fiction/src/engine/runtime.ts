/** Runs passages of a story against a state and renders them to HTML plus the actions they offer. */

import { valueAt } from "./address.ts";
import type { Expr } from "./expr.ts";
import { REPLACE_ONLY } from "./macros.ts";
import { Run, bumpVisit, forks, keysOf, peekValue, readVisits, tracker, withRun, type Working } from "./track.ts";
import { parseMarkup, parseLink, type Node } from "./markup.ts";
import type { Passage, Story } from "./source.ts";
import {
  COLOURS,
  StoryError,
  add,
  bool,
  count,
  dataMap,
  equals,
  isA,
  isDataMap,
  isHook,
  isIn,
  mapKey,
  mapNames,
  naturalCompare,
  num,
  property,
  range,
  replaced,
  searchPattern,
  split,
  subarray,
  subtract,
  toText,
  type DataMap,
  type Value,
  withProperty,
} from "./values.ts";

export type Vars = Record<string, Value>;

/**
 * A clickable thing on the page. `link` navigates; `reveal` runs a `(link:)` hook in place, with
 * the temp variables it could see where it was written and the passage it was shown on.
 */
export type Action = (
  | { kind: "link"; label: string; target: string }
  | { kind: "reveal"; label: string; body: Node[]; temps: Vars; passage: string }
) & {
  /** The named hooks it is written in, when any: emptying one of them takes the choice away. */
  hooks?: string[];
};

export interface Rendered {
  /** The passage actually shown, after any `(goto:)`. */
  passage: string;
  tags: string[];
  html: string;
  actions: Action[];
  /** Variables bound to `(input:)` fields, in page order. */
  inputs: string[];
  /** Passages shown inside it through `(display:)`, in page order. */
  displayed: string[];
  /** Set when the Game Over rule holds on this page: the passage every click on it leads to. */
  diverted?: string;
}

/**
 * A series' Game Over rule: once the number at `variable` is below `below`, a passage still shows
 * in full, and every link on it leads to `passage` without doing what it would have done. It does
 * not apply on `passage` itself, nor where the story does not keep the variable.
 */
export interface GameOverRule {
  /** Where the number is, as the story writes it: `sanity`, or `state's sanity` for a datamap key. */
  variable: string;
  below: number;
  passage: string;
}

export interface RuntimeOptions {
  gameOver?: GameOverRule;
}

/**
 * Where a click on `action` leads from `page`: the Game Over passage on a diverted page (one that
 * rendered below the threshold, or whose `(link:)` hook left it there), else a link's own target. Undefined for a `(link:)` whose hook is to be run with `Runtime.reveal`.
 */
export function destinationOf(page: Pick<Rendered, "diverted">, action: Action): string | undefined {
  return page.diverted ?? (action.kind === "link" ? action.target : undefined);
}

export interface Revealed {
  html: string;
  actions: Action[];
  inputs: string[];
  /** Set when the hook navigated away. */
  goto?: string;
  /** Set when the hook ran `(restart:)`: the story starts over, with nothing kept of its state. */
  restart?: true;
  /** The Game Over passage, when the hook left the number below the threshold: the page's next click leads there. */
  diverted?: string;
  /** Named hooks the hook emptied: whatever the page held in them, choices included, is gone. */
  emptied?: string[];
}

/** The choices of `actions` still on the page once the hooks named in `emptied` are empty. */
export function remaining(actions: Action[], emptied: string[] = []): Action[] {
  return actions.filter((a) => !a.hooks?.some((name) => emptied.includes(name)));
}

class Goto {
  readonly target: string;
  constructor(target: string) {
    this.target = target;
  }
}

class Restart {}

const MAX_GOTOS = 100;

/**
 * The state key holding visit counts, a datamap of passage name → visits. No story
 * variable can have this name, and it travels with the state through saves and undo.
 */
export const VISITS = "#visits";

/** The passages a text displays by name. */
const DISPLAYS = /\(display:\s*(["'])(.*?)\1\s*\)/gi;

/** A text naming the `visits` keyword (or its alias `visit`). */
const READS_VISITS = /(?<![\w$_'])visits?\b/;

/** How often `name` has been visited in `vars`, the visit being rendered included. */
export function visitsOf(vars: Vars, name: string): number {
  const counts = vars[VISITS];
  if (!counts || !isDataMap(counts)) return 0;
  const n = counts.entries[name];
  return typeof n === "number" ? n : 0;
}

const VOID_ELEMENTS = new Set(["area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"]);

/**
 * Temp variables as Harlowe scopes them: a hook, a lambda or a displayed passage reads and sets
 * the ones around it, and the ones it creates end with it.
 */
class Scope {
  readonly own: Vars;
  readonly parent?: Scope;

  constructor(own: Vars = {}, parent?: Scope) {
    this.own = own;
    this.parent = parent;
  }

  get(name: string): Value | undefined {
    return Object.hasOwn(this.own, name) ? this.own[name] : this.parent?.get(name);
  }

  set(name: string, v: Value): void {
    let holder: Scope | undefined = this;
    while (holder && !Object.hasOwn(holder.own, name)) holder = holder.parent;
    (holder ?? this).own[name] = v;
  }

  /** A scope inside this one, starting with `own`. */
  child(own: Vars = {}): Scope {
    return new Scope(own, this);
  }

  /** Every variable visible here, as one record. */
  flat(): Vars {
    return { ...this.parent?.flat(), ...this.own };
  }
}

interface Ctx {
  vars: Vars;
  temps: Scope;
  /** The passage being visited, which `(passage:)` names; not the one a `(display:)` is showing. */
  passage: string;
  /** What `it` stands for: the variable being set, or the item a lambda is looking at. */
  it?: Value;
  actions: Action[];
  inputs: string[];
  displayed: string[];
  collapse: boolean;
  depth: number;
  /** The raw HTML element with a `hidden` attribute being written, shared by the whole page. */
  page: Page;
  /** The named hooks being written, outermost first. */
  hooks: string[];
}

interface Page {
  hidden: { tag: string; depth: number } | null;
  /** The named hooks written so far; the text holds a mark for each until it is done, so a later macro can empty it. */
  named: { name: string; html: string }[];
  emptied: Set<string>;
}

/** Where the named hook `i` goes in the text being written. No story text holds a NUL. */
const hookMark = (i: number) => `\u0000${i}\u0000`;

/** The same context one hook deeper: temp variables first set inside end with it. */
function inside(ctx: Ctx, own: Vars = {}): Ctx {
  return { ...ctx, temps: ctx.temps.child(own) };
}

const RESTART_OUTSIDE_LINK = "(restart:) is supported only inside a (link:) hook the reader clicks.";

function escapeHtml(s: string): string {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

export class Runtime {
  readonly story: Story;
  private readonly byName = new Map<string, Passage>();
  private readonly trees = new Map<string, Node[]>();
  /** Every passage as `(passages:)` gives it, in Harlowe's order. */
  private readonly passageMaps: DataMap[];
  /** Called with every passage shown through `(display:)`. */
  onDisplay?: (name: string) => void;
  private readonly gameOver?: GameOverRule;
  /** Passages whose visits are counted: only those that read `visits`, in their text or in a passage they display by name, so other states stay alike. */
  private readonly counted = new Set<string>();

  constructor(story: Story, options: RuntimeOptions = {}) {
    this.story = story;
    this.gameOver = options.gameOver;
    for (const p of story.passages) {
      this.byName.set(p.name, p);
    }
    for (const p of story.passages) if (this.readsVisits(p.name)) this.counted.add(p.name);
    this.passageMaps = [...story.passages].sort((a, b) => naturalCompare(a.name, b.name)).map(passageMap);
  }

  /** The passages with a special tag, by name, as Harlowe runs them. */
  private tagged(tag: string): Passage[] {
    return this.story.passages.filter((p) => p.tags.includes(tag)).sort((a, b) => naturalCompare(a.name, b.name));
  }

  private readsVisits(name: string, seen = new Set<string>()): boolean {
    const p = this.byName.get(name);
    if (!p || seen.has(name)) return false;
    seen.add(name);
    return READS_VISITS.test(p.text) || [...p.text.matchAll(DISPLAYS)].some((m) => this.readsVisits(m[2], seen));
  }

  passage(name: string): Passage {
    const p = this.byName.get(name);
    if (!p) throw new StoryError(`There is no passage named "${name}".`);
    return p;
  }

  has(name: string): boolean {
    return this.byName.has(name);
  }

  /** The parsed tree of a passage or code hook, cached by its source text. */
  tree(src: string): Node[] {
    let t = this.trees.get(src);
    if (!t) {
      t = parseMarkup(src);
      this.trees.set(src, t);
    }
    return t;
  }

  /** Fresh state: every `startup` passage run once, its output discarded. */
  start(): Vars {
    const vars: Vars = {};
    for (const p of this.tagged("startup")) {
      try {
        this.renderNodes(this.tree(p.text), this.ctx(vars, this.story.start));
      } catch (e) {
        if (e instanceof Restart) throw new StoryError(RESTART_OUTSIDE_LINK);
        throw e;
      }
    }
    return vars;
  }

  private ctx(vars: Vars, passage: string, temps: Vars = {}, hooks: string[] = []): Ctx {
    const page: Page = { hidden: null, named: [], emptied: new Set() };
    return { vars, temps: new Scope(temps), passage, actions: [], inputs: [], displayed: [], collapse: false, depth: 0, page, hooks };
  }

  /** The written text with its named hooks in place, and the choices and fields it still has once some were emptied. */
  private finish(text: string, ctx: Ctx): Pick<Rendered, "html" | "actions" | "inputs"> {
    const place = (s: string): string =>
      s.replace(/\u0000(\d+)\u0000/g, (_, i) => {
        const hook = ctx.page.named[Number(i)];
        return `<tw-hook name="${hook.name}">${place(hook.html)}</tw-hook>`;
      });
    const html = place(text);
    if (!ctx.page.emptied.size) return { html, actions: ctx.actions, inputs: ctx.inputs };
    const actions: Action[] = [];
    const renumbered = html.replace(/ data-action="(\d+)"/g, (_, i) => ` data-action="${actions.push(ctx.actions[Number(i)]) - 1}"`);
    return { html: renumbered, actions, inputs: ctx.inputs.filter((name) => html.includes(` data-bind="${name}"`)) };
  }

  /** Show `name` with `vars` (mutated in place), following `(goto:)`s. */
  visit(vars: Vars, name: string): Rendered {
    let target = name;
    for (let hops = 0; hops < MAX_GOTOS; hops++) {
      const p = this.passage(target);
      this.countVisit(vars, target);
      const ctx = this.ctx(vars, target);
      // Header, passage and footer are one scope, as in Harlowe.
      const around = (tag: string) =>
        this.tagged(tag)
          .map((x) => this.renderNodes(this.tree(x.text), ctx))
          .join("");
      try {
        const page = this.finish(around("header") + this.renderNodes(this.tree(p.text), ctx) + around("footer"), ctx);
        const diverted = this.divertedFrom(vars, target);
        return { passage: target, tags: p.tags, ...page, displayed: ctx.displayed, ...(diverted ? { diverted } : {}) };
      } catch (e) {
        if (e instanceof Goto) {
          target = e.target;
          continue;
        }
        if (e instanceof Restart) throw new StoryError(RESTART_OUTSIDE_LINK);
        throw e;
      }
    }
    throw new StoryError(`More than ${MAX_GOTOS} (goto:) in a row from "${name}".`);
  }

  /** One more visit to `name` in `vars`, when its visits are counted. */
  private countVisit(vars: Vars, name: string): void {
    if (!this.counted.has(name)) return;
    if (tracker()) return bumpVisit(name);
    const counts = vars[VISITS];
    const entries = counts && isDataMap(counts) ? counts.entries : {};
    vars[VISITS] = { kind: "datamap", entries: { ...entries, [name]: visitsOf(vars, name) + 1 } };
  }

  /** The Game Over passage, when the rule holds for `vars` as `passage` left them. */
  private divertedFrom(vars: Vars, passage: string): string | undefined {
    const rule = this.gameOver;
    if (!rule || passage === rule.passage) return undefined;
    const value = valueAt(vars, rule.variable);
    if (typeof value !== "number" || value >= rule.below) return undefined;
    if (!this.has(rule.passage)) throw new StoryError(`${rule.variable} is below ${rule.below} and there is no passage named "${rule.passage}".`);
    return rule.passage;
  }

  /** Run a `(link:)` hook that was clicked. */
  reveal(vars: Vars, action: Extract<Action, { kind: "reveal" }>): Revealed {
    const ctx = this.ctx(vars, action.passage, { ...action.temps }, action.hooks);
    try {
      const shown = this.finish(this.renderNodes(action.body, ctx), ctx);
      const emptied = [...ctx.page.emptied];
      const diverted = this.divertedFrom(vars, action.passage);
      return { ...shown, ...(diverted ? { diverted } : {}), ...(emptied.length ? { emptied } : {}) };
    } catch (e) {
      if (e instanceof Goto) return { html: "", actions: [], inputs: [], goto: e.target };
      if (e instanceof Restart) return { html: "", actions: [], inputs: [], restart: true };
      throw e;
    }
  }

  /**
   * The same actions, in order, with each `(link:)` whose hook would go to another passage from
   * `vars` given as a link there: what a scene needs to place it. `vars` is left as it was, and
   * the hook still has to be run, with `reveal`, when the choice is made.
   */
  asLinks(vars: Vars, actions: Action[]): Action[] {
    return actions.map((action) => {
      if (action.kind === "link") return action;
      try {
        const { goto } = this.reveal({ ...vars }, action);
        return goto === undefined ? action : { kind: "link", label: action.label, target: goto };
      } catch {
        // A hook that fails says so when it is clicked.
        return action;
      }
    });
  }

  // --- rendering -----------------------------------------------------------

  private renderNodes(nodes: Node[], ctx: Ctx): string {
    let out = "";
    // Outcome of the last if/unless/else-if among these siblings, for (else:).
    let last: boolean | undefined;
    for (const node of nodes) {
      if (node.t === "macro" && ["if", "unless", "else", "else-if"].includes(node.name)) {
        let show: boolean;
        if (node.name === "if" || node.name === "unless") {
          const v = bool(this.evalArg(node.args, 0, ctx), node.name);
          show = node.name === "if" ? v : !v;
          last = show;
        } else if (node.name === "else") {
          if (last === undefined) throw new StoryError("(else:) without an (if:) before it.");
          show = !last;
          last = true;
        } else {
          if (last === undefined) throw new StoryError("(else-if:) without an (if:) before it.");
          show = !last && bool(this.evalArg(node.args, 0, ctx), node.name);
          last = last || show;
        }
        if (!node.hook) throw new StoryError(`(${node.name}:) needs a hook [ ] after it.`);
        if (show) out += this.renderNodes(node.hook, inside(ctx));
        continue;
      }
      out += this.renderNode(node, ctx);
    }
    return out;
  }

  private renderNode(node: Node, ctx: Ctx): string {
    switch (node.t) {
      case "text":
        return ctx.collapse ? node.s.replace(/\s+/g, " ") : node.s;
      case "br":
        return ctx.collapse ? " " : "<br>";
      case "html":
        this.trackHidden(node.s, ctx);
        return node.s;
      case "var": {
        let v = node.temp ? ctx.temps.get(node.name) : ctx.vars[node.name];
        if (v === undefined) throw new StoryError(`${node.temp ? "_" : "$"}${node.name} is not set.`);
        for (const key of node.keys ?? []) v = property(v, key);
        return escapeHtml(toText(v));
      }
      case "link":
        return this.linkHtml(ctx, { kind: "link", label: node.label, target: node.target });
      case "style":
        return `<${node.tag}>${this.renderNodes(node.body, ctx)}</${node.tag}>`;
      case "hook": {
        if (!node.name) return this.renderNodes(node.body, inside(ctx));
        const html = this.renderNodes(node.body, { ...inside(ctx), hooks: [...ctx.hooks, node.name] });
        return hookMark(ctx.page.named.push({ name: node.name, html }) - 1);
      }
      case "collapsed": {
        const inner = this.renderNodes(node.body, { ...ctx, collapse: true });
        return inner.replace(/ {2,}/g, " ").trim();
      }
      case "macro":
        return this.renderMacro(node, ctx);
    }
  }

  /** Follow raw HTML into and out of an element with the `hidden` attribute; an element with no content hides nothing. */
  private trackHidden(tag: string, ctx: Ctx): void {
    const m = /^<(\/?)([A-Za-z][\w-]*)/.exec(tag);
    if (!m || tag.endsWith("/>")) return;
    const name = m[2].toLowerCase();
    if (VOID_ELEMENTS.has(name)) return;
    const hidden = ctx.page.hidden;
    if (hidden) {
      if (name === hidden.tag) hidden.depth += m[1] ? -1 : 1;
      if (hidden.depth === 0) ctx.page.hidden = null;
    } else if (!m[1] && /\shidden(?=[\s=>])/i.test(tag.replace(/"[^"]*"|'[^']*'/g, '""'))) ctx.page.hidden = { tag: name, depth: 1 };
  }

  private linkHtml(ctx: Ctx, action: Action): string {
    // A link the page hides is written, as Harlowe writes it, and is not a choice: nobody can click it.
    if (ctx.page.hidden) return `<tw-link>${this.renderLabel(action.label, ctx)}</tw-link>`;
    const i = ctx.actions.push(ctx.hooks.length ? { ...action, hooks: ctx.hooks } : action) - 1;
    return `<tw-link tabindex="0" role="link" data-action="${i}" data-choice="${escapeHtml(action.label)}">${this.renderLabel(action.label, ctx)}</tw-link>`;
  }

  private renderLabel(label: string, ctx: Ctx): string {
    const own = this.ctx({}, ctx.passage);
    return this.finish(this.renderNodes(this.tree(label), own), own).html;
  }

  private renderMacro(node: Extract<Node, { t: "macro" }>, ctx: Ctx): string {
    switch (node.name) {
      case "set":
        for (const a of node.args) this.assign(a, ctx);
        return "";
      case "display": {
        const name = this.text(this.evalArg(node.args, 0, ctx), "display");
        if (ctx.depth > 50) throw new StoryError("(display:) nested too deep.");
        this.onDisplay?.(name);
        ctx.displayed.push(name);
        // Harlowe collapses whitespace in the markup it reads, not in what a (display:) or (print:) produces.
        const body = () => this.renderNodes(this.tree(this.passage(name).text), { ...inside(ctx), collapse: false, depth: ctx.depth + 1 });
        const t = tracker();
        return t && t.run.T.loose.size && !t.run.local ? this.aside(ctx, t, body) : body();
      }
      case "goto":
        throw new Goto(this.text(this.evalArg(node.args, 0, ctx), "goto"));
      case "restart":
        throw new Restart();
      case "print":
        return this.renderValue(this.evalArg(node.args, 0, ctx), { ...ctx, collapse: false });
      case "verbatim-print":
        return escapeHtml(toText(this.evalArg(node.args, 0, ctx))).replace(/\n/g, "<br>");
      case "link-goto": {
        const label = this.text(this.evalArg(node.args, 0, ctx), "link-goto");
        const target = node.args.length > 1 ? this.text(this.evalArg(node.args, 1, ctx), "link-goto") : label;
        return this.linkHtml(ctx, { kind: "link", label, target });
      }
      case "input": {
        const bind = node.args[0];
        if (!bind || bind.k !== "bind" || bind.target.k !== "var") {
          throw new StoryError("(input:) is supported only as (input: bind $variable).");
        }
        const name = bind.target.name;
        ctx.inputs.push(name);
        const current = ctx.vars[name];
        const value = typeof current === "string" ? escapeHtml(current) : "";
        return `<input class="tw-input" type="text" data-bind="${name}" value="${value}" autocomplete="off">`;
      }
      case "link": {
        const label = this.text(this.evalArg(node.args, 0, ctx), "link");
        if (!node.hook) throw new StoryError("(link:) needs a hook [ ] after it.");
        return this.linkHtml(ctx, { kind: "reveal", label, body: node.hook, temps: ctx.temps.flat(), passage: ctx.passage });
      }
      case "for": {
        const [lambda, ...rest] = node.args;
        if (!lambda || lambda.k !== "each") throw new StoryError("(for:) is supported as (for: each _x, ...).");
        if (!node.hook) throw new StoryError("(for:) needs a hook [ ] after it.");
        let out = "";
        for (const item of this.evalList(rest, ctx)) {
          out += this.renderNodes(node.hook, inside(ctx, { [lambda.temp]: item }));
        }
        return out;
      }
      case "replace": {
        const [at] = node.args;
        if (at?.k !== "hookname" || node.args.length > 1 || node.hook?.length !== 0) throw new StoryError(REPLACE_ONLY);
        if (ctx.hooks.includes(at.name)) throw new StoryError(`(replace:) cannot empty ?${at.name} from inside it.`);
        for (const hook of ctx.page.named) if (hook.name === at.name) hook.html = "";
        ctx.page.emptied.add(at.name);
        return "";
      }
      case "text-colour": {
        const colour = this.colour(node.args[0], ctx);
        if (!node.hook) throw new StoryError(`(${node.name}:) needs a hook [ ] after it.`);
        return `<tw-hook style="color:${colour}">${this.renderNodes(node.hook, inside(ctx))}</tw-hook>`;
      }
      default:
        return this.renderValue(this.evalCall(node.name, node.args, ctx), ctx);
    }
  }

  private renderValue(v: Value, ctx: Ctx): string {
    if (isHook(v)) return this.renderNodes(this.tree(v.src), inside(ctx));
    if (typeof v === "string") return this.renderNodes(this.tree(v), ctx);
    return escapeHtml(toText(v));
  }

  private colour(arg: Expr | undefined, ctx: Ctx): string {
    if (!arg) throw new StoryError("(text-colour:) needs a colour.");
    if (arg.k === "ident") {
      const css = COLOURS[arg.name];
      if (!css) throw new StoryError(`Unknown colour "${arg.name}".`);
      return css;
    }
    const v = this.eval(arg, ctx);
    if (typeof v === "string" && /^#[0-9a-f]{3,8}$/i.test(v)) return v;
    if (typeof v === "string" && COLOURS[v.toLowerCase()]) return COLOURS[v.toLowerCase()];
    throw new StoryError(`Unknown colour ${JSON.stringify(v)}.`);
  }

  // --- evaluation ----------------------------------------------------------

  private assign(a: Expr, ctx: Ctx): void {
    if (a.k !== "assign") throw new StoryError("(set:) needs `$variable to value`.");
    const keys: Value[] = [];
    let root = a.target;
    while (root.k === "prop") {
      keys.unshift(this.eval(root.key, ctx));
      root = root.obj;
    }
    if (root.k !== "var" && root.k !== "temp") throw new StoryError("(set:) needs `$variable to value`.");
    const { name } = root;
    const story = root.k === "var";
    const usesIt = mentionsIt(a.e);
    const current = keys.length || usesIt ? (story ? ctx.vars[name] : ctx.temps.get(name)) : undefined;
    const store = (v: Value) => {
      if (story) ctx.vars[name] = v;
      else ctx.temps.set(name, v);
    };
    if (keys.length === 0) {
      store(this.eval(a.e, { ...ctx, it: current }));
      return;
    }
    if (current === undefined) throw new StoryError(`${story ? "$" : "_"}${name} is not set.`);
    store(this.setPath(current, keys, (old) => this.eval(a.e, { ...ctx, it: old }), usesIt));
  }

  /** `container` with the value at `keys` replaced by `make(old value)`, copying each level on the way. */
  private setPath(container: Value, keys: Value[], make: (old: Value | undefined) => Value, needOld = true): Value {
    const [key, ...rest] = keys;
    if (rest.length === 0) {
      let old: Value | undefined;
      if (!needOld) old = undefined;
      else if (isDataMap(container)) old = container.entries[mapKey(key)];
      else {
        try {
          old = property(container, key);
        } catch {
          old = undefined;
        }
      }
      return withProperty(container, key, make(old));
    }
    return withProperty(container, key, this.setPath(property(container, key), rest, make, needOld));
  }

  private evalArg(args: Expr[], i: number, ctx: Ctx): Value {
    const a = args[i];
    if (!a) throw new StoryError("Missing macro argument.");
    return this.eval(a, ctx);
  }

  private text(v: Value, macro: string): string {
    if (typeof v !== "string") throw new StoryError(`(${macro}:) needs a string.`);
    return v;
  }

  /** Arguments with `...spread` flattened. */
  private evalList(args: Expr[], ctx: Ctx): Value[] {
    const out: Value[] = [];
    for (const a of args) {
      if (a.k === "spread") {
        const v = this.eval(a.e, ctx);
        if (Array.isArray(v)) out.push(...v);
        else if (typeof v === "string") out.push(...v);
        else throw new StoryError("Only arrays and strings can be spread with ...");
      } else out.push(this.eval(a, ctx));
    }
    return out;
  }

  private eval(e: Expr, ctx: Ctx): Value {
    switch (e.k) {
      case "lit":
        return e.v;
      case "var": {
        const v = ctx.vars[e.name];
        if (v === undefined) throw new StoryError(`$${e.name} is not set.`);
        return v;
      }
      case "temp": {
        const v = ctx.temps.get(e.name);
        if (v === undefined) throw new StoryError(`_${e.name} is not set.`);
        return v;
      }
      case "it":
        if (ctx.it === undefined) throw new StoryError("`it` used where nothing is being set.");
        return ctx.it;
      case "hook":
        return { kind: "hook", src: e.src };
      case "ident":
        if (e.name === "whitespace") return { kind: "datatype", name: e.name };
        if (e.name === "visits" || e.name === "visit") {
          if (!this.counted.has(ctx.passage)) {
            throw new StoryError(`\`${e.name}\` is read while "${ctx.passage}" is visited, which does not name it, nor does a passage it displays by name: the reader counts visits only to passages that do.`);
          }
          return tracker() ? readVisits(ctx.passage) : visitsOf(ctx.vars, ctx.passage);
        }
        throw new StoryError(`Unknown word "${e.name}".`);
      case "not":
        return !bool(this.eval(e.e, ctx), "not");
      case "neg":
        return -num(this.eval(e.e, ctx), "-");
      case "call":
        return this.evalCall(e.name, e.args, ctx);
      case "bin":
        return this.binary(e, ctx);
      case "prop":
        return property(this.eval(e.obj, ctx), this.eval(e.key, ctx));
      default:
        throw new StoryError(`Unexpected ${e.k} in an expression.`);
    }
  }

  private binary(e: Extract<Expr, { k: "bin" }>, ctx: Ctx): Value {
    if (e.op === "and") return bool(this.eval(e.l, ctx), "and") && bool(this.eval(e.r, ctx), "and");
    if (e.op === "or") return bool(this.eval(e.l, ctx), "or") || bool(this.eval(e.r, ctx), "or");
    // `$v is a datamap` is how a story asks whether $v was set yet: a story variable never set is Harlowe's 0 there.
    const unset = (e.op === "is a" || e.op === "is not a") && e.l.k === "var" && ctx.vars[e.l.name] === undefined;
    const l = unset ? 0 : this.eval(e.l, ctx);
    const r = this.eval(e.r, ctx);
    switch (e.op) {
      case "is":
        return equals(l, r);
      case "is not":
        return !equals(l, r);
      case "is a":
        return isA(l, toText(r));
      case "is not a":
        return !isA(l, toText(r));
      case "is in":
        return isIn(l, r);
      case "contains":
        return isIn(r, l);
      case "<":
        return num(l, "<") < num(r, "<");
      case ">":
        return num(l, ">") > num(r, ">");
      case "<=":
        return num(l, "<=") <= num(r, "<=");
      case ">=":
        return num(l, ">=") >= num(r, ">=");
      case "+":
        return add(l, r);
      case "-":
        return subtract(l, r);
      case "*":
        return num(l, "*") * num(r, "*");
      case "/":
        return num(l, "/") / num(r, "/");
      case "%":
        return num(l, "%") % num(r, "%");
    }
    throw new StoryError(`Unknown operator "${e.op}".`);
  }

  private evalCall(name: string, args: Expr[], ctx: Ctx): Value {
    switch (name) {
      case "a":
        return this.evalList(args, ctx);
      case "str":
        return this.evalList(args, ctx).map(toText).join("");
      case "dm":
        return dataMap(this.evalList(args, ctx));
      case "num": {
        const text = this.text(this.evalArg(args, 0, ctx), name);
        if (Number.isNaN(Number(text))) throw new StoryError(`(num:) cannot turn "${text}" into a number.`);
        return Number(text);
      }
      case "uppercase":
        return this.text(this.evalArg(args, 0, ctx), name).toUpperCase();
      case "cond": {
        for (let i = 0; i + 1 < args.length; i += 2) {
          if (bool(this.eval(args[i], ctx), "cond")) return this.eval(args[i + 1], ctx);
        }
        if (args.length % 2 === 1) return this.eval(args[args.length - 1], ctx);
        throw new StoryError("(cond:) found no true condition and has no default.");
      }
      case "find": {
        const [lambda, ...rest] = args;
        if (!lambda || lambda.k !== "where") throw new StoryError("(find:) is supported as (find: _x where …, ...).");
        return this.evalList(rest, ctx).filter((item) => this.matches(lambda, item, ctx, name));
      }
      case "folded": {
        const [lambda, ...rest] = args;
        if (!lambda || lambda.k !== "fold") throw new StoryError("(folded:) is supported as (folded: _item making _total via …, first, ...).");
        const [first, ...others] = this.evalList(rest, ctx);
        if (first === undefined) throw new StoryError("(folded:) needs at least one value.");
        let total = first;
        for (const item of others) {
          const each = { ...inside(ctx, { [lambda.temp]: item }), it: item };
          if (lambda.where && !bool(this.eval(lambda.where, each), name)) continue;
          total = this.eval(lambda.via, inside(each, { [lambda.making]: total }));
        }
        return total;
      }
      case "min":
      case "max": {
        const numbers = this.evalList(args, ctx).map((v) => num(v, name));
        if (!numbers.length) throw new StoryError(`(${name}:) needs at least one number.`);
        return name === "min" ? Math.min(...numbers) : Math.max(...numbers);
      }
      case "range": {
        const [a, b] = this.exactly(2, name, args, ctx);
        return range(num(a, name), num(b, name));
      }
      case "subarray": {
        const [items, a, b] = this.exactly(3, name, args, ctx);
        if (!Array.isArray(items)) throw new StoryError("(subarray:) needs an array, then two positions.");
        return subarray(items, num(a, name), num(b, name));
      }
      case "split": {
        const [separator, text] = this.exactly(2, name, args, ctx);
        return split(searchPattern(separator, name), this.text(text, name));
      }
      case "joined": {
        const strings = this.evalList(args, ctx);
        if (!strings.length || !strings.every((s) => typeof s === "string")) {
          throw new StoryError("(joined:) needs strings: what goes between, then what it joins.");
        }
        return strings.slice(1).join(strings[0]);
      }
      case "str-replaced": {
        const values = this.evalList(args, ctx);
        const limit = typeof values[0] === "number" ? (values.shift() as number) : Infinity;
        if (values.length !== 3) throw new StoryError("(str-replaced:) needs what to find, its replacement and the string.");
        return replaced(searchPattern(values[0], name), this.text(values[1], name), this.text(values[2], name), limit);
      }
      case "count": {
        const ranged = this.looseCount(args, ctx);
        if (ranged !== undefined) return ranged;
        const [container, ...sought] = this.evalList(args, ctx);
        if (container === undefined || !sought.length) throw new StoryError("(count:) needs an array or a string, then what to count in it.");
        return count(container, sought);
      }
      case "dm-names":
        return mapNames(this.map(args, name, ctx));
      case "dm-values": {
        const map = this.map(args, name, ctx);
        return mapNames(map).map((k) => map.entries[k]);
      }
      case "passages": {
        const [lambda] = args;
        if (!lambda) return this.passageMaps;
        if (args.length > 1 || lambda.k !== "where") throw new StoryError("(passages:) is supported alone or as (passages: where …).");
        return this.passageMaps.filter((p) => this.matches(lambda, p, ctx, name));
      }
      case "passage":
        return passageMap(this.passage(args.length ? this.text(this.evalArg(args, 0, ctx), name) : ctx.passage));
    }
    throw new StoryError(`(${name}:) is not supported.`);
  }

  /**
   * A shown passage that reads loose leaves, tried on its own with every value they can hold. When
   * every value leaves the same state, temp variables and choices, what it read only changed its
   * text: the page goes on once, not once per value. Otherwise it is shown as part of the page.
   */
  private aside(ctx: Ctx, t: { run: Run; w: Working }, body: () => string): string {
    const { run, w } = t;
    const where = `${ctx.displayed.length}\u0000${ctx.displayed.at(-1)}\u0000${JSON.stringify([...run.choices])}`;
    const known = w.asides?.get(where);
    if (known && !known.alike) return body();
    const base = new Map(run.choices);
    const once = (): string => {
      const local = new Run(run.T, [], base, run.used);
      local.local = true;
      return withRun(local, w, body);
    };
    if (known) {
      for (const k of known.read) run.touched.add(k);
      return once();
    }
    const scopes: Scope[] = [];
    for (let s: Scope | undefined = ctx.temps; s; s = s.parent) scopes.push(s);
    const snap = {
      vars: { ...w.vars },
      written: [...w.written],
      temps: scopes.map((s) => ({ ...s.own })),
      actions: ctx.actions.length,
      inputs: ctx.inputs.length,
      displayed: ctx.displayed.length,
      named: ctx.page.named.map((h) => h.html),
      emptied: [...ctx.page.emptied],
      hidden: ctx.page.hidden ? { ...ctx.page.hidden } : null,
    };
    const restore = () => {
      for (const k of Object.keys(w.vars)) delete w.vars[k];
      Object.assign(w.vars, snap.vars);
      w.written.clear();
      for (const k of snap.written) w.written.add(k);
      scopes.forEach((s, i) => {
        for (const k of Object.keys(s.own)) delete s.own[k];
        Object.assign(s.own, snap.temps[i]);
      });
      ctx.actions.length = snap.actions;
      ctx.inputs.length = snap.inputs;
      ctx.displayed.length = snap.displayed;
      ctx.page.named.length = snap.named.length;
      ctx.page.named.forEach((h, i) => (h.html = snap.named[i]));
      ctx.page.emptied.clear();
      for (const k of snap.emptied) ctx.page.emptied.add(k);
      ctx.page.hidden = snap.hidden ? { ...snap.hidden } : null;
    };
    /** All the passage did but its text, as one string. */
    const effects = (threw: unknown): string => {
      const parts: unknown[] = [];
      for (const k of new Set([...Object.keys(w.vars), ...Object.keys(snap.vars)])) if (w.vars[k] !== snap.vars[k]) parts.push([k, w.vars[k] === undefined ? null : peekValue(w.vars[k])]);
      parts.push([...w.written].sort());
      scopes.forEach((s, i) => {
        for (const k of Object.keys(s.own)) if (s.own[k] !== snap.temps[i][k]) parts.push([i, k, peekValue(s.own[k])]);
      });
      for (const a of ctx.actions.slice(snap.actions)) {
        parts.push(a.kind === "link" ? [a.label, a.target, a.hooks] : [a.label, bodyId(a.body), Object.entries(a.temps).map(([k, v]) => [k, peekValue(v)]), a.hooks]);
      }
      parts.push(ctx.inputs.slice(snap.inputs), ctx.page.named.slice(snap.named.length).map((h) => h.name), ctx.page.named.slice(0, snap.named.length).map((h) => h.html === ""), [...ctx.page.emptied].sort(), ctx.page.hidden);
      if (threw !== undefined) parts.push(threw instanceof Goto ? ["goto", threw.target] : threw instanceof Restart ? "restart" : ["error", (threw as Error).message]);
      return JSON.stringify(parts);
    };
    let first: string | undefined;
    let alike = true;
    let tries = 0;
    let html = "";
    let threw: unknown;
    const read = new Set<string>();
    forks(run.T, base, (local) => {
      if (!alike) return;
      local.local = true;
      if (tries++) restore();
      threw = undefined;
      try {
        html = withRun(local, w, body);
      } catch (e) {
        threw = e;
      }
      const did = effects(threw);
      if (first === undefined) first = did;
      else if (did !== first) alike = false;
      for (const k of local.choices.keys()) if (!base.has(k)) read.add(k);
      for (const k of local.touched) read.add(k);
    }, run.used);
    w.asides?.set(where, { alike, read: [...read] });
    for (const k of read) run.touched.add(k);
    // Tried once only: it read nothing loose, and what it did stands.
    if (tries === 1) {
      if (threw !== undefined) throw threw;
      return html;
    }
    restore();
    return alike ? once() : body();
  }

  /**
   * `(count: (dm-values: map), ...)` over a map with loose keys: every count the map could give, as one
   * choice, so the keys are not each chosen in turn. Undefined when that is not what is asked.
   */
  private looseCount(args: Expr[], ctx: Ctx): number | undefined {
    const t = tracker();
    const [first, ...rest] = args;
    if (!t || !first || first.k !== "call" || first.name !== "dm-values" || first.args.length !== 1 || first.args[0].k === "spread") return undefined;
    const keys = keysOf(this.eval(first.args[0], ctx));
    if (!keys) return undefined;
    const T = t.run.T;
    if (!keys.some((k) => k.prov !== null && T.loose.has(k.prov) && !t.run.choices.has(k.prov))) return undefined;
    const sought = this.evalList(rest, ctx);
    const hits = (v: Value) => sought.filter((x) => equals(v, x)).length;
    let lo = 0;
    let hi = 0;
    for (const k of keys) {
      if (k.prov !== null && T.loose.has(k.prov)) {
        t.run.touched.add(k.prov);
        const options = t.run.choices.has(k.prov) ? [t.run.choose(k.prov)] : (T.dom.get(k.prov)?.values ?? []);
        const each = options.map(hits);
        lo += Math.min(...each);
        hi += Math.max(...each);
      } else {
        if (typeof k.raw === "object") return undefined;
        const n = hits(k.raw);
        lo += n;
        hi += n;
      }
    }
    return lo + t.run.pick(hi - lo + 1);
  }

  /** Whether `item` passes a `where` lambda: `it` is the item, and so is the lambda's temp variable when it names one. */
  private matches(lambda: Extract<Expr, { k: "where" }>, item: Value, ctx: Ctx, macro: string): boolean {
    const each = { ...inside(ctx, lambda.temp ? { [lambda.temp]: item } : {}), it: item };
    return bool(this.eval(lambda.cond, each), macro);
  }

  /** The values of a macro that takes exactly `count` of them. */
  private exactly(count: number, macro: string, args: Expr[], ctx: Ctx): Value[] {
    const values = this.evalList(args, ctx);
    if (values.length !== count) throw new StoryError(`(${macro}:) needs ${count} values, got ${values.length}.`);
    return values;
  }

  private map(args: Expr[], macro: string, ctx: Ctx): DataMap {
    const [map] = this.exactly(1, macro, args, ctx);
    if (!isDataMap(map)) throw new StoryError(`(${macro}:) needs a datamap.`);
    return map;
  }
}

/** A passage as `(passage:)` and `(passages:)` give it. */
function passageMap(p: Passage): DataMap {
  return { kind: "datamap", entries: { name: p.name, source: p.text, tags: [...p.tags] } };
}

/** Every link target a passage could show, read from its source without running it. */
export function staticLinkTargets(text: string): string[] {
  const targets: string[] = [];
  for (const m of text.matchAll(/\[\[(.*?)\]\]/g)) targets.push(parseLink(m[1]).target);
  for (const m of text.matchAll(/\((?:goto|go-to|display):\s*"([^"]+)"\s*\)/gi)) targets.push(m[1]);
  for (const m of text.matchAll(/\(link-goto:\s*(?:"[^"]*"\s*,\s*)?"([^"]+)"\s*\)/g)) targets.push(m[1]);
  return targets;
}

const itCache = new WeakMap<object, boolean>();
/** Whether an expression names `it` anywhere. */
function mentionsIt(e: unknown): boolean {
  if (typeof e !== "object" || e === null) return false;
  const known = itCache.get(e);
  if (known !== undefined) return known;
  let found = (e as { k?: string }).k === "it";
  if (!found) for (const v of Object.values(e)) if (typeof v === "object" && v !== null && mentionsIt(v)) { found = true; break; }
  itCache.set(e, found);
  return found;
}

const bodyIds = new WeakMap<object, number>();
let nextBodyId = 1;
function bodyId(body: object): number {
  let id = bodyIds.get(body);
  if (!id) bodyIds.set(body, (id = nextBodyId++));
  return id;
}
