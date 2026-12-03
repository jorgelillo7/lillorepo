/** Small DOM helpers shared by the reader's screens. */

export function el(html: string): HTMLElement {
  const t = document.createElement("template");
  t.innerHTML = html.trim();
  return t.content.firstElementChild as HTMLElement;
}

export function esc(s: string): string {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

/** Chapter titles come as "Capitulo 2 - ¿Qué es este lugar?"; lists show the part after the dash. */
export function shortTitle(title: string): string {
  const m = /^\s*cap[ií]tulo\s+\d+\s*[-–—:]\s*(.+)$/i.exec(title);
  return m ? m[1].trim() : title;
}

/** How much room a series title needs at poster size: a word, a few words, or a sentence that wraps. */
export function titleLength(title: string): "short" | "medium" | "long" {
  const length = [...title.trim()].length;
  return length <= 10 ? "short" : length <= 22 ? "medium" : "long";
}

export async function fetchJson<T>(path: string): Promise<T> {
  const res = await fetch(path);
  if (!res.ok) throw new Error(`${path}: ${res.status}`);
  return (await res.json()) as T;
}

/** The current chapter's own stylesheet; empty outside a chapter. */
export function setStoryCss(css: string): void {
  let tag = document.getElementById("story-css");
  if (!tag) {
    tag = document.createElement("style");
    tag.id = "story-css";
    document.head.appendChild(tag);
  }
  tag.textContent = css;
}

/** A selector that finds `el` again after the page under it is redrawn; null when it has nothing stable to go by. */
function selectorOf(el: HTMLElement): string | null {
  if (el.id) return `#${CSS.escape(el.id)}`;
  for (const { name, value } of el.attributes) {
    if (name.startsWith("data-")) return `[${name}="${value.replace(/["\\]/g, "\\$&")}"]`;
  }
  return null;
}

/** Whether a pointer event fell outside `box`. */
function outside(ev: PointerEvent, box: DOMRect): boolean {
  return ev.clientX < box.left || ev.clientX > box.right || ev.clientY < box.top || ev.clientY > box.bottom;
}

/**
 * Show `dialog` as a modal. It names itself, says which control takes focus (`autofocus`), closes
 * with a `<form method="dialog">` button, Escape or, with `closedby="any"`, a tap on the dimmed page
 * around it (done by hand where the browser lacks `closedby`). Closed, it leaves the page and focus
 * returns to whatever opened it, or to its replacement when a setting redrew the page meanwhile.
 */
export function openModal(dialog: HTMLDialogElement): void {
  const opener = document.activeElement instanceof HTMLElement && document.activeElement !== document.body ? document.activeElement : null;
  const reopen = opener && selectorOf(opener);
  if (dialog.getAttribute("closedby") === "any" && !("closedBy" in HTMLDialogElement.prototype)) {
    let pressedOutside = false;
    dialog.addEventListener("pointerdown", (ev) => (pressedOutside = outside(ev, dialog.getBoundingClientRect())));
    dialog.addEventListener("pointerup", (ev) => {
      if (pressedOutside && outside(ev, dialog.getBoundingClientRect())) dialog.close();
    });
  }
  dialog.addEventListener("close", () => {
    dialog.remove();
    if (opener?.isConnected) return;
    if (reopen) document.querySelector<HTMLElement>(reopen)?.focus();
  });
  document.body.appendChild(dialog);
  dialog.showModal();
}

/**
 * Asks for a second tap within 4 s before a destructive action (embedded viewers block
 * window.confirm()): true on the second tap. While armed the button's visible question is its
 * name, so its `aria-label` steps aside, and the live region reads the question.
 */
export function armed(tool: HTMLElement, question: string): boolean {
  if (tool.dataset.armed) return true;
  const resting = tool.innerHTML;
  const label = tool.getAttribute("aria-label");
  tool.dataset.armed = "1";
  tool.removeAttribute("aria-label");
  tool.textContent = question;
  tool.classList.add("armed");
  announce(question);
  setTimeout(() => {
    if (!tool.isConnected) return;
    delete tool.dataset.armed;
    tool.innerHTML = resting;
    if (label !== null) tool.setAttribute("aria-label", label);
    tool.classList.remove("armed");
    if (announcer().textContent === question) announce("");
  }, 4000);
  return false;
}

/** How long a passing status, such as "Enlace copiado", stays. */
export const STATUS_MS = 2000;
const statusTimers = new WeakMap<HTMLElement, ReturnType<typeof setTimeout>>();

/**
 * Show `message` in `region`, a visible `role="status"` element, which also reads it out. Without
 * `link` it clears after STATUS_MS; with it, the message stays and the link follows in a read-only
 * field, selected, for the reader to copy by hand.
 */
export function showStatus(region: HTMLElement, message: string, link?: string): void {
  clearTimeout(statusTimers.get(region));
  const shownLink = region.nextElementSibling;
  if (shownLink?.classList.contains("status-link")) shownLink.remove();
  region.textContent = message;
  if (link === undefined) {
    statusTimers.set(region, setTimeout(() => (region.textContent = ""), STATUS_MS));
    return;
  }
  const field = document.createElement("input");
  field.className = "status-link";
  field.readOnly = true;
  field.value = link;
  field.setAttribute("aria-label", "Enlace");
  region.after(field);
  field.focus();
  field.select();
}

export function reducedMotion(): boolean {
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

/** Longest announcement: the opening of a passage, not all of it — the reader goes on from the focus. */
const ANNOUNCE_CHARS = 280;

/**
 * A new passage is on screen: focus moves to it (so keyboard and screen-reader users start there,
 * not on a control of the previous page) and a polite live region reads its opening.
 */
export function arriveAt(root: ParentNode): void {
  const passage = root.querySelector<HTMLElement>("tw-passage");
  if (!passage) return;
  passage.tabIndex = -1;
  passage.focus({ preventScroll: true });
  announce((passage.textContent ?? "").replace(/\s+/g, " ").trim().slice(0, ANNOUNCE_CHARS));
}

/** Read `text` out through the page's polite live region. */
export function announce(text: string): void {
  announcer().textContent = text;
}

/** The page's one polite live region, outside #app so redrawing a page never removes it. */
function announcer(): HTMLElement {
  let region = document.getElementById("announcer");
  if (!region) {
    region = document.createElement("div");
    region.id = "announcer";
    region.className = "sr-only";
    region.setAttribute("aria-live", "polite");
    document.body.appendChild(region);
  }
  return region;
}
