/**
 * The road a chapter takes from the author's text to the live site, as a list of stages computed
 * from what was found: what is done, what is left, what is broken, and who moves next. The order
 * is the working order in `.claude/skills/chapter/SKILL.md`.
 */

import type { ChapterEntry } from "./series.ts";

export type Who = "author" | "us";
export type State = "done" | "todo" | "broken" | "not run";

export interface Stage {
  name: string;
  state: State;
  who: Who;
  /** One line each: what was found, or what is missing. */
  detail: string[];
}

/** What a run found out about one chapter. A field left undefined was not looked at. */
export interface Facts {
  /** In `series.json`, or only its folder is in the repository. */
  listed: boolean;
  draft: boolean;
  /** Syntax the reader cannot run, broken links. */
  textProblems: string[];
  /** Scene file, art bible, game layer and credits. */
  webProblems: string[];
  /** Scenes of its scene file; null without one. */
  scenes: string[] | null;
  /** Images of the art bible planned for this chapter and not generated. */
  plannedImages: string[];
  /** The bible's unanswered questions about this chapter's characters and places. */
  questions: string[];
  scenesWithoutWorld: string[];
  scenesWithoutPin: string[];
  /** The quick play: problems, and lines worth reading. */
  quick?: { problems: string[]; notes: string[] };
  /** The whole gate on this version. */
  gate?: boolean;
  /** The commit the gate last passed on in an earlier run, and whether its content, reader included, is what was read now. */
  passedBefore?: { commit: string; same: boolean };
  /** Why the author's clone cannot be published as it is, or the version read is not the published branch's. */
  notPublishable: string[];
  /** The live chapter against this one; undefined when the site was not asked. */
  live?: "same" | "older" | "missing";
}

const found = (problems: string[], ok: string): Pick<Stage, "state" | "detail"> => (problems.length ? { state: "broken", detail: problems } : { state: "done", detail: [ok] });
const left = (missing: string[], ok: string): Pick<Stage, "state" | "detail"> => (missing.length ? { state: "todo", detail: missing } : { state: "done", detail: [ok] });

export function stagesOf(f: Facts): Stage[] {
  const live = f.live === "same";
  const quick = (): Pick<Stage, "state" | "detail"> => {
    if (f.quick) return f.quick.problems.length ? { state: "broken", detail: [...f.quick.problems, ...f.quick.notes] } : { state: "done", detail: f.quick.notes };
    return live ? { state: "done", detail: ["this version is live: the deploy played it"] } : { state: "not run", detail: ["add --quick: the previous chapter's codes, runtime errors, and a first comparison with Harlowe"] };
  };
  const gate = (): Pick<Stage, "state" | "detail"> => {
    if (f.gate !== undefined) return f.gate ? { state: "done", detail: ["build, explore --strict, parity and play pass"] } : { state: "broken", detail: ["the gate stopped: its output is above"] };
    if (f.passedBefore?.same) return { state: "done", detail: [`it passed on ${f.passedBefore.commit}, the same content as this`] };
    if (f.passedBefore && !live) return { state: "not run", detail: [`it passed on ${f.passedBefore.commit}; the chapter or the reader has changed since: run --gate again`] };
    return live ? { state: "done", detail: ["this version is live: the deploy ran it"] } : { state: "not run", detail: ["add --gate once everything above is done (an hour or more)"] };
  };
  const pictures = [...(f.scenes ? [] : ["it has no scene file: the chapter would show as text"]), ...f.plannedImages.map((i) => `image to generate: ${i}`)];
  const rooms = [...f.scenesWithoutWorld.map((s) => `no 3D room: ${s}`), ...f.scenesWithoutPin.map((s) => `not pinned in worlds.lock.json: ${s}`)];
  return [
    { name: "Text the reader can run", who: "us", ...found(f.textProblems, "every macro, operator and link is supported") },
    { name: "Quick play", who: "us", ...quick() },
    { name: "Listed in series.json", who: "us", ...left(f.listed ? [] : ["only its folder is there: add it as a draft in a PR to web/"], "listed") },
    { name: "Pictures", who: "us", ...left(pictures, `${f.scenes?.length} scenes, every image generated`) },
    { name: "Clickable areas, art bible, game layer", who: "us", ...(f.scenes || f.webProblems.length ? found(f.webProblems, "they fit the text") : { state: "todo" as const, detail: ["after the pictures"] }) },
    { name: "Questions for the author", who: "author", ...left(f.questions, "none open") },
    { name: "3D rooms", who: "us", ...(f.scenes ? left(rooms, "every scene has its room, pinned") : { state: "todo" as const, detail: ["after the pictures"] }) },
    { name: "Draft flag off", who: "author", ...left(f.draft ? ["it is marked draft: the site leaves it out"] : [], "final") },
    { name: "Full gate", who: "us", ...gate() },
    { name: "On the published branch", who: "author", ...left(f.notPublishable, "the clone is the published branch, clean and equal to its origin") },
    {
      name: "Live",
      who: "us",
      ...(f.live === undefined
        ? { state: "not run" as const, detail: ["the site was not asked"] }
        : left(f.live === "missing" ? ["not on the site: npm run deploy"] : f.live === "older" ? ["the site shows another version: npm run deploy"] : [], "the site shows this text and these scenes")),
    },
  ];
}

/** The stage to work on now: what is broken first, then the first one not done. */
export function nextStage(stages: Stage[]): Stage | undefined {
  return stages.find((s) => s.state === "broken") ?? stages.find((s) => s.state !== "done");
}

/**
 * The entry a chapter not in `series.json` yet would have, after the last one listed: the same
 * sources with the last chapter's number changed for its own, as a draft. Undefined when the last
 * chapter's paths do not carry its number.
 */
export function nextEntry(chapters: ChapterEntry[], id: string): ChapterEntry | undefined {
  const last = chapters.at(-1);
  if (!last) return undefined;
  const number = new RegExp(`(?<!\\d)0*${Number(last.id)}(?!\\d)`);
  const sources = [last.source].flat();
  const source = sources.map((s) => s.replace(number, String(Number(id))));
  return source.some((s, i) => s !== sources[i]) ? { id, source, draft: true } : undefined;
}
