/**
 * The reader: the engine runs the passages, and each passage's scene is shown
 * as its 3D room — a world whose hotspots sit where the build cast them — with
 * the text as subtitles, a paragraph at a time. Touching something in the room
 * moves the view towards it and lists its choices. Where 3D cannot run, the
 * scene is its still picture and every choice is a link in the text.
 */

import "./styles/game.css";
import { chapterFile, LIBRARY_FILE, PREVIEW_ROOMS, worldsFile, type BakedRoom, type ChapterData, type SeriesEntry, type Served } from "../contract.ts";
import { conditionOf, documentFor, inventoryOf, isSting, titleLook, type Ambience, type ConditionState } from "../engine/game.ts";
import { Runtime, destinationOf, remaining, type Action, type Vars } from "../engine/runtime.ts";
import { hotspotsFor, type Scene, type SceneFile, type ShownHotspot } from "../engine/scenes.ts";
import { applyVolume, door, heartbeat, setAmbience, step, sting, unlock } from "./audio.ts";
import { legibleColours } from "./contrast.ts";
import { announce, armed, arriveAt, fetchJson, reducedMotion, setStoryCss, shortTitle, showStatus, titleLength } from "./dom.ts";
import { openStatus, statusButton } from "./hud.ts";
import { segment, tidyBreaks } from "./pacing.ts";
import { chapterLabel, chapterName, make, openAchievements, openChapters, openCredits, openPath, openSettings, openSheet } from "./panels.ts";
import { picture, upgradeImages } from "./picture.ts";
import { advance, endingOf, finish, freshStart, isStale, outcomeOf, undo, withCarriedCode, withNewVariables, type Outcome, type Progress, type Snapshot } from "./progression.ts";
import type { LoadedRoom, Placed, Room3d } from "./room3d.ts";
import { figureShown, isSlow, roomFile, roomsToKeep, routeOf, showingFor, stageHotspots, type Connection, type Showing } from "./rooms.ts";
import { clear, lastPlayed, load, loadCodes, loadFound, recordFound, store, storeCode, storeLastPlayed } from "./save.ts";
import { applySettings, settings, updateSettings } from "./settings.ts";

const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
const stage = $<HTMLElement>("stage");
const canvas = $<HTMLCanvasElement>("world");
const flat = $<HTMLElement>("flat");
const spots = $<HTMLElement>("spots");
const subs = $<HTMLElement>("subs");
const subsText = $<HTMLElement>("subs-text");
const subsNext = $<HTMLButtonElement>("subs-next");
const subsClose = $<HTMLButtonElement>("subs-close");
const subsEnd = $<HTMLElement>("subs-end");
const reopen = $<HTMLButtonElement>("reopen");
const prompt = $<HTMLElement>("prompt");
const hint = $<HTMLElement>("hint");
const bar = $<HTMLElement>("bar");
const veil = $<HTMLElement>("veil");
const title = $<HTMLElement>("title");

interface Chapter {
  id: string;
  data: ChapterData;
  rt: Runtime;
  scenes: SceneFile;
}

/** The series being played and what was fetched of it. */
let series: SeriesEntry;
let served: Served = { worlds: {}, rooms: {} };
const chapters = new Map<string, Promise<Chapter>>();

/** A chapter's built data, fetched once. */
function loadChapter(id: string): Promise<Chapter> {
  let p = chapters.get(id);
  if (!p) {
    p = fetchJson<ChapterData>(`stories/${chapterFile(series.id, id)}`).then((data) => ({ id, data, rt: new Runtime(data, { gameOver: series.game.gameOver }), scenes: data.scenes ?? { scenes: {}, passages: {} } }));
    p.catch(() => chapters.delete(id));
    chapters.set(id, p);
  }
  return p;
}

// --- the room, or its picture ------------------------------------------------

const device = { webgl2: hasWebgl2(), fellBack: false };
document.documentElement.dataset.webgl2 = String(device.webgl2);

/** Asked of a canvas that is never shown, so the stage's own can still take the renderer's context. */
function hasWebgl2(): boolean {
  try {
    return !!document.createElement("canvas").getContext("webgl2");
  } catch {
    return false;
  }
}

const NO_ROOM: BakedRoom = { anchors: {}, figures: [] };
const effectsOn = () => settings().effects && !reducedMotion();
/** The room file whose download the title's line and the fade's line show, if any. */
let awaited: string | null = null;
const progress3d = new Map<string, number | null>();
const loadingLine = $<HTMLElement>("title-loading");
const loadingBar = $<HTMLProgressElement>("title-loading-bar");

function showProgress(): void {
  const done = awaited === null ? 1 : (progress3d.get(awaited) ?? null);
  loadingLine.hidden = awaited === null || done === 1;
  stage.classList.toggle("loading-unknown", done === null);
  if (done === null) {
    loadingBar.removeAttribute("value");
    $("title-loading-percent").textContent = "";
    return;
  }
  stage.style.setProperty("--loaded", String(done));
  loadingBar.value = done;
  $("title-loading-percent").textContent = `${Math.round(done * 100)} %`;
}

let room3d: Promise<Room3d | null> | null = null;
/** The renderer if a room has ever been asked for, else nothing: telling it something must never be what fetches it. */
const started = (): Promise<Room3d | null> => room3d ?? Promise.resolve(null);
/** The renderer, fetched the first time a room is to be shown; null where it cannot start, and never fetched without WebGL2. */
function renderer(): Promise<Room3d | null> {
  if (!device.webgl2) return Promise.resolve(null);
  room3d ??= import("./room3d.ts")
    .then(({ createRoom3d }) =>
      createRoom3d({
        canvas,
        stage,
        moves: effectsOn,
        ignoresDrag: (target) => !!target.closest("button, a, input, .subs, .prompt, .title, dialog"),
        onDrag: () => (hint.hidden = true),
        onLost: () => void fallBack("El dispositivo ha dejado de mostrar el 3D: la historia sigue con imágenes. Recarga la página para volver a intentarlo."),
        onProgress: (file, done) => {
          progress3d.set(file, done);
          moved.set(file, performance.now());
          showProgress();
        },
        slow: isSlow((navigator as Navigator & { connection?: Connection }).connection),
      }),
    )
    .catch(() => null);
  return room3d;
}

function notice(text: string): void {
  $("notice").textContent = text;
  setTimeout(() => {
    if ($("notice").textContent === text) $("notice").textContent = "";
  }, 9000);
}

/** From here to the next reload, every scene is its picture; the one on screen is shown again that way. */
async function fallBack(why: string, again = true): Promise<void> {
  if (device.fellBack) return;
  device.fellBack = true;
  notice(why);
  if (again && session && shownScene !== undefined) await redraw();
}

/** The room of a scene of the playing chapter, downloading; null when the renderer could not start. */
async function loadRoom(c: Chapter, id: string): Promise<LoadedRoom | null> {
  const r = await renderer();
  if (!r) return null;
  const key = `${c.id}/${id}`;
  return r.load(key, served.worlds[id], c.scenes.scenes[id], served.rooms[key] ?? NO_ROOM);
}

/** When each room file's download last moved. */
const moved = new Map<string, number>();
/** A download that has not moved for this long has failed, whatever the renderer says. */
const STALL_MS = 25000;

/**
 * Show a world's download until `ready` settles. A renderer that never answers — its WebAssembly
 * refused, a connection gone quiet — is a failure too, or the fade to the room would never lift.
 */
async function waitingOn<T>(file: string, ready: Promise<T>): Promise<T> {
  awaited = file;
  showProgress();
  const started = performance.now();
  let watch = 0;
  const stalled = new Promise<never>((_, reject) => {
    watch = window.setInterval(() => {
      if (performance.now() - Math.max(started, moved.get(file) ?? 0) > STALL_MS) reject(new Error(`${file} stalled`));
    }, 1000);
  });
  try {
    return await Promise.race([ready, stalled]);
  } finally {
    clearInterval(watch);
    if (awaited === file) awaited = null;
    showProgress();
  }
}

/** Keep the room on screen and the rooms one choice away, downloading those ahead; free every other. */
async function keepAround(c: Chapter, sceneId: string | undefined, page: Action[]): Promise<void> {
  if (showingFor({ world: true }, device) !== "room") return;
  const near = roomsToKeep(sceneId, page, c.scenes.passages, served.worlds);
  // Nothing to hold and nothing held: the renderer is not started for a chapter without rooms.
  if (!near.size && !room3d) return;
  const r = await renderer();
  if (!r) return;
  r.keepOnly(new Set([...near].map((s) => roomFile(served.worlds[s]))));
  for (const s of near) {
    if (session?.chapter !== c) return;
    await loadRoom(c, s).catch(() => undefined);
  }
}

// Film grain: a small noise tile, redrawn a few times a second while effects are on.
const grain = $<HTMLCanvasElement>("grain");
grain.width = grain.height = 160;
const g = grain.getContext("2d");
const noise = g?.createImageData(160, 160);
setInterval(() => {
  if (!g || !noise || !effectsOn() || document.hidden) return;
  for (let i = 0; i < noise.data.length; i += 4) {
    noise.data[i] = noise.data[i + 1] = noise.data[i + 2] = Math.random() * 255;
    noise.data[i + 3] = 255;
  }
  g.putImageData(noise, 0, 0);
}, 90);

// --- the story ---------------------------------------------------------------

interface Session {
  chapter: Chapter;
  progress: Progress;
  /** The live state of the passage on screen (after it rendered, plus inputs and reveals). */
  vars: Vars;
  /** Every action on screen, including those revealed by a (link:). */
  actions: Action[];
  /** The Game Over passage, while the series' rule sends every click on this passage there. */
  diverted?: string;
}
let session: Session | null = null;
let room: string | undefined;
let shownScene: string | undefined;

function ambienceFor(scene: Scene | undefined, tags: string[]): Ambience {
  const audio = series.game.audio ?? {};
  if (scene?.room && audio.rooms?.[scene.room]) return audio.rooms[scene.room];
  for (const tag of tags) if (audio.tags?.[tag]) return audio.tags[tag];
  return audio.default ?? "silence";
}

/** While the text is being read, or a thing's choices are listed, the things in the room neither show nor take the focus. */
function quiet(on: boolean): void {
  spots.classList.toggle("quiet", on);
  spots.inert = on;
}

/** Touching something: its choices in the bar, the view moving towards it. */
function inspect(s: ShownHotspot, at: Placed["at"], from: HTMLElement): void {
  void started().then((r) => r?.inspect(at ?? null));
  quiet(true);
  subs.hidden = true;
  reopen.hidden = true;
  hint.hidden = true;
  $("prompt-label").textContent = s.hotspot.label;
  const buttons = (onSpots.find((o) => o.placed.el === from)?.actions ?? s.actions).map((i) => {
    const b = make("button", {}, session!.actions[i].label) as HTMLButtonElement;
    b.type = "button";
    b.dataset.choice = session!.actions[i].label;
    b.addEventListener("click", () => act(i));
    return b;
  });
  $("prompt-actions").replaceChildren(...buttons);
  prompt.hidden = false;
  inspected = from;
  (buttons[0] ?? $("prompt-cancel")).focus();
}
/** The hotspot whose choices are listed, to give the focus back to. */
let inspected: HTMLElement | null = null;

function leaveInspect(): void {
  void started().then((r) => r?.inspect(null));
  prompt.hidden = true;
  quiet(false);
  reopen.hidden = false;
  if (inspected?.isConnected) inspected.focus();
  inspected = null;
}
$("prompt-cancel").addEventListener("click", leaveInspect);

function spotButton(s: ShownHotspot, at: Placed["at"]): HTMLButtonElement {
  const b = make("button", { className: "spot" }, make("span", {}, s.hotspot.label)) as HTMLButtonElement;
  b.type = "button";
  b.setAttribute("aria-label", s.hotspot.label);
  b.dataset.choices = JSON.stringify(s.actions.map((i) => session!.actions[i].label));
  b.addEventListener("click", (e) => {
    e.stopPropagation();
    inspect(s, at, b);
  });
  // Reached by key while out of view, it is brought into view.
  b.addEventListener("focus", () => {
    if (at && b.matches(":focus-visible")) void started().then((r) => r?.turnTo(at));
  });
  return b;
}

/**
 * Show the passage's scene, behind a short fade to black so moving between
 * rooms reads as a step and never as a freeze; a loading line appears only if
 * the next room's world is still downloading. Returns the choices the room
 * holds, which are found by exploring rather than read in the text.
 */
async function showScene(c: Chapter, id: string | undefined, entered: Snapshot, actions: Action[], tags: string[], current: () => boolean): Promise<Set<number>> {
  const scene = id ? c.scenes.scenes[id] : undefined;
  const throughDoor = scene?.room !== room && room !== undefined && scene?.room !== undefined;
  if (throughDoor) door();
  room = scene?.room ?? room;
  const changing = id !== shownScene;
  shownScene = id;
  setAmbience(ambienceFor(scene, tags));
  if (changing) {
    veil.classList.add("on");
    await new Promise((r) => setTimeout(r, reducedMotion() ? 0 : 380));
  }
  const waiting = setTimeout(() => veil.classList.add("waiting"), 250);
  try {
    return await setScene(c, id, entered, actions, current);
  } finally {
    clearTimeout(waiting);
    veil.classList.remove("waiting");
    requestAnimationFrame(() => veil.classList.remove("on"));
  }
}

function showAs(showing: Showing): void {
  stage.dataset.showing = showing;
  canvas.hidden = showing !== "room";
  flat.hidden = showing !== "picture";
}

/** A scene's still picture, as the build encoded it, filling the stage. */
function showPicture(image: string): void {
  if (flat.dataset.image !== image) {
    flat.innerHTML = picture(series.images ?? {}, image, `alt="" draggable="false" fetchpriority="high" decoding="async"`, "100vw");
    flat.dataset.image = image;
  }
  showAs("picture");
}

/** The things shown in the room, with the choices each holds. */
let onSpots: { actions: number[]; placed: Placed }[] = [];

/** Take away what the story emptied: the text of those named hooks, and their choices, in the text and in the room. */
function emptyHooks(names: string[]): void {
  const reading = segments[shownSegment];
  for (const name of names) subsText.querySelectorAll(`tw-hook[name="${name}"]`).forEach((h) => h.replaceChildren());
  segments = segments.filter((s) => s === reading || s.textContent?.trim() || s.querySelector("img, input"));
  shownSegment = Math.max(0, segments.indexOf(reading));
  const live = new Set(remaining(session!.actions, names));
  for (const spot of onSpots) {
    spot.actions = spot.actions.filter((i) => live.has(session!.actions[i]));
    spot.placed.el.dataset.choices = JSON.stringify(spot.actions.map((i) => session!.actions[i].label));
    if (!spot.actions.length) spot.placed.el.remove();
  }
  onSpots = onSpots.filter((s) => s.actions.length);
  if (segments.length) showSegment(shownSegment);
  void started().then((r) => r?.show(onSpots.map((s) => s.placed)));
}

/** Nothing is drawn once `current` says another page has been asked for meanwhile. */
async function setScene(c: Chapter, id: string | undefined, entered: Snapshot, actions: Action[], current: () => boolean): Promise<Set<number>> {
  const scene = id ? c.scenes.scenes[id] : undefined;
  const world = id ? served.worlds[id] : undefined;
  const all = scene ? hotspotsFor(scene, actions, c.scenes.scenes).shown : [];
  spots.replaceChildren();
  onSpots = [];
  stage.dataset.scene = id ?? "";
  let showing = showingFor(scene && { world: !!world }, device);
  let placed: LoadedRoom | null = null;
  if (showing === "room") {
    placed = await waitingOn(roomFile(world!), loadRoom(c, id!)).catch(() => null);
    if (!current()) return new Set();
    if (!placed) {
      await fallBack("No se ha podido cargar la sala en 3D: la historia sigue con imágenes. Recarga la página para volver a intentarlo.", false);
      showing = "picture";
    }
  }
  const r = showing === "room" ? await renderer() : await started();
  if (!current()) return new Set();
  if (showing !== "room") {
    await r?.place(null);
    if (!current()) return new Set();
    r?.show([]);
    if (scene) showPicture(scene.image);
    else showAs("none");
    return new Set();
  }
  const people = served.rooms[placed!.key]?.figures ?? [];
  placed!.figures.forEach((f, i) => (f.visible = figureShown(people[i]?.when, entered.passage, entered.vars)));
  await r!.place(placed);
  if (!current()) return new Set();
  showAs("room");
  const hot = stageHotspots(all, showing, world!.placed);
  const buttons: Placed[] = hot.map((s) => {
    const at = placed!.anchors.get(s.hotspot.label);
    return { el: spotButton(s, at), at };
  });
  spots.append(...buttons.map((b) => b.el));
  onSpots = hot.map((s, i) => ({ actions: s.actions, placed: buttons[i] }));
  r!.show(buttons);
  return new Set(hot.flatMap((h) => h.actions));
}

// Subtitles: one paragraph at a time; the last one offers to explore.
let segments: HTMLElement[] = [];
let shownSegment = 0;
/** The chapter is over, or the path is not written: the last subtitle says so and offers the way on. */
let atEnd = false;
const DOCUMENT = ".pagina-libro, .pared, .espejo-img";

function showSegment(n: number, read = false): void {
  shownSegment = n;
  segments.forEach((s, i) => (s.hidden = i !== n));
  // A page of the author's own (the rules, a book) gets the whole height.
  subs.classList.toggle("document", subs.classList.contains("sheet") || !!segments[n]?.querySelector(DOCUMENT));
  const lastOne = n >= segments.length - 1;
  subsNext.hidden = lastOne;
  subsClose.hidden = !lastOne || spots.childElementCount === 0;
  subsEnd.hidden = !lastOne || !atEnd;
  quiet(!lastOne);
  subsText.scrollTop = 0;
  if (read) announce((segments[n]?.textContent ?? "").replace(/\s+/g, " ").trim());
}

function openSubs(): void {
  subs.hidden = false;
  reopen.hidden = true;
  prompt.hidden = true;
  void started().then((r) => r?.inspect(null));
  showSegment(shownSegment);
}

subsNext.addEventListener("click", () => showSegment(shownSegment + 1, true));
subsClose.addEventListener("click", () => {
  subs.hidden = true;
  reopen.hidden = false;
  quiet(false);
  hint.hidden = stage.dataset.showing !== "room";
  (spots.querySelector<HTMLElement>(".spot") ?? reopen).focus();
});
reopen.addEventListener("click", () => {
  openSubs();
  subsText.querySelector<HTMLElement>("tw-passage")?.focus();
});

/** A page of the author's own (the rules, a book) gets a subtitle to itself, apart from the prose around it. */
function isolateDocuments(segs: HTMLElement[]): HTMLElement[] {
  const out: HTMLElement[] = [];
  for (const seg of segs) {
    const nodes = [...seg.childNodes];
    if (!nodes.some((n) => n instanceof HTMLElement && n.matches(DOCUMENT))) {
      out.push(seg);
      continue;
    }
    let part: Node[] = [];
    const flush = () => {
      if (part.some((n) => n.textContent?.trim() || (n instanceof HTMLElement && n.matches(DOCUMENT)))) {
        const s = document.createElement("tw-seg");
        s.append(...part);
        seg.before(s);
        out.push(s);
      }
      part = [];
    };
    for (const n of nodes) {
      if (n instanceof HTMLElement && n.matches(DOCUMENT)) {
        flush();
        part = [n];
        flush();
      } else part.push(n);
    }
    flush();
    seg.remove();
  }
  return out;
}

/**
 * The passage as subtitles; a choice the room holds is left out of the text, to be found there. A
 * passage the series lists as a document is read whole, on a sheet under its title.
 */
function renderText(html: string, tags: string[], onStage: Set<number>, doc: { title: string } | undefined): void {
  const passage = document.createElement("tw-passage");
  passage.setAttribute("tags", tags.join(" "));
  passage.innerHTML = html;
  tidyBreaks(passage, DOCUMENT, !!doc);
  for (const l of passage.querySelectorAll<HTMLElement>("tw-link[data-action]")) {
    if (!onStage.has(Number(l.dataset.action))) continue;
    if (l.nextSibling?.nodeName === "BR") l.nextSibling.remove();
    l.remove();
  }
  upgradeImages(passage, series.images ?? {}, "(max-width: 700px) 90vw, 640px");
  subs.classList.toggle("sheet", !!doc);
  if (doc) {
    const whole = document.createElement("tw-seg");
    whole.append(...passage.childNodes);
    passage.append(make("h2", { className: "doc-title" }, doc.title), whole);
    segments = [whole];
  } else segments = isolateDocuments(segment(passage));
  subsText.replaceChildren(passage);
  shownSegment = 0;
  openSubs();
  legibleColours(passage);
  arriveAt(subsText);
}

/** The previous chapter's end code, which this chapter's code field is filled with. */
function previousCode(c: Chapter): string | undefined {
  const i = series.chapters.findIndex((s) => s.id === c.id);
  return i > 0 ? loadCodes(series.id)[series.chapters[i - 1].id] : undefined;
}

const HEART_BPM: Record<ConditionState["level"], number | null> = { fine: null, caution: null, danger: 84, critical: 112 };

function condition(s: Session): ConditionState | undefined {
  return conditionOf(series.game, s.vars);
}

/** The corner's buttons as the passage on screen leaves them, and the heartbeat of its condition. */
function showBar(s: Session): void {
  bar.hidden = false;
  $<HTMLButtonElement>("bar-undo").disabled = s.progress.undo.length === 0;
  const state = condition(s);
  const status = statusButton(state, inventoryOf(series.game, s.vars));
  const button = $<HTMLButtonElement>("bar-status");
  button.hidden = !status;
  if (status) {
    button.innerHTML = status.html;
    button.setAttribute("aria-label", status.name);
  }
  heartbeat(state ? HEART_BPM[state.level] : null);
}

/** The last page asked for, and whether it is still on its way: until it is there, the links on screen are the old one's. */
let lastShown = 0;
let showing = false;

/**
 * Render the saved passage from the saved state, record what was reached, and save. `arrived` is a
 * move by the reader: only then does a step or a sting sound, never on undo or resume.
 */
async function show(arrived: boolean): Promise<void> {
  const turn = ++lastShown;
  showing = true;
  try {
    await showPage(session!, arrived, () => turn === lastShown);
  } finally {
    if (turn === lastShown) showing = false;
  }
}

async function showPage(s: Session, arrived: boolean, current: () => boolean): Promise<void> {
  s.progress = withCarriedCode(s.progress, series.carry, previousCode(s.chapter));
  s.vars = structuredClone(s.progress.vars);
  let page;
  try {
    page = s.chapter.rt.visit(s.vars, s.progress.passage);
  } catch (e) {
    subsText.replaceChildren(make("p", { className: "story-error" }, `Error en el pasaje «${s.progress.passage}»: ${(e as Error).message}`));
    segments = [];
    subs.hidden = false;
    showBar(s);
    return;
  }
  s.actions = [...page.actions];
  s.diverted = page.diverted;
  const outcome = outcomeOf(page, s.vars, series.carry);
  s.progress = { ...finish(s.progress, outcome), story: s.chapter.data.version };
  if (outcome.ended && s.progress.code) storeCode(series.id, s.chapter.id, s.progress.code);
  recordFound(series.id, s.chapter.id, { passage: page.passage });
  if (outcome.ended) {
    const ending = s.chapter.data.discoveries?.kind === "codes" ? endingOf(s.progress) : page.passage;
    if (ending) recordFound(series.id, s.chapter.id, { ending });
  }
  store(series.id, s.chapter.id, s.progress);
  storeLastPlayed(series.id, s.chapter.id);
  showEnd(s, outcome);
  showBar(s);
  const doc = documentFor(series.game, s.chapter.id, page.passage);
  const sceneId = s.chapter.scenes.passages[page.passage];
  const before = room;
  const choices = s.chapter.rt.asLinks(s.vars, page.actions);
  const onStage = await showScene(s.chapter, sceneId, { passage: page.passage, vars: s.progress.vars }, choices, page.tags, current);
  if (session !== s || !current()) return;
  renderText(page.html, page.tags, onStage, doc);
  if (arrived) {
    // A sting where the series marks one, else a step unless a door just sounded.
    if (isSting(series.game, s.chapter.id, page.passage, page.displayed)) sting();
    else if (room === before) step();
  }
  // Under the Game Over rule the room one choice away is that passage's.
  void keepAround(s.chapter, sceneId, page.diverted ? [{ kind: "link", label: "", target: page.diverted }] : choices);
}

/** The passage on screen again, as it is: after a setting changed, or the visit fell back to pictures. */
async function redraw(): Promise<void> {
  shownScene = undefined;
  await show(false);
}

function navigate(target: string, choice?: string): void {
  const s = session!;
  s.progress = advance(s.progress, target, s.vars, choice);
  void show(true);
}

function act(i: number): void {
  const s = session;
  const a = s?.actions[i];
  if (!s || !a || showing) return;
  prompt.hidden = true;
  inspected = null;
  const to = destinationOf(s, a);
  if (to !== undefined || a.kind === "link") {
    navigate(to!, a.label);
    return;
  }
  let r;
  try {
    r = s.chapter.rt.reveal(s.vars, a);
  } catch (e) {
    subsText.replaceChildren(make("p", { className: "story-error" }, `Error en el pasaje «${s.progress.passage}»: ${(e as Error).message}`));
    return;
  }
  if (r.goto) {
    navigate(r.goto, a.label);
    return;
  }
  // A story that restarts itself goes back to the chapter's start, its save cleared.
  if (r.restart) {
    clear(series.id, s.chapter.id);
    void begin(s.chapter.id);
    return;
  }
  // A hook that left the number below the threshold diverts the page's next click, wherever it is.
  if (r.diverted) s.diverted = r.diverted;
  if (r.emptied) emptyHooks(r.emptied);
  // The revealed hook's actions join the page's, renumbered after them.
  const offset = s.actions.length;
  s.actions.push(...r.actions);
  const holder = document.createElement("tw-expansion");
  holder.innerHTML = r.html;
  holder.querySelectorAll<HTMLElement>("[data-action]").forEach((l) => (l.dataset.action = String(offset + Number(l.dataset.action))));
  upgradeImages(holder, series.images ?? {}, "(max-width: 700px) 90vw, 640px");
  const link = subsText.querySelector(`tw-link[data-action="${i}"]`);
  if (!link) {
    // The choice was made in the room: what it reveals is read in the text.
    segments[segments.length - 1]?.append(holder);
    openSubs();
    showSegment(segments.length - 1);
  } else link.replaceWith(holder);
  legibleColours(holder);
  holder.querySelector<HTMLElement>("tw-link")?.focus();
}

subsText.addEventListener("click", (ev) => {
  const link = (ev.target as HTMLElement).closest<HTMLElement>("tw-link[data-action]");
  if (link) act(Number(link.dataset.action));
});
subsText.addEventListener("keydown", (ev) => {
  const link = (ev.target as HTMLElement).closest?.<HTMLElement>("tw-link[data-action]");
  if (link && (ev.key === "Enter" || ev.key === " ")) {
    ev.preventDefault();
    if (!ev.repeat) act(Number(link.dataset.action));
  }
});
subsText.addEventListener("input", (ev) => {
  const input = ev.target as HTMLInputElement;
  if (session && input.dataset.bind) session.vars[input.dataset.bind] = input.value;
});

/** The end of a chapter, under its last subtitle: the code it ended on, what was found, and the way on. */
function showEnd(s: Session, outcome: Outcome): void {
  atEnd = outcome.stuck;
  const ended = outcome.ended;
  $("subs-code").textContent = !outcome.stuck ? "" : ended ? (s.progress.code ? `Tu código: ${s.progress.code}` : "Fin del capítulo") : "Este camino todavía no está escrito.";
  const next = series.chapters[series.chapters.findIndex((c) => c.id === s.chapter.id) + 1];
  const nextButton = $<HTMLButtonElement>("subs-next-chapter");
  nextButton.hidden = !ended || !next;
  if (next) {
    nextButton.textContent = `${chapterLabel(next)} ›`;
    // Where it was left, if the reader has been there already: never over a game under way.
    nextButton.onclick = () => void resume(next.id);
  }
  $("subs-path").hidden = !ended || !s.chapter.data.discoveries;
  $("subs-share").hidden = !ended;
  $("subs-back").hidden = ended || !outcome.stuck;
}
$("subs-menu").addEventListener("click", showTitle);
$("subs-back").addEventListener("click", stepBack);
$("subs-path").addEventListener("click", () => {
  const s = session;
  if (s?.chapter.data.discoveries) openPath(s.chapter.data.discoveries, loadFound(series.id)[s.chapter.id] ?? { endings: [], passages: [] }, s.progress);
});
$("subs-share").addEventListener("click", () => void share());

/**
 * Hand the chapter's link to the system's share sheet, or copy it where there is none. The link is
 * the chapter's static page (`leer/<series>/<chapter>/`), the one a chat app can preview.
 */
async function share(): Promise<void> {
  const s = session;
  if (!s) return;
  const url = new URL(`leer/${series.id}/${s.chapter.id}/`, document.baseURI).href;
  const status = $("share-status");
  if (navigator.share) {
    try {
      await navigator.share({ title: `${shortTitle(s.chapter.data.title)} · ${series.title}`, url });
      return;
    } catch (e) {
      // The reader closed the share sheet: nothing to report. Any other refusal falls back to copying.
      if ((e as Error).name === "AbortError") return;
    }
  }
  try {
    await navigator.clipboard.writeText(url);
    showStatus(status, "Enlace copiado");
  } catch {
    showStatus(status, "No se ha podido copiar. Este es el enlace:", url);
  }
}

function stepBack(): void {
  const s = session;
  const back = s && undo(s.progress);
  if (!s || !back) return;
  s.progress = back;
  void show(false);
}
$("bar-undo").addEventListener("click", stepBack);
$("bar-menu").addEventListener("click", showTitle);
$("bar-status").addEventListener("click", () => {
  if (session) openStatus(series.game, condition(session), inventoryOf(series.game, session.vars));
});
$("bar-restart").addEventListener("click", (ev) => {
  const s = session;
  if (!s || !armed(ev.currentTarget as HTMLElement, "¿Seguro? Toca otra vez")) return;
  clear(series.id, s.chapter.id);
  void begin(s.chapter.id);
});

const mute = $<HTMLButtonElement>("mute");
function showMute(): void {
  const muted = settings().muted;
  mute.setAttribute("aria-pressed", String(muted));
  mute.classList.toggle("off", muted);
}
mute.addEventListener("click", () => {
  updateSettings({ muted: !settings().muted });
  unlock();
  applyVolume();
  showMute();
});

// --- chapters ----------------------------------------------------------------

function enter(c: Chapter, progress: Progress): Promise<void> {
  hideTitle();
  session = { chapter: c, progress, vars: {}, actions: [] };
  const hideHud = series.game.condition?.hideAuthorHud;
  // The author's own components (a book page, the rules) keep his styling; rules that lay out his whole page do not apply here.
  setStoryCss((c.data.stylesheet ?? "").replace(/[^{}]*(?:tw-story|tw-passage|\bbody\b|\bhtml\b)[^{}]*\{[^{}]*\}/g, "") + (hideHud ? `\n${hideHud}{display:none !important}` : ""));
  document.title = `${shortTitle(c.data.title)} · ${series.title}`;
  history.replaceState(null, "", `#/${series.id}/${c.id}`);
  return show(false);
}

async function chapterOr(id: string): Promise<Chapter | null> {
  try {
    return await loadChapter(id);
  } catch {
    openSheet("No se pudo cargar el capítulo", [make("p", {}, "Revisa la conexión y vuelve a intentarlo.")]);
    return null;
  }
}

/** Start a chapter from its beginning, with the previous chapter's end code carried in. */
async function begin(id: string): Promise<void> {
  unlock();
  const c = await chapterOr(id);
  if (!c) return;
  room = shownScene = undefined;
  await enter(c, freshStart(c.data.start, c.rt.start(), c.data.version));
}

/**
 * Pick a chapter up where it was left; a chapter never played starts. A save the rewritten chapter
 * can no longer resume is kept until the reader agrees to start again: only that chapter's save
 * goes; its end code, the other chapters and the discoveries stay.
 */
async function resume(id: string): Promise<void> {
  unlock();
  const c = await chapterOr(id);
  if (!c) return;
  const saved = load(series.id, id);
  if (!saved) return begin(id);
  if (isStale(saved, new Set(c.rt.story.passages.map((p) => p.name)), c.data.version)) {
    openSheet(
      "El capítulo ha cambiado",
      [make("p", {}, "El autor ha reescrito este capítulo desde tu última partida y el punto donde la dejaste ya no existe. Empiézalo de nuevo: tus códigos, los demás capítulos y lo que has descubierto se conservan.")],
      [
        {
          label: "Empezar el capítulo de nuevo",
          run: () => {
            clear(series.id, id);
            void begin(id);
          },
        },
      ],
    );
    return;
  }
  room = shownScene = undefined;
  await enter(c, withNewVariables(saved, c.rt.start()));
}

// --- the title and its menu --------------------------------------------------

function hideTitle(): void {
  title.classList.add("gone");
  // Faded out, its buttons must not take a key press meant for the subtitles.
  title.inert = true;
}

/** A series whose title keeps its picture shows it again over whatever room the reader came from. */
function holdCover(): void {
  const image = series.game.title?.image;
  if (titleLook(series.game).backdrop !== "picture" || !image) return;
  spots.replaceChildren();
  showPicture(image);
}

function showTitle(): void {
  session = null;
  heartbeat(null);
  setAmbience(series.game.audio?.default ?? "silence");
  subs.hidden = prompt.hidden = reopen.hidden = hint.hidden = bar.hidden = true;
  void started().then((r) => r?.inspect(null));
  holdCover();
  title.inert = false;
  title.classList.remove("gone");
  document.title = series.title;
  history.replaceState(null, "", "#/");
  buildMenu();
  $("title-primary").querySelector<HTMLElement>("button")?.focus();
}

function menuButton(label: string, onClick: () => void): HTMLButtonElement {
  const b = make("button", { className: "title-start" }, label) as HTMLButtonElement;
  b.type = "button";
  b.addEventListener("click", onClick);
  return b;
}

/** The menu, rebuilt each time the title shows, since what "Continuar" offers changes as the reader plays. */
function buildMenu(): void {
  const last = lastPlayed();
  const lastChapter = last?.series === series.id ? series.chapters.find((c) => c.id === last.chapter) : undefined;
  const first = series.chapters[0];
  // One way in stands out — where the reader left off, or the beginning — and the rest step back.
  const play = make("button", { className: "title-play" }) as HTMLButtonElement;
  play.type = "button";
  if (lastChapter) {
    play.append("Continuar", make("span", { className: "title-play-note" }, chapterName(lastChapter)));
    play.addEventListener("click", () => void resume(lastChapter.id));
  } else if (first) {
    play.append("Empezar", make("span", { className: "title-play-note" }, chapterName(first)));
    play.addEventListener("click", () => void begin(first.id));
  }
  $("title-primary").replaceChildren(...(first ? [play] : []));
  // "Nueva partida" wipes chapter 1's progress, so it asks with a second tap (embedded viewers block confirm()).
  const fresh = menuButton("Nueva partida", () => {
    if (!armed(fresh, "¿Borrar la partida? Toca otra vez")) return;
    clear(series.id, first.id);
    void begin(first.id);
  });
  const credits = menuButton("Créditos", () =>
    openCredits(series, [
      "Cada sala es un mundo 3D generado con World Labs (Marble) a partir de su imagen, y los personajes se recortan de esas imágenes para que se vean nítidos. Se muestra en el navegador con three.js y Spark.",
    ]),
  );
  $("title-menu").replaceChildren(
    ...(lastChapter && first && load(series.id, first.id) ? [fresh] : []),
    Object.assign(menuButton("Capítulos", () => openChapters(series, (id) => void resume(id))), { id: "menu-chapters" }),
    menuButton("Finales y logros", () => void openAchievements(series, (id) => loadChapter(id).then((c) => c.data))),
    menuButton("Ajustes", () => openSettings(showMute)),
    ...(series.credits.length || series.about.length ? [Object.assign(credits, { id: "menu-credits" })] : []),
  );
}

// --- keys ----------------------------------------------------------------------

// Space or Enter reads on (and, after the last paragraph, explores); the arrows look around; Escape steps back.
addEventListener("keydown", (ev) => {
  const t = ev.target as HTMLElement;
  if (document.querySelector("dialog[open]")) return;
  if (ev.key === "Escape") {
    if (!prompt.hidden) leaveInspect();
    return;
  }
  if (ev.key.startsWith("Arrow")) {
    // Text longer than its box keeps the arrows, to scroll it.
    if (t.closest?.("input, select, textarea") || (t.closest?.(".subs-text") && subsText.scrollHeight > subsText.clientHeight) || !session) return;
    void started().then((r) => r?.key(ev.key));
    if (stage.dataset.showing === "room") {
      ev.preventDefault();
      hint.hidden = true;
    }
    return;
  }
  if ((ev.key !== " " && ev.key !== "Enter") || t.closest?.("tw-link, input, button, a, summary")) return;
  if (!title.inert) {
    ev.preventDefault();
    $("title-primary").querySelector<HTMLElement>("button")?.click();
    return;
  }
  ev.preventDefault();
  if (!subs.hidden) [subsNext, subsClose].find((b) => !b.hidden)?.click();
  else if (!reopen.hidden) reopen.click();
});

// Over the room a pinch or a double tap is a drag gone wrong, and threw the view off screen; over text the page still zooms.
for (const type of ["gesturestart", "gesturechange", "dblclick"]) {
  document.addEventListener(
    type,
    (e) => {
      if (!(e.target as HTMLElement).closest?.(".subs-text, dialog")) e.preventDefault();
    },
    { passive: false },
  );
}
// Browsers start audio only after a gesture: the first tap or key unlocks it.
for (const type of ["pointerdown", "keydown"]) addEventListener(type, unlock, { capture: true, passive: true });

// --- start ---------------------------------------------------------------------

/** Open what the address names: a chapter where it was left, or the title. */
function open(hash: string, library: SeriesEntry[]): void {
  const to = routeOf(hash, library);
  if (to?.chapter && to.series === series) void resume(to.chapter);
}

async function boot(): Promise<void> {
  applySettings();
  showMute();
  let library: SeriesEntry[];
  try {
    library = await fetchJson<SeriesEntry[]>(`stories/${LIBRARY_FILE}`);
  } catch {
    library = [];
  }
  const to = routeOf(location.hash, library);
  if (!to) {
    $("title-name").textContent = "No hay historias publicadas.";
    $("title-name").dataset.length = "long";
    return;
  }
  series = to.series;
  // `?rooms=preview` shows the rooms a build was given to try, where it has any; otherwise the series' own.
  const own = (): Promise<Served> => fetchJson<Served>(`stories/${worldsFile(series.id)}`).catch(() => ({ worlds: {}, rooms: {} }));
  const preview = new URLSearchParams(location.search).get("rooms") === PREVIEW_ROOMS;
  served = preview ? await fetchJson<Served>(`stories/${worldsFile(series.id, PREVIEW_ROOMS)}`).catch(own) : await own();
  const slow = isSlow((navigator as Navigator & { connection?: Connection }).connection);
  if (slow && device.webgl2 && Object.values(served.worlds).some((w) => w.light)) notice("Conexión lenta o ahorro de datos: las salas se muestran en calidad ligera.");
  document.title = series.title;
  $("title-name").textContent = series.title;
  $("title-name").dataset.length = titleLength(series.title);
  $("title-tagline").textContent = series.game.title?.tagline ?? "";
  $("title-warning").textContent = series.game.title?.warning ?? "";
  // The series dresses its title, and its colour the whole game.
  const look = titleLook(series.game);
  document.documentElement.style.setProperty("--accent", look.accent);
  title.dataset.side = look.side;
  title.dataset.backdrop = look.backdrop;
  // The author under the title, as a book's cover has it; the rest of the credits are one tap away.
  const author = series.credits[0];
  $("title-byline").textContent = author ? `Una historia de ${author.name}` : "";
  // The tip is for iPhone and iPad only, and only until the game is opened from the home screen.
  const apple = /iPhone|iPad/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  const standalone = (navigator as Navigator & { standalone?: boolean }).standalone || matchMedia("(display-mode: fullscreen), (display-mode: standalone)").matches;
  $("title-tip").hidden = !apple || !!standalone;
  buildMenu();
  // The cover: the series' title picture, until the first room has loaded behind it.
  if (series.game.title?.image) showPicture(series.game.title.image);
  addEventListener("hashchange", () => open(location.hash, library));
  if (to.chapter) {
    await resume(to.chapter);
    return;
  }
  const first = series.chapters[0] && (await loadChapter(series.chapters[0].id).catch(() => null));
  const firstScene = first?.scenes.passages[first.data.start];
  if (first && firstScene && showingFor({ world: !!served.worlds[firstScene] }, device) === "room") {
    const loaded = await waitingOn(roomFile(served.worlds[firstScene]), loadRoom(first, firstScene)).catch(() => null);
    if (loaded && !session) {
      await (await renderer())?.place(loaded);
      if (!session && look.backdrop === "room") showAs("room");
    }
  }
}

void boot();
