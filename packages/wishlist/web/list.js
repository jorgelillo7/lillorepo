import { el, when, getJSON, post, showError, wireCancel } from "/common.js";
import { Failure, canRetry, failureKind, messageFor, refusal } from "/failure.js";
import { knownFilter, nameMatches } from "/match.js";

wireCancel();

const grid = document.getElementById("gifts");
const dialog = document.getElementById("reserveDialog");
const form = document.getElementById("reserveForm");
const nameInput = document.getElementById("reserveName");
let list = null;
let claims = new Map();
// False while the last read of who has what failed: no card may then look free.
let claimsKnown = false;
// What the alert is about, so a good read of the claims clears its own message and no other.
let notice = "";
let pending = null;

// The filters live in the address (?para=older&estado=libres&buscar=lego), so a link
// can open one brother's list straight away.
const STATUSES = [
  { id: "", label: "Todos" },
  { id: "libres", label: "Libres", test: (claim) => !claim },
  { id: "reservados", label: "Reservados", test: (claim) => claim && !claim.boughtAt },
  { id: "comprados", label: "Comprados", test: (claim) => claim?.boughtAt },
];
const params = new URLSearchParams(location.search);
const filter = {
  who: params.get("para") ?? "",
  kind: params.get("tipo") ?? "",
  status: params.get("estado") ?? "",
  name: params.get("buscar") ?? "",
};

function rememberedName() {
  try {
    return localStorage.getItem("wl-name") ?? "";
  } catch {
    return "";
  }
}

function say(what, error, retry = null) {
  const kind = error instanceof Failure ? error.kind : "server";
  showError(messageFor(what, kind), { retry: canRetry(what, kind) ? retry : null, reveal: what === "save" });
  notice = what;
}

function clearNotice() {
  showError("");
  notice = "";
}

/**
 * One change at a time. A new browser gets its token with its first reservation, so a
 * second one sent before that answer would belong to another token.
 */
async function act(path, body) {
  grid.inert = true;
  try {
    await change(path, body);
  } finally {
    grid.inert = false;
  }
}

/** A change: it either says it was saved by showing the new state, or says why it was not. */
async function change(path, body) {
  let response;
  try {
    response = await post(path, body);
  } catch (error) {
    say("save", error);
    return render();
  }
  if (response.ok) {
    clearNotice();
    return refresh();
  }
  // Cloudflare's refusals (429, 5xx) carry no JSON and nothing changed: the cards only
  // need drawing again so their buttons work. The Worker's own answers mean the list is stale.
  if (response.status === 429 || response.status >= 500) {
    say("save", new Failure(failureKind(response.status)));
    return render();
  }
  const { error } = await response.json().catch(() => ({}));
  const { message, reload } = refusal(error);
  showError(message, { reveal: true });
  notice = "save";
  await (reload ? open() : refresh());
}

function stateBlock(gift, claim) {
  if (!claimsKnown) {
    return [
      el("span", { class: "when" }, "Ahora no se sabe si alguien lo ha reservado."),
      el("button", { class: "button primary", type: "button", disabled: true }, "Lo regalo yo"),
    ];
  }
  if (!claim) {
    const button = el("button", { class: "button primary", type: "button" }, "Lo regalo yo");
    button.addEventListener("click", () => {
      pending = gift;
      document.getElementById("reserveGift").textContent = gift.title;
      nameInput.value = rememberedName();
      dialog.showModal();
    });
    return [button];
  }
  // The state itself is the sticker on the photo; here go the time and, for the
  // browser that reserved it, what it can do next.
  if (claim.boughtAt) {
    const parts = [el("span", { class: "when" }, `Comprado el ${when(claim.boughtAt)}`)];
    if (claim.mine) {
      const undo = el("button", { class: "button ghost", type: "button" }, "No lo he comprado");
      undo.addEventListener("click", async () => {
        const yes = await ask(gift, {
          title: "¿Aún no lo has comprado?",
          text: "Volverá a quedar reservado a tu nombre, sin comprar.",
          yes: "Sí, aún no lo he comprado",
        });
        if (!yes) return;
        undo.disabled = true;
        act("/api/unbought", { id: gift.id });
      });
      parts.push(undo);
    }
    return parts;
  }
  const parts = [el("span", { class: "when" }, `Reservado el ${when(claim.reservedAt)}`)];
  if (claim.mine) {
    const bought = el("button", { class: "button secondary", type: "button" }, "Ya lo he comprado");
    const release = el("button", { class: "button ghost", type: "button" }, "Ya no lo regalo");
    bought.addEventListener("click", async () => {
      const yes = await ask(gift, {
        title: "¿Ya lo has comprado?",
        text: "Se marcará como comprado y los demás lo verán así.",
        yes: "Sí, ya lo he comprado",
      });
      if (!yes) return;
      bought.disabled = release.disabled = true;
      act("/api/bought", { id: gift.id });
    });
    release.addEventListener("click", async () => {
      const yes = await ask(gift, {
        title: "¿Ya no lo regalas?",
        text: "Quedará libre para que lo regale otra persona.",
        yes: "Sí, dejarlo libre",
      });
      if (!yes) return;
      bought.disabled = release.disabled = true;
      act("/api/release", { id: gift.id });
    });
    parts.push(el("div", { class: "row" }, bought, release));
  }
  return parts;
}

const confirmDialog = document.getElementById("confirmDialog");

/** Ask before a change, in a big sheet with the gift's photo; resolves true on «yes». */
function ask(gift, { title, text, yes }) {
  document.getElementById("confirmTitle").textContent = title;
  document.getElementById("confirmGift").textContent = gift.title;
  document.getElementById("confirmPhoto").src = gift.photo;
  document.getElementById("confirmText").textContent = text;
  document.getElementById("confirmYes").textContent = yes;
  confirmDialog.returnValue = "";
  confirmDialog.showModal();
  return new Promise((resolve) => {
    confirmDialog.addEventListener(
      "close",
      () => {
        resolve(confirmDialog.returnValue === "confirm");
        confirmDialog.returnValue = "";
      },
      { once: true },
    );
  });
}

const recipientLabel = (id) => list.recipients?.find((recipient) => recipient.id === id)?.label;
const forWho = (gift) => !filter.who || gift.for === filter.who;
const ofKind = (gift) => !filter.kind || gift.category === filter.kind;
const inStatus = (gift, status) => !status.test || Boolean(status.test(claims.get(gift.id)));
// Without the claims every gift would count as free, so the state filter is set aside.
const currentStatus = () => (claimsKnown && STATUSES.find((s) => s.id === filter.status)) || STATUSES[0];
// Every count and every card goes through the name search first.
const searched = () => list.gifts.filter((gift) => nameMatches(gift.title, filter.name));

function buttons(container, kind, options, selected, count, choose, dots = true, favourites = null) {
  // The buttons are made anew on each change; the one in use keeps the keyboard's focus.
  const focused = container.contains(document.activeElement) ? document.activeElement.dataset.id : null;
  container.replaceChildren(
    ...options.map((option) => {
      const button = el(
        "button",
        {
          class: kind,
          type: "button",
          "data-id": option.id,
          "aria-pressed": String(option.id === selected),
          "data-state": dots && kind === "chip" ? option.id || "todos" : null,
        },
        dots && kind === "chip" && option.id ? el("span", { class: "dot", "aria-hidden": "true" }) : null,
        option.label,
        el("span", { class: "n" }, count(option)),
        favourites && favouriteCount(favourites(option)),
      );
      button.addEventListener("click", () => choose(option.id));
      return button;
    }),
  );
  if (focused != null) [...container.children].find((button) => button.dataset.id === focused)?.focus();
}

/** "★ 3" with a spoken label, or nothing when the filter has no favourites. */
function favouriteCount(n) {
  if (!n) return null;
  return el(
    "span",
    { class: "fav-n" },
    el("span", { "aria-hidden": "true" }, `★ ${n}`),
    el("span", { class: "visually-hidden" }, n === 1 ? ", 1 favorito" : `, ${n} favoritos`),
  );
}

function renderFilters() {
  const status = currentStatus();
  document.getElementById("statusLevel").hidden = !claimsKnown;
  const recipients = list.recipients ?? [];
  const gifts = searched();
  document.getElementById("whoLevel").hidden = recipients.length < 2;
  buttons(
    document.getElementById("whoFilter"),
    "segment",
    [{ id: "", label: "Ambos" }, ...recipients],
    filter.who,
    (option) => gifts.filter((g) => (!option.id || g.for === option.id) && ofKind(g) && inStatus(g, status)).length,
    (id) => setFilter({ who: id }),
    true,
    (option) =>
      gifts.filter((g) => g.featured && (!option.id || g.for === option.id) && ofKind(g) && inStatus(g, status)).length,
  );
  // Only the kinds this recipient has gifts of, so the row stays short; the chosen
  // one stays even when the other filters empty it, so it can be undone.
  const kinds = (list.categories ?? []).filter(
    (kind) => kind.id === filter.kind || gifts.some((g) => forWho(g) && g.category === kind.id),
  );
  document.getElementById("kindLevel").hidden = kinds.length < 2;
  buttons(
    document.getElementById("kindFilter"),
    "chip",
    [{ id: "", label: "Todos" }, ...kinds],
    filter.kind,
    (option) => gifts.filter((g) => forWho(g) && (!option.id || g.category === option.id) && inStatus(g, status)).length,
    (id) => setFilter({ kind: id }),
    false,
  );
  buttons(
    document.getElementById("statusFilter"),
    "chip",
    STATUSES,
    status.id,
    (option) => gifts.filter((g) => forWho(g) && ofKind(g) && inStatus(g, option)).length,
    (id) => setFilter({ status: id }),
  );
}

function setFilter(change) {
  Object.assign(filter, change);
  const query = new URLSearchParams();
  if (filter.who) query.set("para", filter.who);
  if (filter.kind) query.set("tipo", filter.kind);
  if (filter.status) query.set("estado", filter.status);
  if (filter.name.trim()) query.set("buscar", filter.name.trim());
  history.replaceState(null, "", query.size ? `?${query}` : location.pathname);
  render();
}

/** The occasion's look: colours and header icon by CSS, and the browser bar's colour. */
function applyTheme(theme) {
  document.documentElement.dataset.theme = theme ?? "navidad";
  const accent = getComputedStyle(document.documentElement).getPropertyValue("--accent").trim();
  if (accent) document.querySelector('meta[name="theme-color"]')?.setAttribute("content", accent);
}

// The first row is on screen at load: those photos load at once, and the first, the
// page's largest paint, ahead of the rest.
const EAGER = 4;

const CHECK = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m5 12.5 4.5 4.5L19 7.5"/></svg>';
const CLOCK = '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/></svg>';

/** The state as a sticker on the photo: what a glance at the grid should answer. */
function sticker(claim) {
  if (!claim) return null;
  const bought = Boolean(claim.boughtAt);
  const text = bought
    ? claim.mine ? "Lo has comprado tú" : "Comprado"
    : claim.mine ? "Lo has reservado tú" : "Reservado";
  const node = el("span", { class: `sticker ${bought ? "bought" : "reserved"}` }, text);
  // A fixed glyph from this file, never visitor text.
  node.insertAdjacentHTML("afterbegin", bought ? CHECK : CLOCK);
  return node;
}

function card(gift, index) {
  const claim = claims.get(gift.id);
  const photo = gift.photo;
  // With one recipient the label says nothing the page does not.
  const label = (list.recipients?.length ?? 0) > 1 ? recipientLabel(gift.for) : null;
  return el(
    "article",
    { class: ["gift", gift.featured && "featured", claim?.boughtAt && "done"].filter(Boolean).join(" ") },
    el(
      "div",
      { class: "media" },
      el(
        "a",
        { class: "photo", href: photo, target: "_blank", rel: "noopener" },
        el("img", {
          src: photo,
          alt: gift.title,
          ...(index >= EAGER ? { loading: "lazy" } : {}),
          ...(index === 0 ? { fetchpriority: "high" } : {}),
        }),
      ),
      gift.featured && el("span", { class: "ribbon" }, "★ Favorito"),
      sticker(claim),
    ),
    el(
      "div",
      { class: "body" },
      label && el("div", { class: "tags" }, el("span", { class: "tag" }, label)),
      el("h3", {}, gift.title),
      gift.detail && el("p", { class: "detail" }, gift.detail),
      gift.note && el("p", { class: "note" }, gift.note),
      el("div", { class: "state" }, stateBlock(gift, claim)),
    ),
  );
}

function render() {
  const status = currentStatus();
  const shown = searched().filter((gift) => forWho(gift) && ofKind(gift) && inStatus(gift, status));
  grid.replaceChildren(...shown.map(card));
  document.getElementById("empty").hidden = shown.length > 0;
  document.getElementById("shown").textContent =
    shown.length === 1 ? "Se muestra 1 regalo." : `Se muestran ${shown.length} regalos.`;
  renderFilters();
}

async function refresh() {
  try {
    const state = await getJSON("/api/state");
    claims = new Map(state.map((claim) => [claim.id, claim]));
    claimsKnown = true;
    if (notice === "claims") clearNotice();
  } catch (error) {
    claims = new Map();
    claimsKnown = false;
    say("claims", error, refresh);
  }
  render();
}

form.addEventListener("submit", (event) => {
  if (event.submitter?.value !== "confirm" || !pending) return;
  const name = nameInput.value.trim();
  try {
    if (name) localStorage.setItem("wl-name", name);
  } catch {
    // Private browsing: the name is simply not remembered.
  }
  act("/api/reserve", { id: pending.id, name });
  pending = null;
});

const search = document.getElementById("search");
search.value = filter.name;
search.addEventListener("input", () => setFilter({ name: search.value }));
// The phone keyboard's search key closes the keyboard; the list is already filtered.
search.addEventListener("keydown", (event) => {
  if (event.key === "Enter") search.blur();
});

async function open() {
  try {
    list = await getJSON("/api/list");
  } catch (error) {
    say("list", error, open);
    return;
  }
  if (notice === "list") clearNotice();
  // An old link may name someone who is no longer on the list, with no filter on show to undo it.
  filter.who = knownFilter(filter.who, list.recipients);
  filter.kind = knownFilter(filter.kind, list.categories);
  document.getElementById("title").textContent = list.title;
  applyTheme(list.theme);
  document.getElementById("subtitle").textContent = list.subtitle ?? "";
  document.title = list.title;
  document.querySelector(".filters").hidden = false;
  await refresh();
}

await open();
