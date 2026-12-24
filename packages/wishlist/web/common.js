import { Failure, failureKind } from "/failure.js";

// Helpers shared by the list and the admin page. Everything a visitor typed is set
// with textContent, never as HTML.

/** Build an element with attributes and children (strings become text nodes). */
export function el(tag, attributes = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (value === false || value == null) continue;
    if (name === "class") node.className = value;
    else node.setAttribute(name, value === true ? "" : value);
  }
  for (const child of children.flat()) {
    if (child == null || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

const WHEN = new Intl.DateTimeFormat("es-ES", {
  day: "numeric",
  month: "short",
  hour: "2-digit",
  minute: "2-digit",
  timeZone: "Europe/Madrid",
});

/** "9 nov, 18:42" in Spain's time, whatever the viewer's zone. */
export const when = (iso) => (iso ? WHEN.format(new Date(iso)) : "");

// Paths resolve against the origin, not the page address: a page opened as
// https://user:pass@host/admin would otherwise make fetch refuse every call.
const at = (path) => new URL(path, location.origin);

/** fetch that throws a `Failure("offline")` when no answer comes back at all. */
async function send(url, init) {
  try {
    return await fetch(at(url), init);
  } catch {
    throw new Failure("offline");
  }
}

/** A GET read as JSON; throws a `Failure` of the kind that went wrong. */
export async function getJSON(url) {
  const response = await send(url, { cache: "no-store" });
  if (!response.ok) throw new Failure(failureKind(response.status));
  try {
    return await response.json();
  } catch {
    throw new Failure("server");
  }
}

/** A POST: the answer, whatever its status; throws a `Failure("offline")` when none comes. */
export async function post(url, body) {
  return send(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

/** POST a JPEG as the raw body; a Blob gives the request its length. */
export async function postPhoto(url, blob) {
  return send(url, { method: "POST", headers: { "Content-Type": "image/jpeg" }, body: blob });
}

/**
 * «Cancelar» in a sheet with a form. It is no submit button: the first one of those is
 * what Enter presses, and Enter in a text field has to save.
 */
export function wireCancel() {
  for (const button of document.querySelectorAll("[data-close]")) {
    button.addEventListener("click", () => button.closest("dialog").close("cancel"));
  }
}

export function plural(count, one, many) {
  return `${count} ${count === 1 ? one : many}`;
}

/**
 * Say what went wrong in the page's alert, or clear it with "". The alert stays in the
 * page and only its text changes, which is what screen readers announce reliably; an
 * empty one is not drawn. `retry` adds a button beside it; `reveal` scrolls it into
 * view for a failure of something the visitor tapped far down the page.
 */
export function showError(message, { retry = null, reveal = false } = {}) {
  const box = document.getElementById("error");
  const again = document.getElementById("retry");
  box.textContent = message;
  again.hidden = !message || !retry;
  again.onclick = retry;
  if (message && reveal) box.scrollIntoView({ block: "center" });
}
