/**
 * The reader's panels, each a modal dialog over the room: chapters, endings
 * and achievements, settings, credits, "Tu camino" at a chapter's end, and
 * the notices that ask the reader something.
 */

import type { ChapterData, ChapterSummary, SeriesEntry } from "../contract.ts";
import { achievements, summarize, type ChapterDiscoveries, type Found } from "../engine/discoveries.ts";
import { applyVolume, unlock } from "./audio.ts";
import { openModal, shortTitle } from "./dom.ts";
import { choicesOf, endingOf, type Progress } from "./progression.ts";
import { picture } from "./picture.ts";
import { lastPlayed, load, loadFound } from "./save.ts";
import { settings, updateSettings, type Settings } from "./settings.ts";

/** An element with a class and its children: what every panel is built from. */
export function make(tag: string, props: { className?: string; htmlFor?: string; id?: string } = {}, ...children: (Node | string)[]): HTMLElement {
  const node = document.createElement(tag);
  if (props.className) node.className = props.className;
  if (props.htmlFor) node.setAttribute("for", props.htmlFor);
  if (props.id) node.id = props.id;
  node.append(...children);
  return node;
}

export const chapterLabel = (c: ChapterSummary) => `Capítulo ${Number(c.id)}`;
export const chapterName = (c: ChapterSummary) => `${chapterLabel(c)} · ${shortTitle(c.title)}`;

let sheets = 0;

/**
 * Open a panel: a named modal dialog with its content and a way to close it. `actions` are buttons
 * that close it and then run; "Volver" only closes.
 */
export function openSheet(heading: string, content: Node[], actions: { label: string; run: () => void }[] = []): HTMLDialogElement {
  const id = `sheet-${++sheets}`;
  const dialog = make("dialog", { className: "panel" }) as HTMLDialogElement;
  dialog.setAttribute("aria-labelledby", id);
  dialog.setAttribute("closedby", "any");
  const form = make("form", { className: "panel-actions" });
  form.setAttribute("method", "dialog");
  for (const a of actions) {
    const b = make("button", { className: "subs-btn" }, a.label) as HTMLButtonElement;
    // After the form has closed the dialog, so focus is back on the page before the action moves it.
    b.addEventListener("click", () => setTimeout(a.run));
    form.append(b);
  }
  const close = make("button", { className: "subs-btn ghost" }, "← Volver") as HTMLButtonElement;
  // The first control of a short panel; of a long one, focusing it must not scroll past the start.
  close.autofocus = true;
  form.append(close);
  dialog.append(make("h2", { className: "panel-title", id }, heading), make("div", { className: "panel-body" }, ...content), form);
  openModal(dialog);
  dialog.scrollTop = 0;
  return dialog;
}

/** Where the reader is in a chapter. Endings found outlive a restart, so a chapter once finished never reads as untouched. */
export function chapterState(saved: Pick<Progress, "finished"> | null, endings: number): { state: "new" | "reading" | "finished"; label: string } {
  const found = endings ? `\u00a0· ${endings} ${endings === 1 ? "final" : "finales"}` : "";
  if (saved && !saved.finished) return { state: "reading", label: `En curso${found}` };
  return saved || endings ? { state: "finished", label: `Terminado${found}` } : { state: "new", label: "Sin empezar" };
}

/** How wide a chapter's card shows its picture: a quarter of the screen, half of an upright one. */
const CARD_SIZES = "(orientation: portrait) 46vw, 24vw";

export function openChapters(series: SeriesEntry, pick: (chapter: string) => void): void {
  const found = loadFound(series.id);
  const last = lastPlayed();
  const current = (last?.series === series.id && series.chapters.find((c) => c.id === last.chapter)) || series.chapters[0];
  let dialog: HTMLDialogElement;
  const cards = series.chapters.map((c) => {
    const { state, label } = chapterState(load(series.id, c.id), found[c.id]?.endings.length ?? 0);
    const b = make("button", { className: "chapter-card" }) as HTMLButtonElement;
    b.type = "button";
    b.dataset.chapter = c.id;
    b.dataset.state = state;
    b.autofocus = c === current;
    if (c.cover) b.innerHTML = picture(series.images ?? {}, c.cover, `class="chapter-picture" alt="" draggable="false" decoding="async"`, CARD_SIZES);
    b.append(
      make("span", { className: "chapter-number" }, chapterLabel(c)),
      " ",
      make("span", { className: "chapter-name" }, shortTitle(c.title)),
      " ",
      make("span", { className: "chapter-state" }, label),
    );
    b.addEventListener("click", () => {
      dialog.close();
      pick(c.id);
    });
    return make("li", {}, b);
  });
  dialog = openSheet("Capítulos", [make("ol", { className: "chapter-cards" }, ...cards)]);
}

function endingChips(endings: (string | null)[], current?: string): HTMLElement {
  return make(
    "div",
    { className: "endings" },
    ...endings.map((e) => make("span", { className: `ending${e ? " found" : ""}${e && e === current ? " current" : ""}` }, e ?? "???")),
  );
}

export async function openAchievements(series: SeriesEntry, chapter: (id: string) => Promise<ChapterData>): Promise<void> {
  const all = await Promise.all(series.chapters.map((c) => chapter(c.id)));
  const found = loadFound(series.id);
  const finished = new Set(series.chapters.filter((c) => load(series.id, c.id)?.finished).map((c) => c.id));
  const chapters = series.chapters.map((c, i) => ({ id: c.id, title: shortTitle(c.title), discoveries: all[i].discoveries }));
  const blocks = chapters
    .filter((c) => c.discoveries)
    .map((c) => {
      const sum = summarize(c.discoveries!, found[c.id] ?? { endings: [], passages: [] });
      return make(
        "section",
        { className: "ach-chapter" },
        make("h3", {}, c.title),
        make("p", {}, `Finales: ${sum.endingsFound} de ${sum.endings.length} · Rincones explorados: ${sum.passagesSeen} de ${sum.passagesTotal}`),
        endingChips(sum.endings),
      );
    });
  const list = make(
    "ul",
    { className: "ach-list" },
    ...achievements(chapters, found, finished).map((a) => make("li", { className: a.done ? "ach done" : "ach" }, `${a.done ? "◆" : "◇"} ${a.title}`)),
  );
  openSheet("Finales y logros", [...blocks, make("h3", {}, "Logros"), list]);
}

function choice<K extends keyof Settings>(label: string, key: K, options: [Settings[K], string][], onChange: () => void): HTMLElement {
  const group = make("fieldset", { className: "setting" }, make("legend", {}, label));
  for (const [value, text] of options) {
    const input = document.createElement("input");
    input.type = "radio";
    input.name = key;
    input.checked = settings()[key] === value;
    input.addEventListener("change", () => {
      updateSettings({ [key]: value } as Partial<Settings>);
      applyVolume();
      onChange();
    });
    group.append(make("label", {}, input, ` ${text}`));
  }
  return group;
}

/** `onChange` lets the page show a setting it mirrors (the sound switch). */
export function openSettings(onChange: () => void): void {
  const volume = document.createElement("input");
  Object.assign(volume, { type: "range", min: "0", max: "100", value: String(Math.round(settings().volume * 100)), id: "setting-volume" });
  volume.addEventListener("input", () => {
    updateSettings({ volume: Number(volume.value) / 100 });
    unlock();
    applyVolume();
  });
  openSheet("Ajustes", [
    make("div", { className: "setting" }, make("label", { htmlFor: "setting-volume" }, "Volumen"), volume),
    choice("Sonido", "muted", [[false, "Activado"], [true, "Silenciado"]], onChange),
    choice("Tamaño del texto", "textSize", [["s", "Pequeño"], ["m", "Normal"], ["l", "Grande"]], onChange),
    choice("Efectos (grano, parpadeo y balanceo)", "effects", [[true, "Sí"], [false, "No"]], onChange),
    make("p", { className: "panel-note" }, "Los efectos también se apagan si tu sistema pide reducir el movimiento."),
  ]);
}

/** The series' credits — name, role and profile links, the author first — and its notes. */
export function openCredits(series: SeriesEntry, notes: string[]): void {
  const list = make("ul", { className: "credits" });
  for (const c of series.credits) {
    const item = make("li", { className: "credit" }, make("span", { className: "credit-name" }, c.name), make("span", { className: "credit-role" }, c.role));
    const links = Object.entries(c.links);
    if (links.length) {
      const span = make("span", { className: "credit-links" });
      links.forEach(([label, url], n) => {
        const a = document.createElement("a");
        a.href = url;
        a.target = "_blank";
        a.rel = "noopener noreferrer";
        a.textContent = label;
        span.append(...(n ? [" · ", a] : [a]));
      });
      item.append(span);
    }
    list.append(item);
  }
  openSheet("Créditos", [...(series.credits.length ? [list] : []), ...[...series.about, ...notes].map((text) => make("p", {}, text))]);
}

/** "Tu camino": the ending reached, how many there are (unfound ones hidden), the choices made, how much was seen. */
export function openPath(discoveries: ChapterDiscoveries, found: Found, progress: Progress): void {
  const sum = summarize(discoveries, found);
  const current = discoveries.kind === "codes" ? endingOf(progress) : progress.passage;
  const choices = choicesOf(progress);
  const content: Node[] = [make("p", {}, `Finales descubiertos: ${sum.endingsFound} de ${sum.endings.length}`), endingChips(sum.endings, current)];
  if (choices.length) {
    content.push(
      make("details", { className: "path-choices" }, make("summary", {}, `Tus decisiones (${choices.length})`), make("ol", {}, ...choices.map((c) => make("li", {}, c)))),
    );
  }
  const more = sum.passagesSeen < sum.passagesTotal ? " Aún queda algo por descubrir: prueba otras decisiones, o el mismo camino en otro orden." : "";
  content.push(make("p", {}, `Has explorado ${sum.passagesSeen} de ${sum.passagesTotal} rincones de este capítulo.${more}`));
  openSheet("Tu camino", content);
}
