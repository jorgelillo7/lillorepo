// The page: the way in, and one screen per table that follows the round. Everything a guest
// typed reaches the page as text nodes, never as HTML.

import { COUNTS_AS, DRINK, DRINKS, OTHER, OTHERS, PASS, isOddLine, mixed } from "./drinks.js";
import { backIcon, bellIcon, capArt, drinkColour, drinkIcon, photoArt } from "./icons.js";
import { accounts, billOf, billShares, keyOf, lineName, lineShares, linesOf, moveOrder, order, orderMark, owing, paidMark, potOf, pricesFit, roundsOf, samePayment, settle, shares, toReview, usual } from "./money.js";
import { allowed, canRing, forgetAddress, hushBell, needsHomeScreen, pushAddress, refused, rememberTable } from "./bell.js";
import { MOST, amountFault, euros, parseEuros } from "./euros.js";
import { QUESTIONS, STEPS, WAYS, story } from "./help.js";
import { Failed, follow, glance, openTable } from "./sync.js";
import { dayOf, initials, keep, sorted, summary, titleOf } from "./tables.js";

const app = document.getElementById("app");
const sheet = document.getElementById("sheet");
const sheetBody = document.getElementById("sheet-body");
const toast = document.getElementById("toast");
const said = document.getElementById("said");
const saidInSheet = document.getElementById("said-sheet");
const shout = document.getElementById("shout");

const FACES = ["#ffb627", "#5cc8ff", "#ff9fbe", "#c5e04a", "#cbbcff", "#ff8a6b", "#8fe3ff", "#e8b679"];

let table = null;
let state = null;
let link = "";
/** The folded parts that are open, which a redraw must not close. */
const unfolded = new Set();
/** Whether I am choosing again although I have already answered. */
let changing = false;
let sheetView = null;
let lastRound = null;
let seatedBefore = false;

/** An element with its properties and children; strings become text. */
function h(tag, props = {}, ...children) {
  const element = document.createElement(tag);
  for (const [name, value] of Object.entries(props ?? {})) {
    if (value === undefined || value === false || value === null) continue;
    if (name === "on") element.addEventListener(tag === "form" ? "submit" : "click", value);
    else if (name === "class") element.className = value;
    else if (name === "key") element.dataset.key = value;
    else element.setAttribute(name, value === true ? "" : value);
  }
  element.append(...children.flat(Infinity).filter((child) => child !== null && child !== undefined && child !== false));
  return element;
}

const storage = {
  get(key, otherwise) {
    try {
      return JSON.parse(localStorage.getItem(key)) ?? otherwise;
    } catch {
      return otherwise;
    }
  },
  set(key, value) {
    try {
      localStorage.setItem(key, JSON.stringify(value));
    } catch {
      // A private window without storage: only the shortcuts are lost.
    }
  },
};

/* ---- What is known about the table ---- */

const nameOf = (id) => state.people.find((person) => person.id === id)?.name ?? "";
const title = () => titleOf(state.name, state.people[0]?.name ?? "");
const here = () => state.people.filter((person) => !person.gone);
const liveRounds = () => state.rounds.filter((round) => round.state !== "void");
const current = () => liveRounds().at(-1);
const drinkName = (pick) => (pick.d === PASS ? "Pasa" : (pick.t ?? DRINK.get(pick.d)?.one ?? "Otra cosa"));
const lineText = (round) => order(round).map(({ count, name }) => `${count} ${name}`).join(", ");
const list = (names) => new Intl.ListFormat("es", { type: "conjunction" }).format(names);

/* ---- Messages ---- */

/** The site's allowance starts again at midnight UTC, said in the phone's own time. */
function backAt() {
  const next = new Date();
  next.setUTCHours(24, 0, 0, 0);
  const hour = next.toLocaleTimeString("es-ES", { hour: "numeric", minute: "2-digit" });
  return `${hour.startsWith("1:") ? "la" : "las"} ${hour}`;
}

const REASONS = {
  offline: "No se ha enviado. ¿Hay cobertura?",
  busy: "Habéis pulsado todos a la vez. Prueba otra vez.",
  "name-taken": "Ese nombre ya está en la mesa. ¿Eres tú? Búscate en la lista.",
  name: "Escribe un nombre.",
  full: "En la mesa ya no cabe nadie más.",
  round: "Esa ronda se ha anulado.",
  rounds: "Más rondas no, que mañana madrugas. Abrid otra mesa.",
  drink: "Escribe qué quieres.",
  cents: "Revisa el importe.",
  "too-much": `Como mucho, ${MOST / 100} € en total.`,
  payer: "Di quién paga.",
  billed: "Esa ronda ya está en una cuenta. Deshaz la cuenta para cambiarla.",
  "debt-changed": "Las cuentas acaban de cambiar. Mira cómo han quedado.",
  "no-rounds": "No queda ninguna ronda por pagar: mira las cuentas.",
  people: "Di quién pone.",
  puts: "En el bote no caben más apuntes.",
  "pot-closed": "El bote ya está repartido.",
  "pot-gone": "Ya no hay bote. Di quién paga.",
  "pot-changed": "Alguien acaba de apuntar dinero en el bote. Mira cómo ha quedado.",
  link: "Ese no es el enlace de una mesa.",
  lines: "Revisa los precios: hay algo que no cuadra.",
  "lines-total": "Los precios no suman la cuenta. Corrígelos, o reparte la diferencia.",
  "ticket-gone": "Han cambiado las rondas y el ticket ya no vale para estas. Haz otra foto, o pon los precios a mano.",
  "ticket-prices": "Antes de pagar, mira los precios del ticket y dale a «Listo».",
  "ticket-gap": "Falta una respuesta sobre el ticket. Elige una de estas.",
  "too-many-lines": "En la mesa ya no caben más precios. Apunta solo el total.",
  "paid-already": "Acaban de apuntar quién pagó. Cierra para verlo, o dale otra vez para cambiarlo.",
  "over-prices": "Ese total no cuadra con los precios que ha puesto otra persona. Cierra para verlos; si le das otra vez, se quitan los precios que puso.",
  "order-changed": "Acaba de cambiar un pedido. Mira los precios otra vez.",
  "round-new": "Hay otra ronda sin pagar. Si entra en esta cuenta, márcala.",
  "round-gone": "Una de estas rondas ya está pagada o anulada. Mira cuáles quedan.",
  "which-rounds": "Marca al menos una ronda.",
  "who-had": "Di quién lo ha tomado.",
  what: "Escribe qué es.",
  "no-bill": "Esa cuenta se ha deshecho.",
  bell: "Este móvil no deja activar los avisos ahora.",
  address: "Este navegador no sirve para avisarte.",
  "day-over": `Hoy hemos llegado al tope. Vuelve a funcionar a ${backAt()}.`,
  "too-many-tables": "Hoy ya no caben más mesas nuevas. Si alguien del grupo ya tiene una, entra con su enlace.",
};

/** The same, for whoever has closed the sheet it speaks of. */
const REASONS_AWAY = {
  ...REASONS,
  "paid-already": "Otra persona ha apuntado quién pagó, y lo tuyo no se ha guardado.",
  "order-changed": "Ha cambiado un pedido, y lo que mandaste no se ha guardado.",
};

/**
 * What did not reach the server, to be sent again by hand or as soon as it answers.
 * @type {{ reason: string, retry: (byHand: boolean) => void, about: string, since: number } | null}
 */
let unsent = null;
/** After this it is not sent by itself: the table has moved on, and only whoever tapped knows if it still holds. */
const FRESH_TAP = 2 * 60 * 1000;
let taps = 0;
/** The last tap about each thing, by its number: one before it that fails late is not worth keeping. */
const latest = new Map();
let toastTimer = 0;

/** What is wrong with something typed, which is said beside its field. */
const TYPED = ["name", "name-taken", "drink", "cents", "too-much", "link", "what"];

/** Says under its field what is wrong with it, until something else is typed there. */
function wrong(input, reason) {
  const id = `${input.id}-wrong`;
  const described = input.getAttribute("aria-describedby");
  document.getElementById(id)?.remove();
  const text = h("p", { class: "wrong", id }, REASONS[reason]);
  input.closest(".field, .price").append(text);
  input.setAttribute("aria-invalid", "true");
  if (!described?.split(" ").includes(id)) input.setAttribute("aria-describedby", [id, described].filter(Boolean).join(" "));
  input.addEventListener(
    "input",
    () => {
      text.remove();
      input.removeAttribute("aria-invalid");
      const rest = (input.getAttribute("aria-describedby") ?? "").split(" ").filter((one) => one && one !== id);
      if (rest.length) input.setAttribute("aria-describedby", rest.join(" "));
      else input.removeAttribute("aria-describedby");
    },
    { once: true },
  );
  if (document.activeElement === input) say(REASONS[reason]);
  else input.focus();
}

function complain(reason, input = null) {
  if (input && TYPED.includes(reason)) return wrong(input, reason);
  // An order that was not sent matters more than knowing the network is down.
  if (reason === "offline-news" && unsent) return;
  show(reason);
}
/** Good news in the same place, with a way back. */
function tell(text, undo) {
  (sheet.open ? sheet : document.body).append(toast);
  toast.classList.add("good");
  toast.replaceChildren(...[h("p", {}, `✓ ${text}`), undo && h("button", { type: "button", on: undo }, "Deshacer")].filter(Boolean));
  clearTimeout(toastTimer);
  toastTimer = setTimeout(dismiss, 8000);
}
/** `reopen` gives the sheet it speaks of, when it is no longer open. */
function show(reason, retry = false, reopen = null) {
  const seeIt = () => {
    const view = reopen();
    dismiss();
    if (view) openSheet(view);
  };
  toast.classList.remove("good");
  (sheet.open ? sheet : document.body).append(toast);
  toast.replaceChildren(
    ...[
      h("p", {}, (reopen ? REASONS_AWAY : REASONS)[reason] ?? "Algo ha fallado. Prueba otra vez."),
      retry && h("button", { type: "button", on: () => resend(true) }, "Reintentar"),
      reopen && h("button", { type: "button", on: seeIt }, "Verlo"),
      h("button", { type: "button", class: "close", "aria-label": "Cerrar aviso", on: retry ? hush : dismiss }, "✕"),
    ].filter(Boolean),
  );
  clearTimeout(toastTimer);
  if (!retry && !reopen && !["offline-news", "day-over"].includes(reason)) toastTimer = setTimeout(dismiss, 8000);
}
/** Takes a message away; what is still to be sent comes back in its place. */
function dismiss() {
  clearTimeout(toastTimer);
  toast.replaceChildren();
  if (unsent) show(unsent.reason, true);
}
function hush() {
  clearTimeout(toastTimer);
  unsent = null;
  toast.replaceChildren();
}
function resend(byHand = false) {
  const kept = unsent;
  hush();
  kept?.retry(byHand);
}
/** Read out by a screen reader, from inside the sheet when one is open: the rest is inert. */
const say = (text) => {
  (sheet.open ? saidInSheet : said).textContent = text;
};
let sayTimer = 0;
/** Reads a line of the page out once the typing stops, not at every digit. */
function sayLater(line) {
  clearTimeout(sayTimer);
  sayTimer = setTimeout(() => line.isConnected && say(line.textContent), 1000);
}
/** The field of the form a button sends, when it has only one. */
const fieldOf = (button) => {
  const inputs = button?.form?.querySelectorAll("input") ?? [];
  return inputs.length === 1 ? inputs[0] : null;
};

/**
 * Runs a request behind a button: the button waits with it, and a request that did not arrive
 * is offered again exactly as it was, so it can never count twice. `about` names what it
 * changes: a later request about the same thing takes the place of the one not sent. `again` is
 * the tap being sent once more: when it was made, its number and the sheet it was made in.
 */
async function run(button, request, then, about = "", again = null) {
  if (button?.getAttribute("aria-busy") === "true") return;
  button?.setAttribute("aria-busy", "true");
  if (unsent?.about === about) hush();
  const tap = again ?? { since: Date.now(), number: ++taps, view: sheetView };
  if (!again) latest.set(about, tap.number);
  try {
    const answer = await request();
    if (!unsent) hush();
    // One made in a sheet and sent again later does not close whatever is open by then.
    if (!again || !tap.view || tap.view === sheetView) then?.(answer);
  } catch (error) {
    if (!(error instanceof Failed)) {
      complain("unknown");
      throw error;
    }
    if (error.reason === "table") return gone();
    if (error.reason === "not-seated") return renderJoin();
    if (["offline", "busy"].includes(error.reason)) {
      if (latest.get(about) !== tap.number) return;
      unsent = { reason: error.reason, about, since: tap.since, retry: (byHand) => run(button, request, then, about, byHand ? { ...tap, since: Date.now() } : tap) };
      show(error.reason, true);
    } else if (tap.view !== sheetView && tap.view?.reopen?.()) show(error.reason, false, tap.view.reopen);
    else complain(error.reason, fieldOf(button));
  } finally {
    button?.removeAttribute("aria-busy");
  }
}

/** Sends one action of the table from the button that was pressed. */
function send(event, type, more = {}, then) {
  const action = { id: crypto.randomUUID(), type, ...more };
  const about = [type, more.round, more.person, more.from, more.to, more.payment, more.put, more.bill, more.name].join();
  return run(event?.currentTarget?.tagName === "BUTTON" ? event.currentTarget : event?.submitter, () => table.act(action), then, about);
}

/* ---- Pieces ---- */

const face = (person) => {
  const circle = h("span", { class: "face", "aria-hidden": true }, initials(person.name, state.people.map(({ name }) => name)));
  circle.style.background = FACES[person.id % FACES.length];
  return circle;
};

function drinkButton(id, label, pressed, on) {
  const button = h("button", { type: "button", class: "drink", key: `drink-${id}`, "aria-pressed": String(pressed), on }, drinkIcon(id), h("span", {}, label));
  button.style.background = drinkColour(id);
  return button;
}

/** A part kept folded until somebody wants it. */
function fold(key, title, ...children) {
  const part = h("details", { class: "fold", open: unfolded.has(key) }, h("summary", { key: `fold-${key}` }, title), h("div", { class: "stack" }, children));
  part.addEventListener("toggle", () => (part.open ? unfolded.add(key) : unfolded.delete(key)));
  return part;
}

const stickerOf = (pick) => (pick.d === PASS ? null : drinkIcon(keyOf(pick), "glass sticker"));

/** Every drink, for `person` in `round`; `then` runs once the server has it. */
function drinkMenu(round, person, then) {
  const now = round.picks[person]?.d;
  const choose = (event, pick) => send(event, "pick", { round: round.n, person, ...pick }, then);
  return [
    h(
      "div",
      { class: "menu", role: "group", "aria-label": "Bebidas" },
      DRINKS.map(({ id, one, kinds }) => drinkButton(id, one, now === id, (event) => (kinds ? openSheet(whichSheet(id, round, person, then)) : choose(event, { d: id })))),
      drinkButton(OTHER, "Otra cosa", now === OTHER, () => openSheet(whichSheet(OTHER, round, person, then))),
      h("button", { type: "button", class: "drink pass", key: "pass", "aria-pressed": String(now === PASS), on: (event) => choose(event, { d: PASS }) }, person === state.me ? "Esta la paso" : "Esta la pasa"),
    ),
  ];
}

/* ---- Sheets ---- */

/**
 * `live` follows the table; `keep` stays open when somebody calls a round, for what is being typed,
 * and `follow` hears of each change to the table. `at` is the heading it opens at, when it is not the top.
 * @param {{ title: string, at?: string, live?: boolean, keep?: boolean, follow?: () => void, leave?: () => void, body: () => (Node | null)[] }} view
 */
function openSheet(view) {
  if (sheetView !== view) sheetView?.leave?.();
  sheetView = view;
  if (!unsent) hush();
  drawSheet();
  if (sheet.open) document.getElementById("sheet-title").focus();
  else {
    opener = document.activeElement?.dataset.key;
    sheet.showModal();
  }
  if (unsent) dismiss();
  sheet.scrollTop = 0;
  if (view.at) {
    const heading = document.getElementById(view.at);
    heading.focus({ preventScroll: true });
    heading.scrollIntoView({ behavior: "instant" });
  }
}
/** The control that opened the sheet, which may have been drawn again since. */
let opener;

function drawSheet() {
  keepFocus(sheetBody, [
    h(
      "div",
      { class: "head" },
      h("h1", { id: "sheet-title", tabindex: "-1", autofocus: true }, sheetView.title),
      h("button", { type: "button", class: "close", key: "close", "aria-label": "Cerrar", on: () => sheet.close() }, "✕"),
    ),
    ...sheetView.body(),
  ]);
}

const closeSheet = () => sheet.close();
sheet.addEventListener("close", () => {
  sheetView?.leave?.();
  dropPhoto();
  sheetView = null;
  sheetBody.replaceChildren();
  saidInSheet.textContent = "";
  document.body.append(toast);
  if (document.activeElement === document.body) {
    ((opener && app.querySelector(`[data-key="${CSS.escape(opener)}"]`)) ?? app.querySelector("main"))?.focus({ preventScroll: true });
  }
});
if (!("closedBy" in HTMLDialogElement.prototype)) {
  let outside = false;
  const beyond = (event) => event.target === sheet && event.clientY < sheet.getBoundingClientRect().top;
  sheet.addEventListener("pointerdown", (event) => (outside = beyond(event)));
  sheet.addEventListener("pointerup", (event) => outside && beyond(event) && sheet.close());
}

const whatsApp = (text) => `https://wa.me/?text=${encodeURIComponent(text)}`;

const inviteSheet = () => ({
  title: "Que entre todo el mundo",
  body() {
    const text = `🍻 ¡Mesa abierta! Entra y pide desde tu móvil: ${link}`;
    const code = h("div");
    import("./qr.js").then(({ qrCode }) => code.replaceWith(qrCode(link)));
    return [
      h("p", {}, "Pasa el enlace al grupo o que apunten al código con la cámara. No hay que instalar nada."),
      code,
      h("a", { class: "button main", href: whatsApp(text), target: "_blank", rel: "noreferrer" }, "Enviar por WhatsApp"),
      h(
        "button",
        {
          type: "button",
          class: "wide",
          async on(event) {
            const button = event.currentTarget;
            try {
              await navigator.clipboard.writeText(link);
              button.textContent = "Copiado";
              say("Enlace copiado");
              setTimeout(() => (button.textContent = "Copiar el enlace"), 3000);
            } catch {
              button.replaceWith(h("p", { class: "muted" }, link));
            }
          },
        },
        "Copiar el enlace",
      ),
    ];
  },
});

/** Which soft drink, which spirit or which other thing: the usual ones in one tap, or written. */
const whichSheet = (id, round, person, then) => ({
  title: id === OTHER ? (person === state.me ? "¿Qué quieres?" : `¿Qué quiere ${nameOf(person)}?`) : `¿Qué ${DRINK.get(id).one.toLocaleLowerCase("es")}?`,
  body() {
    const now = round.picks[person]?.d === id ? round.picks[person].t : undefined;
    const { kinds, mixers } = DRINK.get(id) ?? {};
    const common = id === OTHER ? OTHERS : kinds.map((t) => ({ t }));
    const done = () => {
      closeSheet();
      then?.();
    };
    const choose = (event, pick) => send(event, "pick", { round: round.n, person, d: id, ...pick }, done);
    let as = COUNTS_AS[0];
    const input = h("input", { id: "other", maxlength: 32, autocomplete: "off", enterkeyhint: "send", placeholder: id === OTHER ? "Lo que sea" : "Otro" });
    if (now && !mixers && !common.some(({ t }) => t === now)) input.value = now;
    const LIKE = { refresco: "Un refresco", cana: "Una caña", cubata: "Un cubata" };
    const likes = COUNTS_AS.map((like) =>
      h(
        "button",
        {
          type: "button",
          class: "pick-one",
          "aria-pressed": String(like === as),
          on(event) {
            as = like;
            for (const button of likes) button.setAttribute("aria-pressed", String(button === event.currentTarget));
          },
        },
        LIKE[like],
      ),
    );
    /** `art` gives the key of each one's drawing; without it they have none. */
    const group = (label, names, isOn, on, art) => {
      const buttons = names.map((name) => {
        const button = h("button", { type: "button", class: "kind", "aria-pressed": String(isOn(name)), on: (event) => on(event, name, buttons) }, art && drinkIcon(art(name.toLocaleLowerCase("es"))), h("span", {}, name));
        button.style.background = drinkColour(id);
        return button;
      });
      return h("div", { class: "kinds", role: "group", "aria-label": label }, buttons);
    };
    /** One of each: the second tap orders, whichever row it is on. */
    const mix = () => {
      const chosen = { spirit: kinds.find((name) => now?.startsWith(`${name} con `)), mixer: mixers.find((name) => now?.endsWith(mixed("", name))) };
      const half = (which) => (event, name, buttons) => {
        chosen[which] = name;
        for (const button of buttons) button.setAttribute("aria-pressed", String(button === event.currentTarget));
        if (chosen.spirit && chosen.mixer) choose(event, { t: mixed(chosen.spirit, chosen.mixer) });
      };
      return [
        h("h2", {}, "¿De qué?"),
        group("Alcohol", kinds, (name) => now?.startsWith(`${name} con `), half("spirit")),
        h("h2", {}, "¿Con qué?"),
        group("Mezcla", mixers, (name) => now?.endsWith(mixed("", name)), half("mixer"), (name) => `refresco:${/^(limón|naranja)$/.test(name) ? `fanta ${name}` : name}`),
      ];
    };
    return [
      ...(mixers ? mix() : [group("Los de siempre", common.map(({ t }) => t), (name) => name === now, (event, name) => choose(event, common.find(({ t }) => t === name)), (name) => `${id}:${name}`)]),
      h(
        "form",
        {
          on(event) {
            event.preventDefault();
            if (!input.value.trim()) return complain("drink", input);
            choose(event, { t: input.value, as });
          },
        },
        h("div", { class: "field" }, h("label", { for: "other" }, "O escríbelo"), h("div", { class: "write" }, input, h("button", { class: "main" }, "Pedir"))),
        id === OTHER && state.byDrink && [h("p", { class: "label", id: "like" }, "Cuesta más o menos como…"), h("div", { class: "chips", role: "group", "aria-labelledby": "like" }, likes)],
      ),
      id !== OTHER && h("button", { type: "button", class: "link", on: (event) => choose(event, {}) }, "Me da igual"),
    ];
  },
});

/** Orders for somebody else, in the open round or in one already closed. */
const orderFor = (n, person, back) => ({
  title: `¿Qué quiere ${nameOf(person)}?`,
  live: true,
  body() {
    const round = state.rounds.find((one) => one.n === n);
    return [
      ...drinkMenu(round, person, back ? () => openSheet(back()) : closeSheet),
      person !== state.me && round.state === "open" && h("button", { type: "button", class: "link", key: "went", on: (event) => send(event, "gone", { person, gone: true }, closeSheet) }, "Se ha ido"),
    ];
  },
});

const addSheet = (n) => ({
  title: "Alguien sin móvil",
  body() {
    const input = h("input", { id: "guest", maxlength: 20, autocomplete: "off", enterkeyhint: "next", placeholder: "Cómo se llama" });
    return [
      h("p", {}, "Pide tú por quien no tenga la app a mano. Se queda en la mesa para las siguientes rondas."),
      h(
        "form",
        {
          on(event) {
            event.preventDefault();
            send(event, "add", { name: input.value }, ({ people }) => openSheet(orderFor(n, (people.findLast(({ name }) => name === input.value.trim()) ?? people.at(-1)).id)));
          },
        },
        h("div", { class: "field" }, h("label", { for: "guest" }, "Nombre"), input),
        h("button", { class: "main" }, "Elegir bebida"),
      ),
    ];
  },
});

/* ---- Being told of a round ---- */

/** Asks to be rung; `quiet` when the phone had already said yes, at another table. */
async function ringMe(event, quiet = false) {
  let where = null;
  try {
    where = await pushAddress();
  } catch {
    if (!quiet) complain("bell");
    return;
  }
  if (!where) return draw();
  const action = { id: crypto.randomUUID(), type: "bell", address: where };
  if (quiet) return table.act(action).catch(() => {});
  storage.set("bell", true);
  return run(event?.target, () => table.act(action), () => say("Te avisaremos de cada ronda"));
}

function stopRinging(event) {
  storage.set("bell", false);
  forgetAddress().catch(() => {});
  return send(event, "bell", { address: null });
}

const homeScreenSheet = () => ({
  title: "Avisos en el iPhone",
  body: () => [
    h("p", {}, "El iPhone solo deja avisar a las páginas que están en la pantalla de inicio."),
    h("ol", { class: "steps" }, h("li", {}, "Abre esta página en Safari y toca Compartir."), h("li", {}, "Elige «Añadir a pantalla de inicio»."), h("li", {}, "Ábrela desde el icono, toca tu nombre en la lista y luego «Avísame de las rondas».")),
    h("button", { type: "button", class: "main", on: closeSheet }, "Entendido"),
  ],
});

const helpArt = (art) => (art === "cap" ? capArt() : art === "ticket" ? photoArt() : drinkIcon(art, "glass sticker"));

/** How it all works; `at` opens it further down and `back` returns to where it was asked for. */
const helpSheet = (at, back) => ({
  title: "Cómo funciona",
  at,
  body: () => [
    h("h2", {}, "La ronda, en cuatro pasos"),
    h("ol", { class: "steps", role: "list" }, STEPS.map(({ art, title, text }) => h("li", {}, helpArt(art), h("span", {}, h("strong", {}, title), " ", text)))),
    h("h2", { id: "help-sums", tabindex: "-1" }, "Cómo se hacen las cuentas"),
    h("ul", { class: "ways", role: "list" }, WAYS.map(([way, text]) => h("li", {}, h("strong", {}, way), " ", text))),
    h("section", { class: "example", "aria-labelledby": "help-example" }, h("h3", { id: "help-example" }, "Un ejemplo"), story().map((text) => h("p", {}, text))),
    h("h2", { id: "help-asked" }, "Preguntas"),
    h("div", { class: "folds", role: "group", "aria-labelledby": "help-asked" }, QUESTIONS.map(({ key, ask, answer }) => fold(`help-${key}`, ask, h("p", {}, answer)))),
    back && h("button", { type: "button", class: "main", key: "help-back", on: back }, "Volver a las cuentas"),
  ],
});
const helpLink = (text) => h("button", { type: "button", class: "link", key: "help", on: () => openSheet(helpSheet()) }, text);

/** The offer to be told, only for whoever can be and has not chosen yet. */
function bellOffer() {
  if (state.bell || refused()) return null;
  if (canRing) return h("button", { type: "button", class: "bell", key: "bell", on: ringMe }, bellIcon(), "Avísame de las rondas");
  if (needsHomeScreen) return h("button", { type: "button", class: "link", key: "bell", on: () => openSheet(homeScreenSheet()) }, "¿Quieres que te avise de las rondas?");
  return null;
}

/* ---- How the bill is shared ---- */

/** In words, how `round` is shared; with `cents`, what comes to each one. */
function splitText(round, cents) {
  const { parts, total } = shares(state, cents === undefined ? round : { ...round, cents });
  const passing = state.people.filter((person) => round.picks[person.id]?.d === PASS).map((person) => person.name);
  const others = passing.length === 0 ? "" : passing.length === 1 ? ` ${passing[0]} pasa y no paga.` : ` ${list(passing)} pasan y no pagan.`;
  if (parts.size === 1) return `Solo bebe ${nameOf([...parts.keys()][0])}.${others}`;
  if (state.byDrink) {
    return `Cada uno según lo que bebe: ${list([...parts].map(([id, part]) => `${nameOf(id)}, ${euros(part)}`))}.${others}`;
  }
  return `A partes iguales entre los ${parts.size} que beben: ${total % parts.size ? "unos " : ""}${euros(Math.floor(total / parts.size))} cada uno.${others}`;
}

const PAID_WARNING = "Ojo: cambia también el reparto de las rondas anteriores, y ya hay pagos hechos.";

const splitSheet = (back) => ({
  title: "¿Cómo repartimos?",
  live: true,
  body() {
    const option = (byDrink, title, text) =>
      h(
        "button",
        { type: "button", class: "option", key: `split-${byDrink}`, "aria-pressed": String(state.byDrink === byDrink), on: (event) => send(event, "split", { byDrink }) },
        h("strong", {}, title),
        h("span", {}, text),
      );
    return [
      option(false, "A partes iguales", "Cada ronda, entre los que beben."),
      option(true, "Cada uno lo suyo", "El cubata paga más que el refresco. A ojo, con precios aproximados."),
      h("p", { class: "muted" }, "Para que salga exacto, pon los precios del bar: en esa ronda cada uno paga justo lo suyo, elijas lo que elijas aquí."),
      realPrices(() => splitSheet(back)),
      state.payments.length > 0 && h("p", { class: "down" }, PAID_WARNING),
      state.byDrink && h("button", { type: "button", class: "wide", key: "prices", on: () => openSheet(pricesSheet(() => splitSheet(back))) }, "Precios a ojo"),
      h("button", { type: "button", class: "main", key: "split-done", on: () => (back ? openSheet(back()) : closeSheet()) }, "Listo"),
    ];
  },
});

const POT = "pot";
const potOpen = () => state.pot !== null && !state.pot.closed;
/** What the server takes for the payer chosen in a form. */
const paidBy = (payer) => (payer === POT ? { pot: true } : { payer });

/** What is left in the pot, in words, after paying `cents` more. */
function leftText(cents = 0) {
  const { left, estimated } = potOf(state);
  const after = left - cents;
  if (after < 0) return `El bote no llega: ${state.pot.keeper === state.me ? "pones tú" : `pone ${nameOf(state.pot.keeper)}`} ${euros(-after)}.`;
  return `Quedan ${estimated ? "unos " : ""}${euros(after)} en el bote.`;
}

/** Who pays: the pot, me in one tap, or somebody else from the list. `get` is null until it is said. */
function payerField(initial, onChange) {
  let payer = initial;
  const others = state.people.filter((person) => person.id !== state.me);
  const chips = others.map((person) =>
    h("button", { type: "button", class: "pick-one", "aria-pressed": String(person.id === payer), on: () => choose(person.id) }, face(person), h("span", {}, person.name)),
  );
  const list = h("div", { class: "chips", role: "group", "aria-label": "Quién paga" }, chips);
  const me = h("button", { type: "button", class: "pick-one half", on: () => choose(state.me) }, "Pago yo");
  const pot = potOpen() && h("button", { type: "button", class: "pick-one half", on: () => choose(POT) }, "El bote");
  const other = h("button", { type: "button", class: "pick-one half", on: () => (choose(null), (list.hidden = false), other.setAttribute("aria-pressed", "true")) }, "Paga otra persona");
  function choose(id) {
    payer = id;
    me.setAttribute("aria-pressed", String(id === state.me));
    if (pot) pot.setAttribute("aria-pressed", String(id === POT));
    other.setAttribute("aria-pressed", String(id !== null && id !== state.me && id !== POT));
    list.hidden = id === null || id === state.me || id === POT;
    chips.forEach((chip, i) => chip.setAttribute("aria-pressed", String(others[i].id === id)));
    onChange?.();
  }
  choose(initial);
  return { node: h("div", { class: "stack" }, h("div", { class: "halves", role: "group", "aria-label": "Quién paga" }, pot, me, others.length > 0 && other), list), get: () => payer };
}

/* ---- What the bar charged ---- */

/**
 * What is being noted of a round or a bill, kept while the page stays open so that a sheet closed
 * by mistake loses nothing. `text` of a line is its price as typed: of one, or of all with `whole`;
 * `uid` tells it from the others wherever it is on the page.
 */
const drafts = new Map();
let lineCount = 0;

/** What a draft starts from: once it changes, what was typed over it no longer holds. */
const baseOf = (held) => JSON.stringify([held?.cents, held?.lines, held?.payer, held?.pot, held?.moved]);

/** The draft for a bill or a round that is `held` already, or new; `rounds` gives the ones it covers. */
function draftOf(key, now, payer, rounds) {
  const held = now();
  const base = baseOf(held);
  const kept = drafts.get(key) ?? leftOver(key, base, rounds, now);
  if (kept?.base === base) {
    const { mark } = kept;
    const news = followOrders(kept, !kept.total && !kept.lines);
    // An amount typed for other orders is not the one of these; one already noted is what the bar charged.
    if (!kept.lines && typeof held?.cents !== "number" && kept.mark !== mark) kept.total = "";
    // Said once the sheet it is for is open.
    if (news) queueMicrotask(() => complain(news));
    return kept;
  }
  const draft = {
    key,
    base,
    had: Boolean(held?.lines),
    noted: Boolean(held),
    /** Who had paid and how much, as whoever is typing saw it. */
    was: held && paidMark(held),
    /** The rounds the sheet has shown, and those of them left out of this bill. */
    known: new Set(rounds().map(({ n }) => n)),
    out: new Set(),
    total: typeof held?.cents === "number" ? euros(held.cents, false) : "",
    payer,
    lines: held?.lines?.map(typedLine) ?? null,
    /** The lines count once "Listo" says so: looking at them is not noting them. */
    ready: Boolean(held?.lines),
    /** Whether the total stored was already accepted without the lines adding up to it. */
    spread: false,
    sending: false,
  };
  covering(draft, rounds, now);
  match(draft);
  drafts.set(key, draft);
  return draft;
}

/** Ties a draft to the rounds it may cover. */
function covering(draft, rounds, held) {
  draft.held = held;
  draft.all = rounds;
  draft.rounds = () => rounds().filter(({ n }) => draft.known.has(n) && !draft.out.has(n));
}

/** Where a draft waits while the phone is on something else, as the camera: it may close this tab meanwhile. */
let away = false;
const leftKey = () => `left:${location.pathname}`;
/** Puts away what is being typed, and what a ticket said; the photo is not kept. */
function putAway(draft) {
  if (!draft || draft.sending || !(draft.total || draft.lines)) return;
  const { key, base, had, noted, was, known, out, total, payer, lines, ready, picks, mark, ticket, read, agreed, spread } = draft;
  const fromTicket = ticket ? { ticket, groups: [...draft.groups], read, agreed, spread } : {};
  try {
    sessionStorage.setItem(leftKey(), JSON.stringify({ key, base, had, noted, was, known: [...known], out: [...out], total, payer, lines, ready, picks: [...picks], mark, ...fromTicket }));
    away = true;
  } catch {
    // With no room or no permission, it is as if nothing had been kept.
  }
}
/** Only what this page put away: what an earlier one left is still waiting for its sheet to be opened. */
function forgetLeft() {
  if (!away) return;
  away = false;
  try {
    sessionStorage.removeItem(leftKey());
  } catch {
    // Nothing was kept either.
  }
}
document.addEventListener("visibilitychange", () => (document.hidden ? putAway(sheetView?.draft) : forgetLeft()));
/** What a ticket put away needs to go on, asked for as the page opens. */
let ticketTools = null;
async function readyTools() {
  try {
    if (!JSON.parse(sessionStorage.getItem(leftKey()))?.ticket) return;
    const asked = tools().then((kit) => (ticketTools = kit));
    // The table does not wait for a network that says nothing; the sheet starts anew without them.
    await Promise.race([asked, new Promise((then) => setTimeout(then, 2500))]);
  } catch {
    // The same when they cannot be had.
  }
}
const newBillKey = () => `bill-after-${state.bills.map((bill) => bill.id).join()}`;
/** Forgets what was put away for a round or a bill that somebody has noted, changed or taken away since. */
function tidyLeft() {
  try {
    const left = JSON.parse(sessionStorage.getItem(leftKey()));
    if (!left) return;
    const [kind, id] = left.key.split("-");
    const held = (kind === "round" ? state.rounds.find(({ n, state, bill }) => n === Number(id) && state !== "void" && bill === undefined) : state.bills.find((bill) => bill.id === Number(id))) ?? null;
    const pending = left.key === newBillKey() && left.known.some((n) => state.rounds.some((round) => round.n === n && owing(round)));
    if (!pending && (!held || baseOf(held) !== left.base)) sessionStorage.removeItem(leftKey());
  } catch {
    // Nothing was kept, or nothing that can be read.
  }
}
/** The draft that was put away for this same bill, if the page has been opened again since. */
function leftOver(key, base, rounds, held) {
  try {
    const left = JSON.parse(sessionStorage.getItem(leftKey()));
    if (left?.key !== key || (left.ticket && !ticketTools)) return undefined;
    sessionStorage.removeItem(leftKey());
    if (left.base !== base) return undefined;
    const draft = { ...left, known: new Set(left.known), out: new Set(left.out), picks: new Map(left.picks), lines: left.lines ?? null, spread: Boolean(left.ticket && left.spread), sending: false };
    if (left.ticket) Object.assign(draft, { groups: new Map(left.groups), kit: ticketTools });
    lineCount = Math.max(lineCount, ...(left.lines ?? []).map(({ uid }) => uid + 1));
    covering(draft, rounds, held);
    drafts.set(key, draft);
    return draft;
  } catch {
    return undefined;
  }
}

/** Notes which orders the lines are matched to; their mark goes with the prices, so the server refuses them for any others. */
function match(draft) {
  draft.picks = new Map(draft.rounds().map(({ n, picks }) => [n, picks]));
  draft.mark = orderMark(draft.rounds());
}

/** The lines of the orders the draft is matched to. */
const orderedIn = (draft) => linesOf(state, draft.rounds().filter(({ n }) => draft.picks.has(n)).map((round) => ({ ...round, picks: draft.picks.get(round.n) }))).map((line) => ({ ...typedLine(line), before: line.cents !== null }));

/** A line as it is typed. One whose amount is not so much each is kept as the price of all. */
function typedLine(line) {
  const whole = line.cents !== null && line.cents % line.n !== 0;
  return { ...line, uid: lineCount++, who: { ...line.who }, whole, text: line.cents === null ? "" : euros(whole ? line.cents : line.cents / line.n, false) };
}

/** The cents of a line from what is typed; an amount that is not one counts as missing until it is put right. */
function readLine(line) {
  const typed = parseEuros(line.text);
  line.cents = typed === null || Number.isNaN(typed) ? null : line.whole ? typed : typed * line.n;
  return line;
}

const typedTotal = (draft) => {
  const cents = parseEuros(draft.total);
  return Number.isNaN(cents) ? null : cents;
};
const sharesOf = (draft) => lineShares(state, draft.lines.map(readLine), typedTotal(draft));

/**
 * Brings the lines up to date with the orders, or with the rounds chosen. A round that was not
 * there is left out of the bill until somebody marks it, unless `join`. Gives the reason to say
 * when something changed under whoever is typing, or null.
 */
function followOrders(draft, join = false) {
  if (draft.sending) return null;
  const held = draft.held();
  const { was, mark } = draft;
  draft.was = held && paidMark(held);
  const news = followRounds(draft, join);
  // What this phone sent and never heard of is no news.
  if (!held || was === draft.was || draft.was === draft.sent) return news;
  // An order that moves takes its price with it, and nobody has paid again.
  return was && mark !== draft.mark && samePayment(was, draft.was) ? news : "paid-already";
}
function followRounds(draft, join) {
  const met = draft.all().filter(({ n }) => !draft.known.has(n));
  for (const { n } of met) {
    draft.known.add(n);
    if (!join) draft.out.add(n);
  }
  const fresh = met.length > 0 && !join ? "round-new" : null;
  if (fresh) unfolded.add("which-rounds");
  const now = new Map(draft.rounds().map(({ n, picks }) => [n, picks]));
  const before = draft.picks;
  const gone = [...before.keys()].some((n) => !draft.out.has(n) && !now.has(n)) && (draft.ticket ? "ticket-gone" : draft.noted ? "order-changed" : "round-gone");
  /** The prices somebody has typed over those of the ticket, before any order moves. */
  const typed = new Set((draft.lines ?? []).filter(({ text, read }) => read !== undefined && text && text !== read).map(({ uid }) => uid));
  // One that comes back later is a new one again.
  const still = new Set(draft.all().map(({ n }) => n));
  for (const n of draft.known) if (!still.has(n)) (draft.known.delete(n), draft.out.delete(n));
  if (!now.size) {
    // None is marked for now: the prices wait for the next one. With none left there is nothing to price.
    if (gone) {
      dropTicket(draft);
      Object.assign(draft, { lines: null, ready: false, spread: false });
      match(draft);
    }
    return gone || fresh;
  }
  match(draft);
  if (gone && !draft.lines) dropTicket(draft);
  if (!draft.lines) return gone || fresh;
  const known = new Map(draft.lines.filter(({ of, whole, text }) => of && !whole && text).map(({ of, text }) => [of, text]));
  let changed = false;
  for (const n of new Set([...before.keys(), ...now.keys()])) {
    const [was, is] = [before.get(n) ?? {}, now.get(n) ?? {}];
    for (const id of new Set([...Object.keys(was), ...Object.keys(is)])) changed = moveOrder(draft.lines, Number(id), was[id], is[id]) || changed;
  }
  for (const line of draft.lines) {
    if (line.whole && line.cents !== null) line.text = euros(line.cents, false);
    line.text ??= known.get(line.of) ?? "";
    line.whole ??= false;
    line.uid ??= lineCount++;
  }
  if (changed) draft.spread = false;
  if (gone && draft.ticket) {
    draft.lines = draft.kit.handOnly(draft.lines, orderedIn(draft), typed);
    dropTicket(draft);
    if (!draft.lines.some(({ text }) => text)) Object.assign(draft, { lines: null, ready: false });
  }
  return gone || (changed ? "order-changed" : fresh);
}

/** Forgets the ticket and its total; one that somebody typed stays. What it says of the lines is for whoever calls. */
function dropTicket(draft) {
  if (draft.read !== undefined && draft.total === draft.read) draft.total = "";
  Object.assign(draft, { ticket: null, groups: null, read: undefined, agreed: undefined, spread: false });
}

/** For a sheet with a draft: a table that changes under it is said, never taken in silence. */
const follower = (draft) => () => {
  const { mark } = draft;
  const potGone = draft.payer === POT && !potOpen() && !draft.held()?.pot;
  if (potGone) draft.payer = null;
  const news = followOrders(draft) || (potGone && "pot-gone");
  if (news || draft.mark !== mark) drawSheet();
  if (news) complain(news);
};

/** Who had a line, in words. */
function hadBy({ who, n }) {
  const units = Object.entries(who);
  const each = units.reduce((sum, [, count]) => sum + count, 0) === n;
  const names = units.map(([id, count]) => `${nameOf(Number(id))}${count > 1 ? ` (${count})` : ""}`);
  return units.length === 1 || each ? list(names) : `Entre ${list(names)}`;
}

const lineTitle = (line) => `${line.n} ${lineName(line)}`;
/** An order with as many as were asked for, whatever the ticket says. */
const askedTitle = (line) => lineTitle({ ...line, n: line.asked ?? line.n });
/** A price of one that nobody would charge for that, said beside it; it is taken all the same. */
const oddText = ({ of, cents, n, who }) => isOddLine({ of, n, cents, who }) && h("span", { class: "guess-text odd" }, `¿Seguro que son ${euros(Math.round(cents / n))}${n > 1 ? " cada uno" : ""}?`);
const guessTag = () => h("span", { class: "guess" }, "a ojo");

/** What comes to each one, saying which parts are only a guess. */
function partsList({ parts, guessed }) {
  return [
    h("ul", { class: "parts" }, [...parts].map(([id, cents]) => h("li", {}, h("span", {}, nameOf(id)), guessed.has(id) && guessTag(), h("strong", {}, euros(cents))))),
    guessed.size > 0 && h("p", { class: "muted" }, "Lo que va «a ojo» es una estimación: falta algún precio."),
  ];
}

/** The lines noted, to be read; with `asked` the difference with the total is still a question. */
function linesList(lines, cents, asked = false) {
  const { amounts, off } = lineShares(state, lines, cents);
  const reached = asked && cents !== null && lines.reduce((all, line) => all + (line.cents ?? 0), 0) >= cents;
  return h(
    "ul",
    { class: "parts" },
    lines.map((line, i) => h("li", {}, h("span", {}, lineTitle(line), h("small", {}, hadBy(line))), line.cents === null && (reached ? h("span", { class: "guess" }, "sin precio") : guessTag()), !(reached && line.cents === null) && h("strong", {}, euros(amounts[i])))),
    off !== 0 && !asked && h("li", {}, h("span", {}, off > 0 ? "De más en la cuenta" : "De menos en la cuenta", h("small", {}, "Repartido en proporción")), h("strong", {}, `${off > 0 ? "+" : "−"}${euros(Math.abs(off))}`)),
  );
}

/* ---- The ticket's photo ---- */

/** What is wrong with a photo that could not be read, and what to do about it. */
const UNREAD = {
  nothing: "No he sabido leerlo. Prueba con más luz, sin arrugas, y que el ticket llene la foto.",
  photo: "Este móvil no puede abrir esa foto. Prueba con otra.",
  huge: "Esa foto es demasiado grande para este móvil. Hazla con menos resolución, o haz una captura de pantalla de ella.",
  offline: "No se ha podido bajar el lector. ¿Hay cobertura?",
  slow: "Está tardando demasiado.",
  reader: "El lector se ha parado. Prueba otra vez.",
  unable: "Este navegador es demasiado antiguo para leer tickets. En un iPhone hace falta iOS 16.4.",
};
/** What reads a photo is only asked for when somebody wants one. */
const tools = async () => Object.assign({}, ...(await Promise.all([import("./photo.js"), import("./ticket.js"), import("./match.js")])));
/** The whole photo but for its very edge, where the corners could not be touched. */
const EDGES = () => [[0.04, 0.03], [0.96, 0.03], [0.96, 0.97], [0.04, 0.97]];
const CORNERS = ["de arriba a la izquierda", "de arriba a la derecha", "de abajo a la derecha", "de abajo a la izquierda"];
const ARROWS = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };

/** Whether four corners still go round a ticket, in order and with something inside. */
const goRound = (corners) =>
  corners.every(([x, y], i) => {
    const [[ax, ay], [bx, by]] = [corners[(i + 1) % 4], corners[(i + 2) % 4]];
    return (ax - x) * (by - ay) - (ay - y) * (bx - ax) > 0.008;
  });

/** The way in to the photo: large for a whole bill, smaller for one round. */
const photoCard = (draft, back, small = false) =>
  h(
    "button",
    { type: "button", class: small ? "photo-card small" : "photo-card", key: "photo", on: () => (draft.rounds().length ? openSheet(photoSheet(draft, back)) : complain("which-rounds")) },
    photoArt(),
    h("span", {}, h("strong", {}, "Foto del ticket"), h("small", {}, "Lee los precios, y cada uno paga justo lo suyo.")),
  );

/** The last photo read, while its sheets are open, for its corners to be put right: `{ draft, canvas, corners }`. */
let lastPhoto = null;
function dropPhoto() {
  if (lastPhoto) lastPhoto.canvas.width = lastPhoto.canvas.height = 0;
  lastPhoto = null;
}

/**
 * From the photo of a ticket to the bar's prices: taking it, saying where the ticket is and reading
 * it. The corners are only asked for when they are in doubt; `again` starts at those of the last photo.
 */
function photoSheet(draft, back, again = false) {
  let step = again ? "corners" : "take";
  let fault = "nothing";
  let { canvas, corners, bend } = again ? lastPhoto : { canvas: null, corners: EDGES(), bend: undefined };
  let reader = null;
  /** The photo chosen, for one that could not be opened for want of the reader. */
  let chosen = null;
  let gone = false;
  /** Which reading is on: one that was left halfway says nothing when it ends. */
  let run = 0;
  const progress = h("progress", { id: "reading", max: 1 });
  const doing = h("label", { for: "reading" });
  const go = (next) => {
    step = next;
    if (!gone) openSheet(view);
  };
  const fail = (reason) => {
    if (reason === "cancelled") return;
    fault = UNREAD[reason] ? reason : "reader";
    reader?.stop();
    reader = null;
    go("failed");
  };
  let loaded = false;
  let attempt = 0;
  const show = (what, part) => {
    if (what === "loading" && !loaded) {
      doing.textContent = part < 1 ? "Bajando el lector…" : "Preparando el lector…";
      progress.value = part;
    } else if (what === "reading") {
      doing.textContent = attempt < 3 ? "Leyendo el ticket…" : "Probando del revés…";
      progress.value = Math.max(progress.value, Math.min(0.98, (attempt + part) / 3));
    }
  };
  const start = (kit) => {
    loaded = false;
    reader = kit.startReader(show);
    reader.ready.then(
      () => {
        loaded = true;
        progress.value = 0;
        storage.set("reader", 1);
      },
      () => {},
    );
  };
  const greyOfCanvas = (kit) => kit.greyOf(canvas.getContext("2d").getImageData(0, 0, canvas.width, canvas.height));
  async function open(file) {
    if (!file) return;
    chosen = file;
    if (canvas && canvas !== lastPhoto?.canvas) canvas.width = canvas.height = 0;
    canvas = null;
    go("opening");
    try {
      const kit = await tools().catch(() => fail("offline"));
      if (!kit || gone) return;
      if (!kit.canRead()) return fail("unable");
      canvas = await kit.openPhoto(file);
      if (gone) return;
      const paper = kit.findPaper(greyOfCanvas(kit));
      corners = paper?.corners ?? EDGES();
      bend = paper?.bend;
      // The reader comes down while whoever took the photo moves the corners.
      if (!reader) start(kit);
      if (paper?.sure) await read();
      else go("corners");
    } catch ({ reason = "photo" }) {
      fail(reason);
    }
  }
  /** Leaves the reading for the corners. */
  function adjust() {
    run++;
    reader?.stop();
    reader = null;
    go("corners");
  }
  async function read() {
    const mine = ++run;
    const over = () => gone || mine !== run;
    attempt = 0;
    progress.value = 0;
    doing.textContent = loaded ? "Preparando la foto…" : "Bajando el lector…";
    go("reading");
    // The sheet is on screen before the phone gets busy with the photo.
    await new Promise((then) => setTimeout(then, 60));
    if (over()) return;
    try {
      const kit = await tools();
      if (!reader) start(kit);
      const grey = greyOfCanvas(kit);
      const ticket = await kit.readPhoto(reader, grey, corners, kit.readTicket, (part) => over() || (attempt = Math.round(part * 3)), bend);
      if (over()) return;
      if (!ticket) {
        fault = "nothing";
        return go("failed");
      }
      const news = followOrders(draft);
      if (!draft.rounds().length) return openSheet(back()), complain(news || "which-rounds");
      takeTicket(draft, ticket, kit);
      if (lastPhoto?.canvas !== canvas) dropPhoto();
      lastPhoto = { draft, canvas, corners, bend };
      openSheet(barSheet(draft, back));
      if (news) complain(news);
    } catch ({ reason = "reader" }) {
      if (!over()) fail(reason);
    }
  }
  function turn() {
    const next = h("canvas", { width: canvas.height, height: canvas.width });
    const context = next.getContext("2d", { willReadFrequently: true });
    context.translate(next.width, 0);
    context.rotate(Math.PI / 2);
    context.drawImage(canvas, 0, 0);
    if (lastPhoto?.canvas === canvas) lastPhoto = null;
    canvas.width = canvas.height = 0;
    canvas = next;
    corners = [corners[3], corners[0], corners[1], corners[2]].map(([x, y]) => [1 - y, x]);
    bend = undefined;
    drawSheet();
  }
  function cornersField() {
    const outline = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    outline.setAttribute("viewBox", "0 0 100 100");
    outline.setAttribute("preserveAspectRatio", "none");
    outline.setAttribute("aria-hidden", "true");
    const [shade, edge] = ["shade", "edge"].map((name) => {
      const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
      path.setAttribute("class", name);
      return path;
    });
    outline.append(shade, edge);
    const place = () => {
      handles.forEach((handle, i) => ([handle.style.left, handle.style.top] = corners[i].map((at) => `${at * 100}%`)));
      const round = `M${corners.map(([x, y]) => `${x * 100} ${y * 100}`).join("L")}Z`;
      edge.setAttribute("d", round);
      shade.setAttribute("d", `M0 0H100V100H0Z${round}`);
    };
    const move = (i, x, y) => {
      const next = corners.map((corner, at) => (at === i ? [x, y].map((to) => Math.max(0, Math.min(1, to))) : corner));
      if (!goRound(next)) return;
      corners = next;
      bend = undefined;
      place();
    };
    const handles = CORNERS.map((which, i) => {
      const handle = h("button", { type: "button", class: "corner", key: `corner-${i}`, "aria-label": `Esquina ${which}. Muévela con las flechas.` });
      let grip = null;
      handle.addEventListener("pointerdown", (event) => {
        const box = field.getBoundingClientRect();
        grip = { box, dx: corners[i][0] - event.clientX / box.width, dy: corners[i][1] - event.clientY / box.height };
        handle.setPointerCapture(event.pointerId);
      });
      handle.addEventListener("pointermove", (event) => grip && move(i, event.clientX / grip.box.width + grip.dx, event.clientY / grip.box.height + grip.dy));
      for (const end of ["pointerup", "pointercancel", "lostpointercapture"]) handle.addEventListener(end, () => (grip = null));
      handle.addEventListener("keydown", (event) => {
        const by = ARROWS[event.key];
        if (!by) return;
        event.preventDefault();
        move(i, corners[i][0] + by[0] * 0.01, corners[i][1] + by[1] * 0.01);
      });
      return handle;
    });
    canvas.setAttribute("role", "img");
    canvas.setAttribute("aria-label", "La foto del ticket");
    const field = h("div", { class: "corners" }, canvas, outline, handles);
    // As tall as fits with the buttons in sight, whatever the shape of the photo.
    field.style.aspectRatio = `${canvas.width} / ${canvas.height}`;
    field.style.maxInlineSize = `calc(var(--tall) * ${canvas.width / canvas.height})`;
    place();
    return field;
  }
  const chooser = (more) => {
    const input = h("input", { type: "file", hidden: true, ...more });
    input.addEventListener("click", () => putAway(draft));
    input.addEventListener("cancel", forgetLeft);
    input.addEventListener("change", () => (forgetLeft(), open(input.files[0])));
    return input;
  };
  const takers = (again) => {
    const camera = chooser({ accept: "image/*", capture: "environment" });
    // Naming the kinds makes an iPhone turn its own into one that every browser opens.
    const album = chooser({ accept: "image/jpeg,image/png,image/webp" });
    return [
      h("button", { type: "button", class: again ? "wide" : "main", key: "camera", on: () => camera.click() }, again ? "Hacer otra foto" : "Hacer la foto"),
      h("button", { type: "button", class: "wide", key: "album", on: () => album.click() }, "Elegir una que ya tengo"),
      camera,
      album,
    ];
  };
  const byHand = (text) => h("button", { type: "button", class: "link", key: "by-hand", on: () => openSheet(barSheet(draft, back)) }, text);
  const STEPS = {
    take: () => [
      h("div", { class: "photo-top" }, photoArt(), h("p", {}, "Que se vea entero, estirado y con luz. Desde arriba, mejor.")),
      h("p", { class: "muted" }, h("strong", {}, "La foto no sale de este móvil:"), " se lee aquí, no se envía ni se guarda."),
      !storage.get("reader", 0) && h("p", { class: "muted" }, "La primera vez se baja el lector: 2,2 MB."),
      takers(false),
      byHand("Poner los precios a mano"),
    ],
    opening: () => [h("p", { role: "status" }, "Abriendo la foto…")],
    corners: () => [
      h("p", {}, "Pon cada esquina en la del ticket. Tiene que quedar derecho."),
      cornersField(),
      h("div", { class: "halves" }, h("button", { type: "button", key: "turn", on: turn }, "Girar"), h("button", { type: "button", key: "again", on: () => go("take") }, "Otra foto")),
      draft.ticket && byHand("Volver a los precios sin leerlo otra vez"),
      h("div", { class: "bar" }, h("button", { type: "button", class: "main", key: "read", on: read }, "Leer el ticket")),
    ],
    reading: () => [
      h("div", { class: "field" }, doing, progress),
      h("p", { class: "muted" }, "Se lee en este móvil. Puede tardar unos segundos."),
      h("button", { type: "button", class: "link", key: "adjust", on: adjust }, "Ajustar las esquinas"),
      h("button", { type: "button", class: "wide", key: "by-hand", on: () => openSheet(barSheet(draft, back)) }, "Cancelar y ponerlos a mano"),
    ],
    failed: () => [
      h("p", { class: "down" }, UNREAD[fault]),
      fault === "nothing" && h("p", {}, "Si ha salido torcida o del revés, puedes ajustarla."),
      fault !== "unable" && [
        (canvas || fault === "offline") && h("button", { type: "button", class: "main", key: "retry", on: () => (fault === "nothing" ? go("corners") : canvas ? read() : open(chosen)) }, fault === "nothing" ? "Ajustar esta foto" : "Probar otra vez"),
        takers(true),
      ],
      h("button", { type: "button", class: fault === "unable" ? "main" : "wide", key: "by-hand", on: () => openSheet(barSheet(draft, back)) }, "Poner los precios a mano"),
    ],
  };
  const TITLES = { corners: "¿Dónde está el ticket?", reading: "Leyendo el ticket", failed: "No se ha podido leer" };
  const view = {
    get title() {
      return TITLES[step] ?? "Foto del ticket";
    },
    keep: true,
    draft,
    leave() {
      gone = true;
      reader?.stop();
      if (canvas && canvas !== lastPhoto?.canvas) canvas.width = canvas.height = 0;
    },
    body: () => STEPS[step]().flat(2),
  };
  return view;
}

/** A line whose price comes from the ticket, or from what somebody answered about it. */
const readAs = (line) => Object.assign(line, { read: line.text });

/** Fills in the prices with what a ticket says; what was typed by hand and is not in it stays. */
function takeTicket(draft, ticket, kit) {
  const typed = new Map((draft.lines ?? []).filter(({ of, text, read, before, how }) => of && text && text !== read && !before && !how).map((line) => [line.of, readLine(line).cents]));
  const lines = [...orderedIn(draft).map((line) => ({ ...line, cents: typed.get(line.of) ?? null, before: false })), ...(draft.lines ?? []).filter(({ of, ticket: read }) => !of && !read).map(readLine)];
  const known = kit.namesKnown([...state.rounds, ...state.bills].flatMap((one) => one.lines ?? []));
  const found = kit.linesFrom(ticket.items, lines, here().map(({ id }) => id), known);
  /** What was added by hand and is not on the ticket keeps the very line it was. */
  draft.lines = found.lines.map((line) => {
    const now = { ...typedLine(line), read: undefined, touched: true };
    return line.absent || lines.includes(line) ? now : readAs(now);
  });
  Object.assign(draft, { ticket, groups: found.groups, kit });
  // What somebody typed stays; what another photo said does not.
  if (ticket.total !== null && (!draft.total || draft.total === draft.read)) draft.total = draft.read = typedAs(ticket.total);
  // Only what the ticket itself explains to the cent is shared without asking.
  const { off } = sharesOf(draft);
  draft.spread = off !== 0 && kit.explains(ticket, typedTotal(draft), off);
}

/** Says that a line of the ticket is this order, or the rest of it when the ticket had fewer. */
function joinLine(draft, line, order) {
  const group = Math.max(-1, ...draft.groups.keys()) + 1;
  const itemOf = ({ n, name, doubt }, cents) => ({ n, name, cents, unit: null, doubt });
  const items = [itemOf(line, readLine(line).cents)];
  let asked = order;
  if (!order.absent) {
    const before = draft.groups.get(order.group).items;
    items.unshift(...(before.length === 1 ? [itemOf({ ...before[0], n: order.n }, readLine(order).cents)] : before));
    draft.groups.delete(order.group);
    asked = orderedIn(draft).find(({ of }) => of === order.of);
  }
  draft.groups.set(group, { items, of: [order.of] });
  const [joined] = draft.kit.joined(items, [asked], { group, how: "hand" });
  draft.lines[draft.lines.indexOf(order)] = readAs({ ...typedLine(joined), touched: true });
  draft.lines.splice(draft.lines.indexOf(line), 1);
  draft.spread = false;
}

/** Takes lines of the ticket that are another table's out of it, with what they cost. */
function notOurs(draft, lines) {
  const ticket = ticketWithout(draft, lines);
  draft.lines = draft.lines.filter((line) => !lines.includes(line));
  draft.ticket = ticket;
  if (ticket.total !== null) draft.total = draft.read = typedAs(ticket.total);
}
/** The ticket without them, when it is known what is left to pay: with the total it says, and its prices as they were read. */
const ticketWithout = (draft, lines) => (draft.total === (draft.ticket.total === null ? "" : typedAs(draft.ticket.total)) && lines.every(({ text, read }) => text === read) ? draft.kit.without(draft.ticket, lines) : null);
/** An amount as somebody would type it in its field. */
const typedAs = (cents) => euros(cents, false).replace(".", "");

/** Takes apart what the ticket and the orders were thought to have in common. */
function partLines(draft, group) {
  const { items, of } = draft.groups.get(group);
  const ordered = orderedIn(draft);
  draft.lines = [
    ...draft.lines.flatMap((line) => {
      if (line.group !== group) return [line];
      const order = ordered.find((one) => one.of === line.of);
      return order && of.includes(line.of) ? [{ ...typedLine({ ...order, cents: null }), before: false, absent: true, touched: true }] : [];
    }),
    ...items.map((item) => readAs({ ...typedLine(draft.kit.alone(item, here().map(({ id }) => id))), touched: true })),
  ];
  draft.groups.delete(group);
  draft.spread = false;
}

const DOUBTS = {
  price: "En el ticket no se lee su precio.",
  amount: "Ese precio no se lee bien: míralo.",
  fixed: "No se leía bien: es lo que falta para el total. Míralo.",
  count: "En el ticket no se lee bien cuántos son. Míralo.",
  sum: "En el ticket, las unidades por el precio no dan ese importe. Míralo.",
};
/** How many orders are offered for a line of the ticket nobody has a place for. */
const OFFERED = 4;

/** What the ticket says of one line, with the ways to put it right in one tap. */
function ticketNotes(draft, line) {
  if (!draft.ticket) return [];
  /** The button goes with its answer: whoever is on the keyboard stays on the line it was about. */
  const redraw = (change, about = line) => () => {
    const at = draft.lines.indexOf(about);
    change();
    drawSheet();
    const now = draft.lines.includes(about) ? about : (draft.lines.find(({ of }) => of && of === about.of) ?? draft.lines[Math.min(at, draft.lines.length - 1)]);
    sheet.querySelector(`[data-key="line-${now.uid}"]`)?.focus({ preventScroll: true });
  };
  const main = draft.kit.mainOf(draft.lines, line);
  const missing = line.absent && (!line.text || line.kept);
  /** Somebody has looked at it: the doubt goes, for all that share the line of the ticket. */
  const agree = () => {
    for (const one of draft.lines) if (one === line || (line.group !== undefined && one.group === line.group)) Object.assign(one, { doubt: null, asked: undefined, kept: false, touched: true, how: one.how === "guess" ? "hand" : one.how });
  };
  const waiting = draft.kit.offersOf(line, draft.lines).slice(0, OFFERED);
  const notes = [
    line.doubt && main && h("span", { class: "guess-text" }, DOUBTS[line.doubt]),
    line.ask && "Está en el ticket y nadie lo ha pedido aquí: va entre todos.",
    missing && h("span", { class: "guess-text" }, line.text ? "No lo encuentro en el ticket: va con el precio que pusiste." : "No lo encuentro en el ticket."),
    line.inside && `Va dentro de «${line.inside}».`,
    line.asked && `En el ticket hay ${line.n}, y aquí ${line.asked === 1 ? "se pidió 1" : `se pidieron ${line.asked}`}.`,
    line.how === "guess" && main && h("span", { class: "guess-text" }, line.ordered ? `Creo que es lo que pedisteis: ${line.ordered}.` : `Creo que en el ticket es: ${line.from}.`),
    (line.how === "hand" || line.how === "known") && main && line.ordered && `Aquí lo pedisteis como ${line.ordered}.`,
  ].filter(Boolean);
  const actions = [
    line.text && main && !line.ask && (line.doubt || line.asked || line.kept || line.how === "guess") && h("button", { type: "button", key: `fine-${line.uid}`, on: redraw(agree) }, "Está bien"),
    line.how && line.how !== "sure" && main && h("button", { type: "button", key: `part-${line.uid}`, on: redraw(() => partLines(draft, line.group)) }, "No es eso"),
    missing && h("button", { type: "button", key: `free-${line.uid}`, on: redraw(() => Object.assign(line, { text: "0", read: "0", absent: false, kept: false, touched: true })) }, "No lo cobraron"),
    line.ask && h("button", { type: "button", key: `who-${line.uid}`, on: () => openSheet(lineSheet(draft, line, draft.back)) }, "¿Quién lo tomó?"),
    ...waiting.map((order) => h("button", { type: "button", key: `join-${line.uid}-${order.uid}`, on: redraw(() => joinLine(draft, line, order), order) }, `Es: ${askedTitle(order)}`)),
    line.ask && ticketWithout(draft, [line]) && h("button", { type: "button", key: `other-${line.uid}`, on: redraw(() => notOurs(draft, [line])) }, "No es nuestro"),
  ].filter(Boolean);
  return notes.length || actions.length ? [h("div", { class: "notes" }, notes.map((note) => h("p", {}, note)), actions.length > 0 && h("div", { class: "chips" }, actions))] : [];
}

/** What was read of the whole ticket, and what does not add up in it. */
function ticketCard(draft, back) {
  const { items, total, off, discount, tax, vat, notax, advance } = draft.ticket;
  const lacks = off !== null && off !== 0 && !tax;
  return h(
    "div",
    { class: "card old" },
    h("p", {}, h("strong", {}, `Del ticket: ${items.length === 1 ? "1 línea" : `${items.length} líneas`}${total === null ? "" : ` y ${euros(total)}`}.`), " Mira que esté bien antes de darle a «Listo»."),
    total === null && h("p", {}, "No se lee el total: ponlo tú en la hoja de antes."),
    total !== null && typedTotal(draft) !== null && typedTotal(draft) !== total && h("p", { class: "down" }, `Has puesto que son ${euros(typedTotal(draft))}, y el ticket dice ${euros(total)}.`),
    draft.ticket.other !== null && h("p", { class: "down" }, `En otras partes del ticket pone ${euros(draft.ticket.other)}: mira si el total es ese.`),
    lacks && h("p", { class: "down" }, vat ? `Lo leído suma ${euros(off)} menos que el ticket, lo mismo que pone de IVA: puede que vaya aparte, o que falte una línea.` : off > 0 ? `Lo leído suma ${euros(off)} menos que el ticket: puede que falte una línea o que un precio esté mal leído.` : `Lo leído suma ${euros(-off)} más que el ticket: puede que sobre algo o que un precio esté mal leído.`),
    (lacks || total === null || items.filter(({ doubt }) => doubt && doubt !== "count").length > 1) && h("p", {}, "No se ha leído bien del todo. Prueba con otra foto: más cerca, estirado y con luz."),
    advance > 0 && h("p", {}, `Pone que ya había ${euros(advance)} pagados a cuenta. ${total === null || lacks ? "Mira que el total los lleve dentro: se reparte la cuenta entera." : `Se reparte la cuenta entera, ${euros(typedTotal(draft) ?? total)}.`} Aquí no se puede apuntar que pagan dos: si esos ${euros(advance)} los puso otra persona, quien pague ahora se los debe.`),
    discount > 0 && h("p", {}, `Tiene un descuento de ${euros(discount)}, para repartir entre todos.`),
    tax && h("p", {}, `El IVA va aparte: ${euros(off)}. ${draft.spread ? "Se reparte entre todos." : "Mira los precios antes de repartirlo."}`),
    notax && off === 0 && h("p", {}, "Dice que el IVA no está incluido. Si os cobran más, cambia el total."),
    h(
      "div",
      { class: "chips links" },
      lastPhoto?.draft === draft && h("button", { type: "button", class: "link", key: "adjust", on: () => openSheet(photoSheet(draft, back, true)) }, "Ajustar las esquinas"),
      h("button", { type: "button", class: "link", key: "photo", on: () => openSheet(photoSheet(draft, back)) }, "Hacer otra foto"),
    ),
  );
}

/** The bar's price for each thing ordered: what is asked is only what one costs. `back` gives the sheet to go back to. */
const barSheet = (draft, back) => ({
  title: "Precios del bar",
  keep: true,
  draft,
  follow: follower(draft),
  body() {
    draft.lines ??= orderedIn(draft);
    draft.back = back;
    const { lines } = draft;
    /** What was ordered and is on no line, because somebody took it away. */
    const left = orderedIn(draft).filter(({ of }) => !lines.some((line) => line.of === of));
    const sum = h("p", { class: "sum" });
    const note = h("p", { class: "muted", id: "matches" });
    const rows = lines.map((line) => {
      const unit = `unit-${line.uid}`;
      const input = h("input", { id: unit, key: unit, inputmode: "decimal", autocomplete: "off", enterkeyhint: "next", "aria-describedby": `${unit}-is` });
      input.value = line.text;
      const amount = h("small", { id: `${unit}-is` });
      const same = h("button", { type: "button", class: "link", hidden: true, on: () => fill(line) });
      input.addEventListener("input", () => {
        line.text = input.value;
        Object.assign(line, { before: false, doubt: null, kept: false });
        draft.spread = false;
        refresh();
      });
      const node = h(
        "li",
        { class: "price" },
        h("button", { type: "button", class: "who", key: `line-${line.uid}`, on: () => openSheet(lineSheet(draft, line, back)) }, line.of ? drinkIcon(line.of, "glass sticker") : null, h("span", {}, h("strong", {}, lineTitle(line)), h("small", {}, hadBy(line), " ✎"))),
        h("div", { class: "unit" }, h("label", { for: unit }, line.n === 1 ? "Precio" : line.whole ? "Todo junto" : "Cada uno", h("span", { class: "visually-hidden" }, `, ${lineName(line)}`)), h("div", { class: "euro" }, input, h("span", { "aria-hidden": true }, "€")), amount),
        same,
        ...ticketNotes(draft, line),
      );
      return { line, input, amount, same, node };
    });
    /** The other drinks of the same kind that still have no price. */
    const others = (line) => (DRINK.has(line.of?.split(":")[0]) && !line.whole && line.cents !== null ? lines.filter((one) => one !== line && one.of && one.d === line.d && one.of.split(":")[0] === line.of.split(":")[0] && !one.text) : []);
    function fill(from) {
      for (const one of others(from)) [one.text, one.whole] = [from.text, false];
      for (const { line, input } of rows) input.value = line.text;
      refresh();
      rows.find(({ line }) => line === from).input.focus();
    }
    function refresh() {
      const { amounts, added, off, total } = sharesOf(draft);
      const blank = lines.filter(({ cents }) => cents === null).length;
      let offered = false;
      rows.forEach(({ line, amount, same }, i) => {
        amount.replaceChildren(line.cents === null ? `a ojo, ${euros(amounts[i])}` : line.n > 1 && !line.whole ? `son ${euros(line.cents)}` : "", line.before ? h("span", { class: "before" }, "el de antes") : "", oddText(line) || "");
        const more = offered ? [] : others(line);
        same.hidden = !more.length;
        if (!more.length) return;
        offered = true;
        same.textContent = `También ${line.text} € para ${more.length > 2 ? `los otros ${more.length}` : list(more.map(({ name }) => name))}`;
      });
      // With the total already reached there is nothing left for what has no price: a guess of it would only confuse.
      const priced = lines.reduce((all, { cents }) => all + (cents ?? 0), 0);
      const reached = blank > 0 && typedTotal(draft) !== null && priced >= total;
      if (reached) rows.forEach(({ line, amount }) => line.cents === null && amount.replaceChildren("sin precio"));
      sum.replaceChildren("Suman ", h("strong", {}, `${blank && typedTotal(draft) === null ? "unos " : ""}${euros(reached ? priced : added)}`));
      const missing = blank === 0 ? "" : blank === 1 ? "Falta un precio: va a ojo." : `Faltan ${blank} precios: van a ojo.`;
      if (typedTotal(draft) === null) note.textContent = missing;
      else if (reached) note.textContent = `${priced === total ? `Ya son los ${euros(total)} de la cuenta` : `Se pasan ${euros(priced - total)} de los ${euros(total)} de la cuenta`}. Sin precio: ${list(lines.filter(({ cents }) => cents === null).map(lineTitle))}.`;
      else if (off !== 0) note.textContent = `${off > 0 ? `Faltan ${euros(off)} para` : `Se pasan ${euros(-off)} de`} los ${euros(total)} de la cuenta. ${missing}`;
      else note.textContent = blank ? `Lo que falta para los ${euros(total)} de la cuenta va a ojo.` : `Cuadra con los ${euros(total)} de la cuenta.`;
      sayLater(note);
    }
    refresh();
    const form = h(
      "form",
      {
        on(event) {
          event.preventDefault();
          const faultOf = ({ line }) => amountFault(line.text, line.whole ? 1 : line.n);
          const bad = rows.find(faultOf);
          if (bad) return complain(faultOf(bad), bad.input);
          if (typedTotal(draft) === null && sharesOf(draft).added > MOST) return complain("too-much", rows.reduce((most, row) => (row.line.cents > most.line.cents ? row : most)).input);
          // Nothing was said about any price: it is as if nobody had come in here.
          draft.ready = !lines.every((line) => line.of && !line.text && !line.touched);
          if (!draft.ready) draft.lines = null;
          if (!draft.ready) draft.ticket = null;
          openSheet(back());
        },
      },
      h("ul", { class: "rows lines" }, rows.map(({ node }) => node)),
      left.length > 0 &&
        h(
          "div",
          { class: "stack" },
          h("p", { class: "down" }, `Sin apuntar: ${list(left.map(lineTitle))}. Así no lo paga nadie.`),
          h("button", { type: "button", class: "wide", key: "put-back", on: () => (lines.push(...left), (draft.spread = false), drawSheet()) }, "Volver a ponerlo"),
        ),
      h("button", { type: "button", class: "wide", key: "add-line", on: () => openSheet(lineSheet(draft, null, back)) }, "+ Añadir algo: tapas, un cubo…"),
      h("div", { class: "bar" }, h("div", {}, sum, note), h("button", { class: "main" }, "Listo")),
    );
    // The keyboard's own key goes to the next price still missing, and on the last one it is done.
    form.addEventListener("keydown", (event) => {
      if (event.key !== "Enter" || event.isComposing || event.target.tagName !== "INPUT") return;
      const at = rows.findIndex(({ input }) => input === event.target);
      const next = rows.slice(at + 1).find(({ line }) => !line.text);
      if (!next) return;
      event.preventDefault();
      next.input.focus();
    });
    return [
      draft.ticket ? ticketCard(draft, back) : photoCard(draft, back, true),
      draft.ticket
        ? null
        : lines.some(({ before }) => before)
        ? h(
            "div",
            { class: "card old" },
            h("p", {}, h("strong", {}, "Son los precios de antes."), " ¿Estáis en otro bar? Bórralos y pon los de este."),
            h(
              "button",
              {
                type: "button",
                key: "clear",
                on() {
                  for (const line of lines) if (line.before) [line.text, line.before] = ["", false];
                  drawSheet();
                  document.getElementById(`unit-${lines[0].uid}`).focus();
                },
              },
              "Borrarlos: es otro bar",
            ),
          )
        : h("p", {}, "O pon tú lo que cuesta uno de cada. Se suma solo. Si no sabes alguno, déjalo vacío."),
      form,
    ];
  },
});

/** A number that goes up and down with two large buttons. */
function stepper(label, value, least, on) {
  const step = (by, text, sign) => h("button", { type: "button", key: `step-${label}-${sign}`, "aria-label": `${text}: ${label}`, on: () => value + by >= least && on(value + by) }, sign);
  return h("div", { class: "stepper", role: "group", "aria-label": label }, step(-1, "Uno menos", "−"), h("output", {}, String(value)), step(1, "Uno más", "+"));
}

/** One line of the prices, new or to be changed: what it is, how many, for how much and who had it. */
const lineSheet = (draft, line, back) => {
  const all = Object.fromEntries(here().map(({ id }) => [id, 1]));
  const now = line ? { ...line, name: lineName(line), who: { ...line.who } } : { name: "", n: 1, text: "", whole: false, who: all, cents: null };
  let apart = Object.values(now.who).some((units) => units > 1);
  // The orders are followed only on the way out: what is typed here is for the line as it was.
  const leave = () => {
    const news = followOrders(draft);
    openSheet(barSheet(draft, back));
    if (news) complain(news);
  };
  return {
    title: line ? lineTitle(line) : "Añadir algo",
    keep: true,
    draft,
    body() {
      const name = h("input", { id: "line-name", key: "line-name", maxlength: 40, autocomplete: "off", enterkeyhint: "next", placeholder: "Bravas, un cubo, la cena…" });
      name.value = now.name;
      name.addEventListener("input", () => (now.name = name.value));
      const price = h("input", { id: "line-price", key: "line-price", inputmode: "decimal", autocomplete: "off", enterkeyhint: "done", "aria-describedby": "line-how" });
      price.value = now.text;
      const how = h("p", { class: "muted", id: "line-how" });
      const tell = () => {
        const { cents } = readLine(now);
        const people = state.people.filter(({ id }) => now.who[id]);
        const units = people.map(({ id }) => now.who[id]);
        const equal = units.every((count) => count === units[0]);
        const among = people.length === 0 ? "" : people.length === 1 ? `Lo paga ${people[0].name}.` : equal ? `A partes iguales entre ${people.length}${cents === null ? "" : `: ${cents % people.length ? "unos " : ""}${euros(Math.floor(cents / people.length))} cada uno`}.` : "Cada uno paga según cuántos ha tomado.";
        how.replaceChildren(`${cents === null ? "Sin precio va a ojo." : now.n > 1 ? `${now.n} son ${euros(cents)}.` : ""} ${among}`.trim(), oddText(now) || "");
        sayLater(how);
      };
      price.addEventListener("input", () => {
        now.text = price.value;
        now.before = false;
        tell();
      });
      const way = (whole, text) => h("button", { type: "button", class: "pick-one half", key: `whole-${whole}`, "aria-pressed": String(now.whole === whole), on: () => ((now.whole = whole), drawSheet()) }, text);
      const toggle = (id) => {
        if (now.who[id]) delete now.who[id];
        else now.who[id] = 1;
        drawSheet();
      };
      const among = state.people.filter(({ id, gone }) => !gone || now.who[id] || line);
      const everybody = among.every(({ id }) => now.who[id]);
      tell();
      return [
        h(
          "form",
          {
            on(event) {
              event.preventDefault();
              if (!now.name.trim()) return complain("what", name);
              const fault = amountFault(now.text, now.whole ? 1 : now.n);
              if (fault) return complain(fault, price);
              if (!Object.keys(now.who).length) return complain("who-had");
              Object.assign(now, { touched: true, ask: false, doubt: null, asked: undefined, kept: false });
              draft.spread = false;
              if (line) Object.assign(line, now);
              else draft.lines.push({ ...now, uid: lineCount++ });
              leave();
            },
          },
          h("div", { class: "field" }, h("label", { for: "line-name" }, "¿Qué es?"), name),
          h("div", { class: "field" }, h("p", { class: "label" }, "¿Cuántos?"), stepper("Cuántos", now.n, 1, (n) => ((now.n = n), drawSheet()))),
          h("div", { class: "field" }, h("label", { for: "line-price" }, "¿Cuánto cuesta?"), h("div", { class: "amount" }, price, h("span", { "aria-hidden": true }, "€"))),
          now.n > 1 && h("div", { class: "halves", role: "group", "aria-label": "Ese precio es" }, way(false, "Cada uno"), way(true, "Todo junto")),
          h("div", { class: "field" }, h("p", { class: "label", id: "who-had" }, "¿Quién lo ha tomado?"), h("div", { class: "chips", role: "group", "aria-labelledby": "who-had" }, among.map((person) => h("button", { type: "button", class: "pick-one", key: `had-${person.id}`, "aria-pressed": String(Boolean(now.who[person.id])), on: () => toggle(person.id) }, face(person), h("span", {}, person.name))))),
          h(
            "div",
            { class: "halves" },
            among.length > 2 && h("button", { type: "button", class: "link", key: "all", on: () => ((now.who = everybody ? {} : Object.fromEntries(among.map(({ id }) => [id, now.who[id] ?? 1]))), drawSheet()) }, everybody ? "Quitar a todos" : "Marcar a todos"),
            !apart && Object.keys(now.who).length > 1 && h("button", { type: "button", class: "link", key: "apart", on: () => ((apart = true), drawSheet()) }, "Unos más que otros"),
          ),
          apart &&
            h(
              "ul",
              { class: "rows" },
              among.filter(({ id }) => now.who[id]).map((person) => h("li", {}, h("span", { class: "who" }, h("span", {}, person.name)), stepper(person.name, now.who[person.id], 1, (units) => ((now.who[person.id] = units), drawSheet())))),
            ),
          how,
          h("div", { class: "bar" }, h("button", { class: "main" }, line ? "Guardar" : "Añadir")),
        ),
        line && h("button", { type: "button", class: "link", key: "drop", on: () => (draft.lines.splice(draft.lines.indexOf(line), 1), (draft.spread = false), draft.lines.length || Object.assign(draft, { lines: null, ready: false, ticket: null }), leave()) }, "Quitar esta línea"),
        h("button", { type: "button", class: "link", key: "leave-line", on: leave }, "Volver sin cambiar nada"),
      ];
    },
  };
};

/**
 * An amount, or the bar's prices, and who paid it. `explain` says in words what comes of the
 * amount typed so far, and `view` gives this same sheet to come back to.
 */
function moneyForm(draft, { optional, explain, view, action, small }) {
  const input = h("input", { id: "total", key: "total", inputmode: "decimal", autocomplete: "off", enterkeyhint: "done", "aria-describedby": "how" });
  input.value = draft.total;
  const how = h("div", { class: "stack muted", id: "how" });
  const difference = h("div", { class: "stack" });
  const prices = () => (draft.rounds().length ? openSheet(barSheet(draft, view)) : complain("which-rounds"));
  /** The total read stays, as if somebody had typed it. */
  const onlyTotal = () => {
    draft.read = undefined;
    dropTicket(draft);
    draft.lines = null;
    drawSheet();
    sheet.querySelector("#total").focus({ preventScroll: true });
  };
  const noted = h("div");
  let who = null;
  const tell = () => {
    const result = draft.ready && sharesOf(draft);
    const fromPot = who?.get() === POT && potOpen();
    const question = questionNow();
    input.placeholder = result && !draft.total ? euros(result.total, false) : "";
    how.replaceChildren(
      ...[explain(result ? result.total : typedTotal(draft), fromPot, Boolean(result)), ...(result && !question ? partsList(result) : [])].filter(Boolean),
    );
    if (result) noted.replaceChildren(linesList(draft.lines, typedTotal(draft), true));
    nag.hidden = true;
    difference.replaceChildren(...(question ? [nag, ...question] : result && result.off !== 0 ? offText(result) : []));
    // One way to the prices is enough, and a question has its own.
    if (toPrices) toPrices.hidden = Boolean(question);
    if (!result) sayLater(how);
  };
  const offText = ({ off, added, total }) => [
    h("p", { class: draft.spread ? "muted" : "down" }, `Los precios suman ${euros(added)} y la cuenta es de ${euros(total)}: ${off > 0 ? "faltan" : "sobran"} ${euros(Math.abs(off))}.`),
    h(
      "button",
      { type: "button", class: "option", key: "spread", "aria-pressed": String(draft.spread), on: () => ((draft.spread = !draft.spread), tell(), difference.querySelector("button").focus()) },
      h("strong", {}, off > 0 ? "Repartir lo que falta" : "Repartir lo que sobra"),
      h("span", {}, off > 0 ? "Una propina o un suplemento: más a quien más ha tomado." : "Un descuento: más a quien más ha tomado."),
    ),
  ];
  input.addEventListener("input", () => {
    draft.total = input.value;
    draft.spread = false;
    tell();
  });
  /** What the ticket does not explain and nobody has said yet what to do with. */
  const gapNow = () => {
    const gap = draft.ready && draft.ticket && draft.kit.gapOf(draft.ticket, draft.lines.map(readLine), typedTotal(draft));
    return gap && draft.agreed !== gapMark(gap) ? gap : null;
  };
  const strayNow = () => (draft.ready && draft.ticket ? draft.kit.strayOf(draft.lines.map(readLine), typedTotal(draft)) : null);
  /** What has to be answered before paying, one thing at a time; null when there is nothing. */
  const questionNow = () => {
    const stray = strayNow();
    if (stray) return strayText(stray);
    const gap = gapNow();
    return gap && gapText(gap);
  };
  const nag = h("p", { class: "guess-text", id: "gap-nag", hidden: true }, REASONS["ticket-gap"]);
  /** The question from its first word, with nothing over it. */
  const toQuestion = () => {
    const first = difference.querySelector("button");
    // Moving the focus can cut the notice short for who listens to it: the button says it too.
    first.setAttribute("aria-describedby", "gap-nag gap");
    first.focus({ preventScroll: true });
    difference.scrollIntoView({ block: "start", behavior: "instant" });
  };
  const settle = (change) => () => {
    change();
    drawSheet();
    const next = sheet.querySelector("#gap ~ button");
    if (!next) return sheet.querySelector('[data-key="to-prices"]').focus({ preventScroll: true });
    next.focus({ preventScroll: true });
    next.parentElement.scrollIntoView({ block: "start", behavior: "instant" });
  };
  const way = (key, title, text, on) => h("button", { type: "button", class: "option", key, on }, h("strong", {}, title), h("span", {}, text));
  /** What the ticket has and nobody ordered here, when it may be an order that is missing or is most of the total. */
  const strayText = ({ kind, lines, offers, cents }) => {
    const names = list(lines.map((line) => `«${lineTitle(line)}»`));
    const among = here().length;
    const forAll = way("stray-all", kind === "same" ? "No: es de todos" : "Es de todos", `${euros(cents)}, a partes iguales${among > 1 ? ` entre ${among}` : ""}.`, settle(() => lines.forEach((line) => Object.assign(line, { ask: false, touched: true }))));
    const others = ticketWithout(draft, lines);
    return [
      h("p", { class: "down", id: "gap" }, kind === "same" ? `El ticket dice ${names}, y nadie lo ha pedido aquí.` : `${names}: ${euros(cents)} del ticket que nadie ha pedido aquí.`),
      h("p", {}, kind === "same" ? offers.length > 1 ? "¿Es algo de lo que pedisteis?" : offers[0].absent ? `¿Es lo que pedisteis como ${askedTitle(offers[0])}?` : `Pedisteis ${askedTitle(offers[0])} y en el ticket hay ${offers[0].n}. ¿Es lo que falta?` : "¿De quién es?"),
      ...offers.slice(0, OFFERED).map((order) => way(`stray-is-${order.uid}`, `Sí: ${askedTitle(order)}`, `${hadBy({ ...order, n: order.asked ?? order.n })}.`, settle(() => joinLine(draft, lines[0], order)))),
      forAll,
      lines.length === 1 && way("stray-who", "Es de alguien", "Di quién lo ha tomado.", () => openSheet(lineSheet(draft, lines[0], view))),
      others && way("stray-other", "No es nuestro", `Se quita, y la cuenta queda en ${euros(others.total ?? 0)}.`, settle(() => notOurs(draft, lines))),
      way("gap-prices", "Volver a los precios", lines.length > 1 ? "Para decirlo de cada cosa." : "Para mirarlos con calma.", prices),
    ].filter(Boolean);
  };
  const gapMark = ({ missing, blank }) => [typedTotal(draft), missing, ...blank.map(({ uid }) => uid)].join();
  const gapText = (gap) => {
    const { kind, missing, explained, blank } = gap;
    const names = list(blank.map(lineTitle));
    /** The orders that are not on the ticket cost nothing, and its discount or its VAT goes to all. */
    const free = () => {
      for (const line of blank) Object.assign(line, { text: "0", read: "0", whole: false, absent: false, kept: false, touched: true });
      draft.spread = explained !== 0;
    };
    const share = () => {
      free();
      draft.lines.push(readAs({ ...typedLine({ name: "Sin leer en el ticket", n: 1, cents: missing, who: Object.fromEntries(here().map(({ id }) => [id, 1])) }), ticket: true, touched: true }));
    };
    const theirs = () => {
      // Several with nothing else to share stay as a guess, and say so.
      if (blank.length > 1 && !explained) return void (draft.agreed = gapMark(gap));
      const prices = draft.kit.theirPrices(state, draft.lines, gap, typedTotal(draft));
      blank.forEach((line, i) => readAs(Object.assign(line, typedLine({ ...line, cents: prices[i] }), { uid: line.uid, absent: false, kept: false, touched: true })));
      draft.spread = explained !== 0;
    };
    const said = {
      lost: `Faltan ${euros(missing)} que no he sabido leer en el ticket.`,
      free: `La cuenta ya cuadra sin ${names}.`,
      unread: "En el ticket no se leen todos los precios.",
    }[kind];
    return [
      h("p", { class: "down", id: "gap" }, said),
      h("p", {}, kind === "lost" ? `Tampoco encuentro ${names}. ¿De qué son?` : kind === "free" ? "¿Lo cobraron?" : `Sin precio: ${names}. Iría a ojo.`),
      kind === "lost" && way("gap-share", "Repartirlos entre todos", `A partes iguales. ${names}, a 0 €.`, settle(share)),
      kind === "lost" && way("gap-theirs", `Son de ${names}`, blank.length > 1 ? "Van a ojo: más a lo que suele costar más." : `${euros(missing)}: ${hadBy(blank[0])}.`, settle(theirs)),
      kind === "free" && way("gap-free", "No lo cobraron", `${names}, a 0 €.`, settle(free)),
      kind === "unread" && way("gap-guess", "Dejarlo a ojo", `Lo que falta para los ${euros(typedTotal(draft))}: ${names}.`, settle(() => (draft.agreed = gapMark(gap)))),
      way("gap-prices", "Volver a los precios", "Para ponerlos bien a mano.", prices),
    ].filter(Boolean);
  };
  const doubts = draft.ready && draft.ticket ? draft.kit.pending(draft.lines.map(readLine)).length : 0;
  const toPrices = draft.ready && h("button", { type: "button", class: doubts > 0 ? "wide loose" : undefined, key: "to-prices", on: prices }, doubts === 0 ? "Cambiar" : doubts === 1 ? "Queda 1 cosa del ticket por mirar" : `Quedan ${doubts} cosas del ticket por mirar`);
  who = payerField(draft.payer, () => {
    if (who) draft.payer = who.get();
    tell();
  });
  tell();
  return h(
    "form",
    {
      on(event) {
        event.preventDefault();
        if (draft.sending) return;
        if (draft.ticket && !draft.ready) return prices(), complain("ticket-prices");
        const cents = parseEuros(draft.total);
        if (amountFault(draft.total) === "too-much" || (cents === null && draft.ready && sharesOf(draft).total > MOST)) return complain("too-much", input);
        if (Number.isNaN(cents) || (cents === null && !optional && !draft.ready)) return complain("cents", input);
        if (questionNow()) {
          nag.hidden = false;
          say(nag.textContent);
          return toQuestion();
        }
        if (draft.ready && sharesOf(draft).off !== 0 && !draft.spread) return complain("lines-total");
        if (who.get() === null) return complain("payer");
        if (who.get() === POT && !potOpen()) return (draft.payer = null), drawSheet(), complain("pot-gone");
        const held = draft.held();
        const over = !draft.ready && !draft.had && held && !pricesFit(state, held, cents);
        // Prices somebody else put are not taken away before saying so.
        if (over && draft.told !== draft.was) return (draft.told = draft.was), complain("over-prices");
        const lines = draft.ready && draft.lines.map(({ name, n, cents, who, of }) => ({ name, n, cents, who, ...(of ? { of } : {}) }));
        const more = lines ? { lines, seen: draft.mark, ...(draft.spread ? { spread: true } : {}) } : draft.had || over ? { lines: null } : {};
        const payer = who.get() === POT ? { payer: state.pot.keeper, pot: true } : { payer: who.get() };
        draft.sent = paidMark({ ...payer, cents, lines: "lines" in more ? more.lines : held?.lines });
        draft.sending = true;
        const sent = async () => action(event, { ...paidBy(who.get()), cents, ...(draft.was ? { was: draft.was } : {}), ...more });
        const failed = (error) => {
          complain("unknown");
          throw error;
        };
        sent().catch(failed).finally(() => {
          draft.sending = false;
          // What changed while it was on its way, unless it is noted already.
          if (drafts.get(draft.key) === draft && sheetView?.draft === draft) sheetView.follow?.();
        });
      },
    },
    !draft.ready && photoCard(draft, view, small),
    h("div", { class: "field" }, h("label", { for: "total" }, draft.ready ? "¿Cuánto ha sido?" : "O solo el total: ¿cuánto ha sido?"), h("div", { class: "amount" }, input, h("span", { "aria-hidden": true }, "€"))),
    draft.ready
      ? h(
          "section",
          { class: "till" },
          h("h2", {}, h("span", {}, "Precios del bar")),
          doubts > 0 && toPrices,
          noted,
          h("div", { class: "halves" }, doubts === 0 && toPrices, h("button", { type: "button", key: "no-prices", on: () => (Object.assign(draft, { lines: null, ready: false, spread: false, ticket: null }), drawSheet()) }, "Quitarlos")),
        )
      : h("button", { type: "button", class: draft.ticket ? "wide" : "link", key: "bar-prices", on: prices }, draft.ticket ? "Seguir con los precios del ticket" : "Poner los precios a mano"),
    draft.ticket && !draft.ready && h("button", { type: "button", class: "link", key: "only-total", on: onlyTotal }, "Pagar solo con el total, sin esos precios"),
    difference,
    who.node,
    how,
    h("div", { class: "bar" }, h("button", { class: "main" }, "Pagado")),
  );
}

const paySheet = (n, back) => {
  const find = () => state.rounds.find((one) => one.n === n);
  const round = find();
  const payer = round.pot || (round.payer === null && potOpen()) ? POT : round.payer ?? (round === current() && round.closer === state.me ? state.me : null);
  const draft = draftOf(`round-${n}`, find, payer, () => [find()]);
  const view = {
    reopen: () => find()?.state !== "void" && find()?.bill === undefined && paySheet(n, back),
    title: round.payer === null && round !== current() ? `¿Quién pagó la ronda ${place(round)}?` : "¿Quién paga?",
    keep: true,
    draft,
    follow: follower(draft),
    body: () => [
      moneyForm(draft, {
        optional: true,
        small: true,
        view: () => view,
        explain(cents, fromPot, priced) {
          const { total, estimate } = shares(state, find());
          if (fromPot) return h("p", {}, leftText((cents ?? estimate) - (find().pot ? total : 0)));
          if (priced) return null;
          return h("p", {}, cents === null ? `Si no lo sabes, déjalo vacío: contará ${euros(estimate)}, a ojo.` : splitText({ ...find(), lines: undefined }, cents));
        },
        action: (event, paid) => send(event, "pay", { round: n, ...paid }, () => (drafts.delete(draft.key), back ? openSheet(back()) : closeSheet())),
      }),
    ],
  };
  return view;
};

/** One bill for the rounds nobody has paid, or for some of them; with `id`, one already noted. */
const wholeBillSheet = (back, id) => {
  const old = state.bills.find((bill) => bill.id === id);
  const covers = () => (old ? roundsOf(state, state.bills.find((bill) => bill.id === id) ?? old) : liveRounds().filter(owing));
  const draft = draftOf(id === undefined ? newBillKey() : `bill-${id}`, () => state.bills.find((bill) => bill.id === id), old ? (old.pot ? POT : old.payer) : potOpen() ? POT : null, covers);
  const view = {
    reopen: () => covers().length > 0 && (!old || state.bills.some((bill) => bill.id === id)) && wholeBillSheet(back, id),
    title: "La cuenta",
    keep: true,
    draft,
    follow: follower(draft),
    body: () => [
      old ? h("p", {}, coversText(covers())) : whichRounds(draft, covers()),
      moneyForm(draft, {
        view: () => view,
        explain(cents, fromPot, priced) {
          if (fromPot) return h("p", {}, leftText((cents ?? 0) - (old?.pot ? billOf(state, old).total : 0)));
          if (priced) return null;
          const rule = state.byDrink ? "Cada uno paga a ojo, según lo que ha bebido" : "Cada uno paga según las rondas que ha bebido";
          return h("p", {}, cents === null ? `${rule}.` : `${rule}. A ti te tocan ${euros(billShares(state, draft.rounds(), cents).get(state.me) ?? 0)}.`);
        },
        action: (event, paid) => {
          const rounds = draft.rounds().map(({ n }) => n);
          if (!rounds.length) return Promise.resolve(complain(covers().length ? "which-rounds" : "no-rounds"));
          return send(event, "bill", { ...(old ? { bill: id } : { rounds }), ...paid }, () => (drafts.delete(draft.key), back ? openSheet(back()) : closeSheet()));
        },
      }),
    ],
  };
  return view;
};

const coversText = (rounds) => (rounds.length === 1 ? `De la ronda ${place(rounds[0])}.` : `De las rondas ${list(rounds.map((round) => String(place(round))))}.`);

/** The rounds a bill covers: all of them until somebody says otherwise, as when they were in two bars. */
function whichRounds(draft, rounds) {
  if (!rounds.length) return h("p", {}, REASONS["no-rounds"]);
  if (rounds.length === 1 && !draft.out.has(rounds[0].n)) return h("p", {}, coversText(rounds));
  const chosen = draft.rounds().length;
  return fold(
    "which-rounds",
    chosen === rounds.length ? `De las ${rounds.length} rondas sin pagar` : `De ${chosen} de las ${rounds.length} rondas sin pagar`,
    h("p", { class: "muted" }, "¿Habéis estado en dos bares? Deja solo las rondas de esta cuenta."),
    h(
      "div",
      { class: "stack", role: "group", "aria-label": "Rondas de esta cuenta" },
      rounds.map((round) =>
        h(
          "button",
          {
            type: "button",
            class: "option small",
            key: `covers-${round.n}`,
            "aria-pressed": String(!draft.out.has(round.n)),
            on() {
              if (!draft.out.delete(round.n)) draft.out.add(round.n);
              followOrders(draft);
              drawSheet();
            },
          },
          h("strong", {}, `Ronda ${place(round)}`),
          h("span", {}, lineText(round)),
        ),
      ),
    ),
  );
}

/** A bill already noted: what it covers, its prices and the ways to put it right. */
const billedSheet = (id) => ({
  title: "La cuenta",
  live: true,
  body() {
    const bill = state.bills.find((one) => one.id === id);
    if (!bill) return [h("p", {}, "Esta cuenta se ha deshecho.")];
    const { total, estimated } = billOf(state, bill);
    const back = () => billedSheet(id);
    return [
      h("p", {}, `Pagó ${payerName(bill)}: ${estimated ? "unos " : ""}${euros(total)}. ${coversText(roundsOf(state, bill))}`),
      estimated && !bill.lines && h("p", { class: "down" }, "Han cambiado los pedidos y ya no queda ningún precio: va a ojo hasta que pongáis lo que costó."),
      ...pricesNoted(bill, () => wholeBillSheet(back, id), !(bill.pot && !potOpen())),
      !(bill.pot && !potOpen()) && h("button", { type: "button", class: "wide", key: "fix-bill", on: () => openSheet(wholeBillSheet(back, id)) }, "Cambiar el importe o quién paga"),
      !(bill.pot && !potOpen()) && h("button", { type: "button", class: "link", key: "unbill", on: (event) => send(event, "unbill", { bill: id }, () => openSheet(billSheet())) }, "Deshacer la cuenta"),
    ];
  },
});

/** The bar's prices of a round or a bill, with the way in to put them; `view` gives the sheet that notes it. */
function pricesNoted(held, view, open) {
  const edit = () => {
    const money = view();
    openSheet(barSheet(money.draft, () => money));
  };
  if (!held.lines) return [open && h("button", { type: "button", class: "wide", key: "put-prices", on: edit }, "Poner los precios del bar")];
  const { parts, guessed } = lineShares(state, held.lines, held.cents);
  return [
    held.moved && open && h("p", { class: "down" }, "Ha cambiado un pedido después de poner los precios. Míralos y guárdalos otra vez."),
    h("section", { class: "till" }, h("h2", {}, h("span", {}, "Precios del bar")), linesList(held.lines, held.cents)),
    h("h2", {}, "A cada uno le toca"),
    partsList({ parts, guessed }),
    open && h("button", { type: "button", class: held.moved ? "main" : "wide", key: "put-prices", on: edit }, held.moved ? "Mirar los precios" : "Cambiar los precios"),
  ];
}

/** Rounds and bills already paid with no prices from the bar, which are shared by a rule or a guess. */
const unpriced = () => [
  ...liveRounds()
    .filter((round) => round.payer !== null && !round.lines && order(round).length > 0 && !(round.pot && !potOpen()))
    .map((round) => ({ key: `round-${round.n}`, name: `Ronda ${place(round)}`, text: lineText(round), view: (back) => paySheet(round.n, back) })),
  ...state.bills
    .filter((bill) => !bill.lines && roundsOf(state, bill).length > 0 && !(bill.pot && !potOpen()))
    .map((bill) => ({ key: `bill-${bill.id}`, name: `La cuenta de ${euros(billOf(state, bill).total)}`, text: coversText(roundsOf(state, bill)), view: (back) => wholeBillSheet(back, bill.id) })),
];

/** From the guesses to the real prices: of which round, when there are several. */
function realPrices(back) {
  const found = unpriced();
  const go = ({ view }) => {
    const money = view(back);
    openSheet(barSheet(money.draft, () => money));
  };
  if (!found.length) return null;
  const which = () => ({
    title: "¿Los precios de qué ronda?",
    body: () => found.map((one) => h("button", { type: "button", class: "option small", key: one.key, on: () => go(one) }, h("strong", {}, one.name), h("span", {}, one.text))),
  });
  return h("button", { type: "button", class: "wide", key: "real-prices", on: () => (found.length === 1 ? go(found[0]) : openSheet(which())) }, "Poner los precios del bar");
}

const pricesSheet = (back) => ({
  title: "Precios a ojo",
  keep: true,
  body() {
    const inputs = DRINKS.map(({ id, one, cents }) => {
      const input = h("input", { id: `price-${id}`, inputmode: "decimal", autocomplete: "off" });
      input.defaultValue = euros(state.prices[id] ?? cents, false);
      return { id, one, input };
    });
    return [
      h("p", {}, "Son una estimación, no lo que cobra tu bar: solo dicen cuánto más paga un cubata que un refresco. El total es siempre el de la cuenta."),
      h("p", {}, "¿Sabes lo que cuesta cada cosa? Con los precios del bar sale exacto."),
      realPrices(back ?? billSheet),
      state.payments.length > 0 && h("p", { class: "down" }, PAID_WARNING),
      h(
        "form",
        {
          on(event) {
            event.preventDefault();
            const prices = Object.fromEntries(inputs.map(({ id, input }) => [id, parseEuros(input.value)]));
            const bad = inputs.find(({ id, input }) => !prices[id] || amountFault(input.value));
            if (bad) return complain(amountFault(bad.input.value) ?? "cents", bad.input);
            // Only what was changed here, so two people editing do not undo each other.
            const changed = Object.fromEntries(inputs.filter(({ id, input }) => input.value !== input.defaultValue).map(({ id }) => [id, prices[id]]));
            const then = () => (back ? openSheet(back()) : closeSheet());
            if (Object.keys(changed).length === 0) return then();
            send(event, "prices", { prices: changed }, then);
          },
        },
        h("ul", { class: "rows" }, inputs.map(({ id, one, input }) => h("li", { class: "price" }, h("label", { for: input.id }, drinkIcon(id, "glass sticker"), one), input))),
        h("button", { class: "main" }, "Guardar precios"),
      ),
    ];
  },
});

/** The number people see: rounds taken back leave no gap. */
const place = (round) => liveRounds().indexOf(round) + 1;

/** Who paid a round or a bill. */
const payerName = ({ pot, payer }) => (pot ? "el bote" : nameOf(payer));

/** How a round was paid, in words. */
function paidText(round) {
  if (round.payer !== null) return `pagó ${payerName(round)}, ${euros(shares(state, round).total)}`;
  const bill = state.bills.find(({ id }) => id === round.bill);
  if (bill) return `en la cuenta que pagó ${payerName(bill)}`;
  return round.served ? "se paga al final" : "sin pagar";
}

const roundSheet = (n) => ({
  title: `Ronda ${place(state.rounds.find((round) => round.n === n))}`,
  live: true,
  body() {
    const round = state.rounds.find((one) => one.n === n);
    if (round.state === "void") return [h("p", {}, "Esta ronda se ha anulado.")];
    const sharedOut = (round.pot || state.bills.find(({ id }) => id === round.bill)?.pot) && !potOpen();
    const { total, estimated, parts } = shares(state, round);
    const alone = round.bill === undefined;
    const back = () => roundSheet(n);
    return [
      h("p", {}, round.payer !== null ? `Pagó ${payerName(round)}: ${euros(total)}${estimated ? ", a ojo" : ""}.` : !alone ? `Va ${paidText(round)}.` : round.served ? "Se paga al final, con la cuenta." : "Todavía no se ha apuntado quién paga."),
      alone && round.payer !== null && parts.size > 0 && !round.lines && h("p", { class: "muted" }, splitText(round)),
      alone && round.payer !== null && order(round).length > 0 && pricesNoted(round, () => paySheet(n, back), !(round.pot && !potOpen())),
      !alone && !sharedOut && h("button", { type: "button", class: "wide", key: "its-bill", on: () => openSheet(billedSheet(round.bill)) }, "Ver la cuenta y sus precios"),
      alone && !(round.pot && !potOpen()) && h("button", { type: "button", class: "wide", on: () => openSheet(paySheet(n, back)) }, round.payer ? "Cambiar el importe o quién paga" : "Apuntar quién paga"),
      h("h2", {}, "¿Quién pidió qué?"),
      h(
        "ul",
        { class: "rows" },
        state.people.map((person) => {
          const pick = round.picks[person.id];
          return h(
            "li",
            {},
            h(
              "button",
              { type: "button", class: "who", key: `edit-${person.id}`, on: () => openSheet(orderFor(n, person.id, back)) },
              (pick && stickerOf(pick)) ?? face(person),
              h("span", {}, person.name, h("small", {}, pick ? drinkName(pick) : "No pidió")),
            ),
            alone && round.payer !== null && !round.lines && pick && h("span", { class: "muted" }, parts.has(person.id) ? euros(parts.get(person.id)) : "No paga"),
            h("span", { class: "muted", "aria-hidden": true }, "✎"),
          );
        }),
      ),
      !sharedOut && cancelButton(round, closeSheet),
    ];
  },
});

function cancelButton(round, then) {
  return h(
    "button",
    {
      type: "button",
      class: "link",
      key: "void",
      on: () =>
        openSheet({
          title: "¿Anular la ronda?",
          body: () => [
            h("p", {}, "Se borra lo que ha pedido cada uno y no cuenta para nada."),
            h("button", { type: "button", class: "main", on: closeSheet }, "No, dejarla"),
            h("button", { type: "button", class: "wide", on: (event) => send(event, "void", { round: round.n }, () => (closeSheet(), then?.())) }, "Sí, anularla"),
          ],
        }),
    },
    "Anular esta ronda",
  );
}

/** A payment, in the words of whoever is looking, to go inside a sentence. */
const paidWords = ({ from, to, cents }) =>
  from === state.me ? `has pagado ${euros(cents)} a ${nameOf(to)}` : `${nameOf(from)} ${to === state.me ? `te ha pagado ${euros(cents)}` : `ha pagado ${euros(cents)} a ${nameOf(to)}`}`;
const paymentText = (payment) => paidWords(payment).replace(/^has/, "Has");

/** The accounts again, where they were left before a question. */
const backToBill = (top) => () => {
  openSheet(billSheet());
  sheet.scrollTop = top;
};

/** A payment changes everybody's accounts, so it is asked first; `yes` gets the tap that says so. */
function ask(title, text, yesLabel, noLabel, yes) {
  const back = backToBill(sheet.scrollTop);
  openSheet({
    title,
    body: () => [
      h("p", {}, text),
      h("button", { type: "button", class: "main", key: "yes", on: (event) => yes(event, back) }, yesLabel),
      h("button", { type: "button", class: "wide", key: "no", on: back }, noLabel),
    ],
  });
}

const settleDebt = (debt) =>
  ask("¿Seguro?", `Se apunta que ${paidWords(debt)}.`, "Sí, está pagado", "Todavía no", (event, back) => {
    const before = new Set(state.payments.map(({ id }) => id));
    send(event, "settle", debt, () => (back(), tellPaid(debt, before)));
  });

const undoPayment = ({ id, ...debt }) =>
  ask("¿Lo deshacemos?", `Deja de contar que ${paidWords(debt)}.`, "Sí, deshacerlo", "No, dejarlo", (event, back) => send(event, "unsettle", { payment: id }, back));

/** Says that a payment is noted, or that somebody changed the accounts first. */
function tellPaid({ from, to, cents }, before) {
  const payment = state.payments.find((one) => !before.has(one.id) && one.from === from && one.to === to && one.cents === cents);
  if (!payment) return complain("debt-changed");
  tell(`${paymentText(payment)}.`, (event) => send(event, "unsettle", { payment: payment.id }, () => tell("Deshecho: vuelve a estar pendiente.")));
}

const doneButton = (debt, list) =>
  h("button", { type: "button", key: `paid-${list}-${debt.from}-${debt.to}`, "aria-label": `Hecho: ${paidWords(debt)}`, on: () => settleDebt(debt) }, "Hecho");

/** One payment of this phone's that leaves somebody even, with its "Hecho". */
const debtRow = (debt) =>
  h(
    "li",
    { class: "debt" },
    h("span", { class: "who" }, debt.from === state.me ? h("span", {}, "Debes a ", h("strong", {}, nameOf(debt.to))) : h("span", {}, h("strong", {}, nameOf(debt.from)), " te debe")),
    h("span", { class: "sum" }, euros(debt.cents)),
    doneButton(debt, "mine"),
  );

/** Every payment, together by who receives it: the name is read once and the total is in sight. */
function byReceiver(transfers) {
  return [...new Set(transfers.map(({ to }) => to))].map((to) => {
    const debts = transfers.filter((debt) => debt.to === to);
    return h(
      "section",
      { class: "till" },
      h("h2", {}, face(state.people.find(({ id }) => id === to)), h("span", {}, to === state.me ? "Cobras tú" : `Cobra ${nameOf(to)}`), h("span", { class: "sum" }, euros(debts.reduce((sum, { cents }) => sum + cents, 0)))),
      h(
        "ul",
        { class: "rows" },
        debts.map((debt) => h("li", {}, h("span", { class: "who" }, h("span", {}, debt.from === state.me ? h("strong", {}, "Tú") : nameOf(debt.from))), h("span", { class: "sum" }, euros(debt.cents)), doneButton(debt, "all"))),
      ),
    );
  });
}

/** How each one stands: who is owed first, then who owes, then who is even. */
function standings(all) {
  const order = (balance) => (balance > 0 ? 0 : balance < 0 ? 1 : 2);
  const people = state.people.map((person) => ({ person, ...all.get(person.id) }));
  people.sort((a, b) => order(a.balance) - order(b.balance) || Math.abs(b.balance) - Math.abs(a.balance));
  return h(
    "ul",
    { class: "rows" },
    people.map(({ person, paid, drank, balance }) =>
      h(
        "li",
        {},
        h("span", { class: "who" }, face(person), h("span", {}, person.name, h("small", {}, paid > 0 ? `Le toca ${euros(drank)}, puso ${euros(paid)}` : `Le toca ${euros(drank)}`))),
        h("span", { class: `balance ${balance > 0 ? "up" : balance < 0 ? "down" : "muted"}` }, balance > 0 ? `Le deben ${euros(balance)}` : balance < 0 ? `Debe ${euros(-balance)}` : potOpen() ? "" : "En paz"),
      ),
    ),
  );
}

/** The rest of the accounts, one folded line per question. */
function detail(all, transfers, others, rounds, guesses) {
  const done = state.payments.length + state.bills.length;
  return h(
    "div",
    { class: "folds" },
    others.length > 0 && fold("debts", `Quién paga a quién (${transfers.length})`, byReceiver(transfers)),
    done > 0 &&
      fold(
        "done",
        `Ya pagado (${done})`,
        h(
          "ul",
          { class: "rows" },
          state.bills.map(({ id, payer, pot }, i) =>
            h("li", {}, h("button", { type: "button", class: "who", key: `billed-${id}`, on: () => openSheet(billedSheet(id)) }, h("span", {}, `La cuenta: ${payerName({ pot, payer })}, ${billOf(state, state.bills[i]).estimated ? "unos " : ""}${euros(billOf(state, state.bills[i]).total)}`, h("small", {}, coversText(roundsOf(state, state.bills[i])), " ✎"))), !(pot && !potOpen()) && h("button", { type: "button", key: `unbill-${id}`, on: (event) => send(event, "unbill", { bill: id }) }, "Deshacer")),
          ),
          state.payments.map((payment) =>
            h("li", {}, h("span", { class: "who" }, h("span", {}, `✓ ${paymentText(payment)}`)), h("button", { type: "button", key: `undo-${payment.id}`, "aria-label": `Deshacer: ${paidWords(payment)}`, on: () => undoPayment(payment) }, "Deshacer")),
          ),
        ),
      ),
    fold("people", "Cómo va cada uno", standings(all)),
    h("button", { type: "button", class: "link", key: "help", on: () => openSheet(helpSheet("help-sums", backToBill(sheet.scrollTop))) }, "¿Cómo se calcula?"),
    state.pot !== null &&
      fold(
        "puts",
        "Lo puesto en el bote",
        h(
          "ul",
          { class: "rows" },
          state.pot.puts.map(({ id, person, cents }) =>
            h("li", {}, h("span", { class: "who" }, h("span", {}, `${nameOf(person)}: ${euros(cents)}`)), potOpen() && h("button", { type: "button", key: `unput-${id}`, "aria-label": `Quitar del bote ${euros(cents)} de ${nameOf(person)}`, on: (event) => send(event, "unput", { put: id }) }, "Quitar")),
          ),
        ),
      ),
    rounds.length > 0 &&
      fold(
        "rounds",
        `Rondas (${rounds.length})`,
        guesses > 0 && h("p", { class: "muted" }, guesses === 1 ? "Una ronda va con precios a ojo." : `${guesses} rondas van con precios a ojo.`),
        h(
          "ul",
          { class: "rows" },
          rounds.map((round) =>
            h(
              "li",
              {},
              h("button", { type: "button", class: "who", key: `round-${round.n}`, on: () => openSheet(roundSheet(round.n)) }, h("span", {}, `Ronda ${place(round)} · ${paidText(round)}`, h("small", {}, lineText(round)))),
              h("span", { class: "muted", "aria-hidden": true }, "✎"),
            ),
          ),
        ),
      ),
  );
}

const photoHint = () => h("p", { class: "photo-hint" }, photoArt(), h("span", {}, "Con una foto del ticket, cada uno paga justo lo suyo."));

/** What is still to be noted down: one button per round, or one for all when the bar charges at the end. */
function toPay() {
  const rounds = liveRounds().filter(owing);
  if (!rounds.length) return null;
  const whole = (kind) => h("button", { type: "button", class: kind, key: "whole", on: () => openSheet(wholeBillSheet(billSheet)) }, rounds.length === 1 ? "Ya tenemos la cuenta" : `Ya tenemos la cuenta (${rounds.length} rondas)`);
  if (state.atEnd || rounds.every((round) => round.served)) return [whole("main"), photoHint()];
  return [
    rounds.map((round) => h("button", { type: "button", class: "main", key: `unpaid-${round.n}`, on: () => openSheet(paySheet(round.n, billSheet)) }, `¿Quién pagó la ronda ${place(round)}?`)),
    rounds.length > 1 && whole("wide"),
    photoHint(),
  ];
}

/** What was noted before an order changed, until somebody looks at it. */
function toLookAt() {
  const { rounds, bills } = toReview(state);
  return [
    ...rounds.map((round) => h("button", { type: "button", class: "wide loose", key: `moved-${round.n}`, on: () => openSheet(roundSheet(round.n)) }, `Ha cambiado un pedido: mira los precios de la ronda ${place(round)}`)),
    ...bills.map(({ id, lines }) => h("button", { type: "button", class: "wide loose", key: `moved-bill-${id}`, on: () => openSheet(billedSheet(id)) }, lines ? "Ha cambiado un pedido: mira los precios de la cuenta" : "Han cambiado los pedidos: pon lo que costó la cuenta")),
  ];
}

/** Money put in by several at once: one amount, the same for everybody marked. */
const putSheet = (back) => {
  const chosen = new Set(here().map(({ id }) => id));
  const after = state.pot?.puts.length ?? 0;
  return {
    title: after ? "Poner más" : "¿Ponéis bote?",
    keep: true,
    body() {
      const input = h("input", { id: "put", inputmode: "decimal", autocomplete: "off", enterkeyhint: "done", "aria-describedby": "in-all" });
      const all = h("p", { class: "muted", id: "in-all" });
      const tell = () => {
        const cents = parseEuros(input.value);
        all.textContent = cents && chosen.size ? `${after ? "Entran" : "En total,"} ${euros(cents * chosen.size)}.` : "";
        sayLater(all);
      };
      input.addEventListener("input", tell);
      const chips = here().map((person) =>
        h(
          "button",
          {
            type: "button",
            class: "pick-one",
            "aria-pressed": "true",
            on(event) {
              if (!chosen.delete(person.id)) chosen.add(person.id);
              event.currentTarget.setAttribute("aria-pressed", String(chosen.has(person.id)));
              tell();
            },
          },
          face(person),
          h("span", {}, person.name),
        ),
      );
      return [
        !after && h("p", {}, "Lo guardas tú. Si lo va a guardar otra persona, que lo apunte desde su móvil."),
        h(
          "form",
          {
            on(event) {
              event.preventDefault();
              const cents = parseEuros(input.value);
              if (!cents || amountFault(input.value)) return complain(amountFault(input.value) ?? "cents", input);
              if (!chosen.size) return complain("people");
              send(event, "put", { cents, people: [...chosen], after }, () => (back ? openSheet(back()) : closeSheet()));
            },
          },
          h("div", { class: "field" }, h("label", { for: "put" }, "¿Cuánto pone cada uno?"), h("div", { class: "amount" }, input, h("span", { "aria-hidden": true }, "€"))),
          h("div", { class: "chips", role: "group", "aria-label": "Quién pone" }, chips),
          all,
          h("div", { class: "bar" }, h("button", { class: "main" }, after ? "Añadir al bote" : "Hacer bote")),
        ),
      ];
    },
  };
};

/** Closing it cannot be taken back, so it is asked first. */
const shareSheet = () => ({
  title: "¿Repartir el bote?",
  live: true,
  body: () => [
    h("p", {}, `${leftText()} Con lo que ha puesto y bebido cada uno, saldrá quién le da cuánto a quién.`),
    h("p", { class: "muted" }, "Después ya no se puede pagar con él."),
    h("button", { type: "button", class: "main", on: (event) => send(event, "share", {}, () => openSheet(billSheet())) }, "Repartirlo"),
    h("button", { type: "button", class: "wide", on: () => openSheet(billSheet()) }, "Todavía no"),
  ],
});

/** The pot in the accounts: what is left in it while it is open. */
function potCard() {
  if (!potOpen()) return null;
  return h(
    "section",
    { class: "card" },
    h("h2", {}, "El bote"),
    h("p", {}, leftText(), ` Lo ${state.pot.keeper === state.me ? "guardas tú" : `guarda ${nameOf(state.pot.keeper)}`}.`),
    h("div", { class: "halves" }, h("button", { type: "button", key: "put", on: () => openSheet(putSheet(billSheet)) }, "Poner más"), h("button", { type: "button", key: "share", on: () => openSheet(shareSheet()) }, "Repartirlo")),
  );
}

const potButton = (back) => state.pot === null && here().length > 1 && h("button", { type: "button", class: "link", key: "pot", on: () => openSheet(putSheet(back)) }, "¿Ponéis bote?");

/** Over this many people owing me, one total and the list folded. */
const MANY = 3;

const billSheet = () => ({
  title: "La dolorosa",
  live: true,
  body() {
    const all = accounts(state);
    const transfers = settle(state);
    const mine = transfers.filter(({ from, to }) => from === state.me || to === state.me);
    const others = transfers.filter((transfer) => !mine.includes(transfer));
    const rounds = liveRounds().filter((round) => round.state === "closed" && order(round).length);
    const settled = rounds.filter((round) => !owing(round));
    const guesses = settled.filter((round) => round.payer !== null && shares(state, round).estimated).length;
    const exact = (round) => Boolean((round.bill === undefined ? round : state.bills.find(({ id }) => id === round.bill))?.lines);
    const uneven = !state.byDrink && settled.some((round) => !exact(round) && shares(state, round).uneven);
    const me = state.people.find((person) => person.id === state.me);
    return [
      !rounds.length && !potOpen() && h("p", {}, "Todavía no hay nada que pagar. ¡Pedid algo!"),
      potCard(),
      toPay(),
      toLookAt(),
      settled.length > 0 && [
        mine.length === 0
          ? !potOpen() && h("p", { class: "even" }, "Estás en paz")
          : mine.length > MANY && mine.every(({ to }) => to === state.me)
            ? [h("p", { class: "even" }, `Te deben ${euros(mine.reduce((sum, { cents }) => sum + cents, 0))} entre ${mine.length}`), fold("owed", "Quién te debe", h("ul", { class: "rows" }, mine.map(debtRow)))]
            : h("ul", { class: "rows" }, mine.map(debtRow)),
        state.payments.some(({ from, to }) => from === state.me || to === state.me) &&
          h("ul", { class: "paid" }, state.payments.filter(({ from, to }) => from === state.me || to === state.me).map((payment) => h("li", {}, `✓ ${paymentText(payment)}`))),
        transfers.length > 0 && shareButton(transfers),
      ],
      rounds.length > 0 &&
        h(
          "button",
          { type: "button", class: "option", key: "split", on: () => openSheet(splitSheet(billSheet)) },
          h("strong", {}, state.byDrink ? "Cada uno paga lo suyo" : "A partes iguales"),
          h("span", {}, uneven ? "Hay copas caras y baratas. ¿Lo cambiamos?" : settled.some(exact) ? "Donde hay precios del bar, cada uno paga lo suyo." : state.byDrink ? "A ojo, con precios aproximados. Toca para cambiarlo." : "Toca para cambiar cómo se reparte."),
        ),
      potButton(billSheet),
      (rounds.length > 0 || state.pot !== null) && detail(all, transfers, others, rounds, guesses),
      h("button", { type: "button", class: "wide", key: "leave", on: (event) => send(event, "gone", { person: state.me, gone: !me.gone }) }, me.gone ? "He vuelto" : "Me voy ya: no me esperéis"),
      state.bell && h("button", { type: "button", class: "link", key: "bell-off", on: stopRinging }, "No me avises de las rondas"),
    ];
  },
});

function shareButton(transfers) {
  const text = ["🍻 La penúltima: para quedar en paz", ...transfers.map(({ from, to, cents }) => `• ${nameOf(from)} → ${nameOf(to)}: ${euros(cents)}`)].join("\n");
  return h("a", { class: "button", href: whatsApp(text), target: "_blank", rel: "noreferrer" }, "Enviar las cuentas por WhatsApp");
}

const peopleSheet = () => ({
  title: "En la mesa",
  live: true,
  body: () => [
    h(
      "ul",
      { class: "rows" },
      [...here(), ...state.people.filter((person) => person.gone)].map((person) =>
        h("li", {}, h("span", { class: "who" }, face(person), h("span", {}, person.name, person.id === state.me ? h("small", {}, "Tú") : person.gone && h("small", {}, "Ya se ha ido")))),
      ),
    ),
    h("button", { type: "button", class: "wide", key: "invite-3", on: () => openSheet(inviteSheet()) }, "Invitar a alguien más"),
  ],
});

const nameSheet = () => ({
  title: "¿Cómo se llama la mesa?",
  keep: true,
  body() {
    const input = h("input", { id: "tab-name", maxlength: 30, autocomplete: "off", enterkeyhint: "done", placeholder: "Vermú del 31" });
    input.value = state.name ?? "";
    return [
      h("p", {}, "Para reconocerla luego en «Tus mesas». La verá todo el mundo."),
      h(
        "form",
        {
          on(event) {
            event.preventDefault();
            send(event, "name", { name: input.value }, closeSheet);
          },
        },
        h("div", { class: "field" }, h("label", { for: "tab-name" }, "Nombre"), input),
        h("button", { class: "main" }, "Guardar"),
      ),
    ];
  },
});

/* ---- The table ---- */

function header() {
  const balance = accounts(state).get(state.me)?.balance ?? 0;
  const count = here().length;
  return h(
    "header",
    { class: "top" },
    h("a", { class: "button back", href: "/", key: "home", "aria-label": "Tus mesas" }, backIcon()),
    h("h1", {}, h("button", { type: "button", class: "title", key: "name", "aria-description": "Cambiar el nombre de la mesa", on: () => openSheet(nameSheet()) }, h("span", { class: "called" }, title()), h("small", {}, count === 1 ? "De momento, tú" : `Sois ${count}`))),
    h("button", { type: "button", key: "invite", on: () => openSheet(inviteSheet()) }, "Invitar"),
    h(
      "button",
      {
        type: "button",
        key: "bill",
        class: balance > 0 ? "owed" : balance < 0 ? "owes" : undefined,
        "aria-label": balance > 0 ? `Cuentas: te deben ${euros(balance)}` : balance < 0 ? `Cuentas: debes ${euros(-balance)}` : potOpen() ? `Cuentas. ${leftText()}` : undefined,
        on: () => openSheet(billSheet()),
      },
      balance === 0 ? (potOpen() ? `Bote ${Math.max(0, Math.floor(potOf(state).left / 100))} €` : "Cuentas") : `${balance > 0 ? "+" : "−"}${euros(Math.abs(balance))}`,
    ),
  );
}

/** Seconds to take back a call before the table hears of it. */
const TAKE_BACK = 3;
/**
 * The call being counted down on this phone; the server knows nothing of it yet.
 * @type {{ after: number, left: number, timer: number } | null}
 */
let calling = null;

function startCall(event) {
  if (calling || event.currentTarget.getAttribute("aria-busy") === "true") return;
  calling = { after: lastNumber(), left: TAKE_BACK, timer: setInterval(() => (--calling.left > 0 ? draw() : callNow()), 1000) };
  say(`Avisando a la mesa en ${TAKE_BACK} segundos. Puedes pararlo.`);
  draw();
}

function dropCall() {
  clearInterval(calling?.timer);
  calling = null;
}

function callNow() {
  const { after } = calling;
  dropCall();
  draw();
  send({ currentTarget: app.querySelector('[data-key="call"]') }, "call", { after });
}
// A phone put away has made up its mind; a page left for another has not.
document.addEventListener("visibilitychange", () => document.hidden && calling && callNow());
window.addEventListener("pagehide", dropCall);

function callingScreen() {
  return [
    h(
      "section",
      { class: "call-area" },
      h("p", { class: "even" }, "Avisando a la mesa…"),
      h("div", { class: "cap count-down", "aria-hidden": true }, capArt(), h("span", {}, String(calling.left))),
      h("button", { type: "button", class: "main", key: "take-back", on: () => (dropCall(), say("No se ha avisado a nadie."), draw()) }, "Ha sido sin querer"),
    ),
  ];
}

const callButton = () => h("button", { type: "button", class: "cap", key: "call", on: startCall }, capArt(), h("span", {}, "¡Otra", h("br"), "ronda!"));

/** `after` for the next call counts the rounds taken back too. */
const lastNumber = () => state.rounds.at(-1)?.n ?? 0;

/** Rounds left without a payer, for whoever pays as they go: the ones waiting for a bill are no loose end. */
const looseEnds = () =>
  liveRounds()
    .filter((round) => owing(round) && !round.served)
    .map((round) => h("button", { type: "button", class: "wide loose", key: `unpaid-${round.n}`, on: () => openSheet(paySheet(round.n)) }, `¿Quién pagó la ronda ${place(round)}?`));

function idleScreen(last) {
  return [
    here().length === 1 &&
      h("section", { class: "card" }, h("h2", {}, "Aquí falta gente"), h("p", {}, "Pasa el enlace y cada uno pide desde su móvil."), h("button", { type: "button", class: "wide", key: "invite-2", on: () => openSheet(inviteSheet()) }, "Invitar a la mesa")),
    ...looseEnds(),
    h(
      "section",
      { class: "call-area" },
      callButton(),
      here().length > 1 && h("button", { type: "button", class: "faces", key: "people", on: () => openSheet(peopleSheet()) }, h("span", { class: "visually-hidden" }, `En la mesa: ${list(here().map((person) => person.name))}`), here().map(face)),
      bellOffer(),
      !last && h("p", {}, "Cuando alguien diga «¡otra ronda!», que lo pulse. A todos les saldrá para pedir."),
      !last && potButton(),
      !last && helpLink("¿Primera vez? Cómo funciona"),
    ),
    last && order(last).length > 0 &&
      h(
        "section",
        { class: "card" },
        h("p", {}, h("strong", {}, `Ronda ${place(last)}: `), lineText(last), last.payer !== null && `. Pagó ${payerName(last)}, ${euros(shares(state, last).total)}.`, last.served && last.bill === undefined && last.payer === null && ". Se paga al final."),
        h("button", { type: "button", key: "fix", on: () => openSheet(roundSheet(last.n)) }, "Corregir algo"),
      ),
  ];
}

function askScreen(round) {
  const favourite = usual(state, state.me, round.n);
  return [
    h("section", { class: "asks" }, h("h2", {}, "¡Otra ronda!"), h("p", {}, round.by === state.me ? "La has pedido tú. ¿Qué quieres?" : `La pide ${nameOf(round.by)}. ¿Qué quieres?`)),
    round.by === state.me && round.state === "open" && cancelButton(round),
    favourite &&
      h(
        "button",
        { type: "button", class: "main same", key: "same", on: (event) => send(event, "pick", { round: round.n, person: state.me, ...favourite }, answered) },
        drinkIcon(keyOf(favourite)),
        h("span", {}, h("small", {}, "Lo mismo"), drinkName(favourite)),
      ),
    ...drinkMenu(round, state.me, answered),
  ];
}

function answered() {
  hushBell();
  changing = false;
  draw();
}

function sameFor(person, favourite, on) {
  const button = h("button", { type: "button", class: "coaster", key: `same-${person.id}`, "aria-label": `Lo mismo para ${person.name}: ${drinkName(favourite)}`, on }, drinkIcon(keyOf(favourite)));
  button.style.background = drinkColour(favourite.d);
  return button;
}

function waitScreen(round) {
  const mine = round.picks[state.me];
  const missing = here().filter((person) => !round.picks[person.id]);
  const done = state.people.filter((person) => round.picks[person.id] && person.id !== state.me);
  /** One phone carries the round: the one that called it. The others have nothing left to do. */
  const leads = round.by === state.me;
  const favourites = missing.filter((person) => usual(state, person.id, round.n)).length;
  const group = (key, title, ...children) => (leads ? h("section", { class: `card ${key}` }, h("h2", {}, title), children) : h("section", { class: `card ${key}` }, fold(key, title, children)));
  const close = (event) => {
    // The news may come before the answer, and another sheet be open by then: that one stays.
    const from = sheetView;
    return send(event, "close", { round: round.n }, () => sheetView === from && closeSheet());
  };
  return [
    leads && cancelButton(round),
    h(
      "section",
      { class: "card mine" },
      stickerOf(mine),
      h("p", {}, h("small", {}, "Lo tuyo"), mine.d === PASS ? "Esta la pasas" : drinkName(mine)),
      h("button", { type: "button", key: "change", on: () => ((changing = true), draw()) }, "Cambiar"),
    ),
    missing.length > 0 &&
      group(
        "missing",
        `Aún no han pedido: ${missing.length}`,
        h("p", { class: "muted" }, favourites ? "¿Sin móvil a mano? Toca su bebida para pedirle lo mismo." : "Si alguien no tiene el móvil a mano, pide tú en su lugar."),
        h(
          "ul",
          { class: "rows" },
          missing.map((person) => {
            const favourite = usual(state, person.id, round.n);
            const pick = (more) => (event) => send(event, "pick", { round: round.n, person: person.id, ...more });
            return h(
              "li",
              {},
              h("span", { class: "who" }, face(person), h("span", {}, person.name)),
              favourite && sameFor(person, favourite, pick(favourite)),
              h("button", { type: "button", key: `for-${person.id}`, "aria-label": `Pedir por ${person.name}`, on: () => openSheet(orderFor(round.n, person.id)) }, "Pedir"),
            );
          }),
        ),
        favourites > 1 && h("button", { type: "button", class: "wide", key: "same-all", on: (event) => send(event, "same", { round: round.n }) }, favourites === missing.length ? "Lo mismo para todos" : `Lo mismo para ${favourites}`),
        h("a", { class: "button", href: whatsApp(`🍻 ¡Otra ronda! Di qué quieres: ${link}`), target: "_blank", rel: "noreferrer" }, "Avisar por WhatsApp"),
      ),
    done.length > 0 &&
      group(
        "done",
        `Ya han pedido: ${done.length}`,
        h(
          "ul",
          { class: "rows" },
          done.map((person) =>
            h(
              "li",
              {},
              h(
                "button",
                { type: "button", class: "who", key: `done-${person.id}`, "aria-label": `Cambiar lo de ${person.name}: ${drinkName(round.picks[person.id])}`, on: () => openSheet(orderFor(round.n, person.id)) },
                stickerOf(round.picks[person.id]) ?? face(person),
                h("span", {}, person.name, h("small", {}, drinkName(round.picks[person.id]))),
              ),
            ),
          ),
        ),
      ),
    h("button", { type: "button", class: "wide", key: "add", on: () => openSheet(addSheet(round.n)) }, "+ Alguien sin móvil"),
    h(
      "div",
      { class: "bar" },
      h(
        "button",
        {
          type: "button",
          class: leads ? "main" : "link",
          key: "bar",
          on: (event) =>
            missing.length === 0
              ? close(event)
              : openSheet({
                  title: missing.length === 1 ? `Falta ${missing[0].name}` : `Faltan ${missing.length}`,
                  body: () => [
                    h("p", {}, missing.length === 1 ? "¿Te vas a la barra ya? Podrá pedir a última hora." : `${list(missing.map((person) => person.name))} no han contestado. Podrán pedir a última hora.`),
                    h("button", { type: "button", class: "main", on: close }, "Me voy a la barra"),
                    h("button", { type: "button", class: "wide", on: closeSheet }, "Esperar un poco"),
                  ],
                }),
        },
        leads ? "Voy a la barra" : "Voy yo a la barra",
      ),
    ),
  ];
}

function ticketScreen(round) {
  const lines = order(round);
  const mine = round.picks[state.me];
  const carries = (round.closer ?? round.by) === state.me;
  const pay = () => openSheet(paySheet(round.n));
  const serve = (event) => send(event, "serve", { round: round.n });
  return [
    !mine && h("button", { type: "button", class: "main", key: "late", on: () => ((changing = true), draw()) }, "¡Esperad, que yo también quiero!"),
    h(
      "section",
      { class: "ticket", "aria-labelledby": "ticket" },
      h("h2", { id: "ticket" }, `Ronda ${place(round)}: para la barra`),
      lines.length === 0
        ? h("p", {}, "Nadie quiere nada. Qué raro.")
        : h(
            "ul",
            {},
            lines.map(({ key, name, count, people, late }) =>
              h(
                "li",
                {},
                h("span", { class: "count" }, String(count)),
                h("span", { class: "what" }, name, late && h("span", {}, " ", h("span", { class: "late" }, "¡De última hora!"))),
                drinkIcon(key),
                h("span", { class: "names" }, list(people.map(nameOf))),
              ),
            ),
          ),
    ),
    h("button", { type: "button", class: "link", key: "fix", on: () => openSheet(roundSheet(round.n)) }, "Corregir algo"),
    h(
      "div",
      { class: "bar" },
      lines.length > 0 &&
        carries && [
          state.atEnd ? h("button", { type: "button", class: "main", key: "serve", on: serve }, "Ya está pedida") : h("button", { type: "button", class: "main", key: "pay", on: pay }, "¿Quién paga?"),
          state.atEnd ? h("button", { type: "button", class: "link", key: "pay", on: pay }, "Esta la pagamos ahora") : h("button", { type: "button", class: "wide", key: "serve", on: serve }, "Nos lo cobran todo al final"),
        ],
      lines.length > 0 && !carries && !state.atEnd && h("button", { type: "button", class: "link", key: "pay", on: pay }, "Apuntar quién paga"),
      (!carries || lines.length === 0) && h("button", { type: "button", class: lines.length ? "link" : "main", key: "call", on: startCall }, "¡Otra ronda!"),
    ),
  ];
}

function screen() {
  if (calling) return callingScreen();
  const last = current();
  if (!last) return idleScreen();
  const mine = last.picks[state.me];
  if (last.state === "open") return !mine || changing ? askScreen(last) : waitScreen(last);
  if (atTheBar()) return changing ? askScreen(last) : ticketScreen(last);
  return idleScreen(last);
}

/** Redraws a part of the page and leaves the focus on the same control, if it is still there. */
function keepFocus(parent, children) {
  const key = parent.contains(document.activeElement) ? document.activeElement.dataset.key : undefined;
  parent.replaceChildren(...children.flat(Infinity).filter(Boolean));
  const same = key && parent.querySelector(`[data-key="${CSS.escape(key)}"]`);
  if (!same) return;
  same.focus({ preventScroll: true });
  if (same.tagName === "INPUT") same.setSelectionRange(same.value.length, same.value.length);
}

/** Which screen is up: a new one is read from its top. */
let shown = "";

function draw() {
  document.title = `${title()} · La penúltima`;
  keepFocus(app, [header(), h("main", { class: "table", tabindex: "-1" }, ...screen())]);
  const round = current();
  const now = `${round?.n}-${round?.state}-${atTheBar()}-${Boolean(round?.picks[state.me])}-${changing}-${calling !== null}`;
  if (now !== shown) {
    window.scrollTo({ top: 0 });
    if (document.activeElement === document.body) app.querySelector("main").focus({ preventScroll: true });
  }
  shown = now;
  keepAwake(atTheBar());
}

/** The last round is closed and still on its way: not paid, not served, not in a bill. */
function atTheBar() {
  const last = current();
  return last?.state === "closed" && last.payer === null && !last.served && last.bill === undefined;
}
// The phone drops the lock when the page is left: it is asked for again on coming back.
document.addEventListener("visibilitychange", () => !document.hidden && state?.me && keepAwake(atTheBar()));

let lock = null;
/** The list stays lit while somebody reads it at the bar, where the phone allows it. */
async function keepAwake(wanted) {
  if (!wanted) {
    lock?.release();
    lock = null;
  } else if (!lock?.type || lock.released) {
    lock = await navigator.wakeLock?.request("screen").catch(() => null);
  }
}

function announce(round) {
  say(`¡Otra ronda! La pide ${nameOf(round.by)}.`);
  if (round.by !== state.me) navigator.vibrate?.([120, 60, 240]);
  shout.replaceChildren(h("strong", {}, "¡Otra", h("br"), "ronda!"), h("span", {}, round.by === state.me ? "Marchando" : `La pide ${nameOf(round.by)}`));
  shout.hidden = false;
  clearTimeout(announce.timer);
  announce.timer = setTimeout(() => (shout.hidden = true), 1500);
}
shout.addEventListener("click", () => (shout.hidden = true));

function onState(next) {
  const first = state === null;
  state = next;
  if (calling && calling.after !== lastNumber()) dropCall();
  if (state.me === null) return renderJoin();
  const last = current();
  const isNew = last?.state === "open" && last.n !== lastRound;
  if (last?.n !== lastRound || (last.state === "closed" && !atTheBar())) changing = false;
  if (isNew) {
    if (sheet.open && !sheetView?.keep) closeSheet();
    if (!first || !last.picks[state.me]) announce(last);
  }
  lastRound = last?.n ?? null;
  draw();
  if (sheet.open && sheetView?.live) drawSheet();
  if (sheet.open) sheetView?.follow?.();
  tidyLeft();
  remember();
  // Only a table one sits at: opening a stranger's link must not decide what a notification shows.
  const justSat = !seatedBefore;
  seatedBefore = true;
  if (justSat) rememberTable(location.pathname.slice(3));
  // The phone already lets this site ring, from another table: this one rings too.
  if (justSat && !state.bell && allowed() && storage.get("bell", false)) ringMe(null, true);
}

/* ---- The way in ---- */

const cheers = () => h("div", { class: "cheers" }, drinkIcon("cana"), drinkIcon("vermu"), drinkIcon("refresco"));

function nameForm(label, submit) {
  const input = h("input", { id: "name", maxlength: 20, autocomplete: "nickname", autocapitalize: "words", enterkeyhint: "go", placeholder: "Cómo te llaman" });
  input.value = storage.get("name", "");
  return h(
    "form",
    {
      on(event) {
        event.preventDefault();
        storage.set("name", input.value.trim());
        submit(event.submitter, input.value);
      },
    },
    h("div", { class: "field" }, h("label", { for: "name" }, "Tu nombre"), input),
    h("button", { class: "main" }, label),
  );
}

/** One of my tables on the start page. */
function tableCard(one) {
  const { token, since, people, balance = 0, open, owing } = one;
  const called = titleOf(one.name, one.host);
  const facts = [since && dayOf(since, Date.now()), people && (people === 1 ? "1 persona" : `${people} personas`)].filter(Boolean).join(" · ");
  return h(
    "li",
    {},
    h(
      "a",
      { class: "mesa", href: `/m/${token}` },
      h("span", { class: "who" }, h("span", {}, h("strong", {}, called), h("small", {}, facts))),
      open
        ? h("span", { class: "late" }, "¡Otra ronda!")
        : people && h("span", { class: `balance ${balance > 0 ? "up" : balance < 0 ? "down" : "muted"}` }, balance > 0 ? `Te deben ${euros(balance)}` : balance < 0 ? `Debes ${euros(-balance)}` : owing ? "Queda por pagar" : "En paz"),
    ),
    h("button", { type: "button", class: "close", key: `hide-${token}`, "aria-label": `Quitar de la lista: ${called}`, on: () => openSheet(hideSheet(one)) }, "✕"),
  );
}

/** Off this browser's list only: the table goes on, and its link brings it back. */
function hideTable(token) {
  storage.set("tables", storage.get("tables", []).filter((kept) => kept.token !== token));
  if (sheet.open) closeSheet();
  renderStart();
  app.querySelector("main").focus({ preventScroll: true });
}

const hideSheet = ({ token, name, host, balance = 0, open }) => ({
  title: `¿Quitar «${titleOf(name, host)}»?`,
  body: () => [
    balance !== 0 && h("p", { class: "down" }, balance > 0 ? `Todavía te deben ${euros(balance)}.` : `Todavía debes ${euros(-balance)}.`),
    open && h("p", { class: "down" }, "Hay una ronda en marcha."),
    h("p", { class: "muted" }, "Solo desaparece de tu lista. Los demás la siguen viendo, y vuelve si abres su enlace."),
    h("button", { type: "button", class: "main", on: closeSheet }, "Dejarla"),
    h("button", { type: "button", class: "wide", on: () => hideTable(token) }, "Quitarla de mi lista"),
  ],
});

/** Whether this is the page kept on the home screen, where a link from a chat does not open. */
const onHomeScreen = () => matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;

function pasteForm() {
  const input = h("input", { id: "pasted", inputmode: "url", autocomplete: "off", autocapitalize: "off", autocorrect: "off", spellcheck: "false", enterkeyhint: "go", placeholder: "https://…" });
  return h(
    "form",
    {
      on(event) {
        event.preventDefault();
        const token = input.value.match(/\/m\/([\w-]{22})(?![\w-])/)?.[1];
        if (token) location.assign(`/m/${token}`);
        else complain("link", input);
      },
    },
    h("h2", {}, "¿Te han pasado un enlace?"),
    h("div", { class: "field" }, h("label", { for: "pasted" }, "Pégalo aquí"), h("div", { class: "write" }, input, h("button", { class: "main" }, "Entrar"))),
  );
}

/** How many tables are asked for their news when the start page opens: the first ones, and the ones not asked for longest. */
const FRESH = 3;
const VERSION = "1.8.1";
const PRIVACY = "https://jorgelillo7.github.io/privacy/penultima/";
const PLAY = "https://play.google.com/store/apps/details?id=com.jorgelillo.penultima";
/** An iPad says it is a Mac, but no Mac has a touch screen. */
const onApple = /iPhone|iPad|iPod/.test(navigator.userAgent) || (/Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1);

const outside = (href, text) => h("a", { class: "button wide", href, target: "_blank", rel: "noopener" }, text);

const aboutSheet = () => ({
  title: "La penúltima",
  body: () => [
    h("p", { class: "muted" }, `Versión ${VERSION}`),
    h("p", {}, "Las rondas del bar entre amigos. Gratis, sin anuncios y sin rastreo. Hecha con cariño por Jorge Lillo."),
    h("p", {}, h("strong", {}, "Gracias a Cristina Nuño Sáiz"), ", que tuvo la idea. 🍻"),
    !onApple && outside(PLAY, "La app en Google Play"),
    outside(PRIVACY, "Política de privacidad"),
    h("p", { class: "muted" }, "Para mayores de edad. Bebe con moderación."),
  ],
});

function renderStart() {
  const tables = storage.get("tables", []);
  const cards = new Map(tables.map((one) => [one.token, tableCard(one)]));
  const rows = (list) => h("ul", { class: "rows" }, list.map(({ token }) => cards.get(token)));
  const { current: now, settled } = sorted(tables, Date.now());
  app.replaceChildren(
    h(
      "main",
      { class: "door", tabindex: "-1" },
      cheers(),
      h("h1", {}, "La penúltima"),
      tables.length > 0
        ? h("section", { class: "stack", "aria-labelledby": "mine" }, h("h2", { id: "mine" }, "Tus mesas"), now.length > 0 && rows(now), settled.length > 0 && fold("settled", `En paz: ${settled.length}`, rows(settled)), h("h2", {}, "¿Otra mesa?"))
        : h("p", { class: "line" }, "Cada uno pide desde su móvil. Tú solo lees la lista en la barra. Al final, haz una foto al ticket y salen las cuentas."),
      nameForm("Abrir mesa", (button, name) =>
        run(
          button,
          () => openTable(name),
          ({ token }) => {
            history.pushState(null, "", `/m/${token}`);
            enter(token, () => openSheet(inviteSheet()));
          },
        ),
      ),
      onHomeScreen() && pasteForm(),
      h(
        "p",
        { class: "muted" },
        "Sin cuentas ni instalar nada. Cada mesa se borra sola: a los 14 días si estáis en paz, a los 90 si alguien debe.",
      ),
      helpLink("Cómo funciona"),
      h("button", { type: "button", class: "link", key: "about", on: () => openSheet(aboutSheet()) }, "Información"),
    ),
  );
  const stale = [...tables].sort((a, b) => (a.seen ?? 0) - (b.seen ?? 0)).slice(0, FRESH);
  for (const one of new Set([...tables.slice(0, FRESH), ...stale])) refresh(one, cards.get(one.token));
}

/** Brings one card up to date, or takes it away if its table no longer exists. */
async function refresh(one, card) {
  let now = null;
  try {
    now = summary(one.token, await glance(one.token), Date.now(), one);
  } catch (error) {
    if (error.reason !== "table") return;
  }
  storage.set("tables", storage.get("tables", []).flatMap((kept) => (kept.token !== one.token ? [kept] : now ? [now] : [])));
  if (now) card.replaceWith(tableCard(now));
  else card.remove();
}

function renderJoin() {
  dropCall();
  const drawn = document.getElementById("already");
  if (drawn) return drawn.replaceWith(alreadyHere());
  if (sheet.open) closeSheet();
  app.replaceChildren(
    h(
      "main",
      { class: "door" },
      cheers(),
      h("h1", {}, title()),
      h("p", { class: "line" }, "Ya te están esperando."),
      nameForm("Entrar", (button, name) => run(button, () => table.join({ name }))),
      alreadyHere(),
    ),
  );
}

/** Who is at the table, for whoever comes back from another browser or phone to their seat. */
function alreadyHere() {
  return h(
    "section",
    { id: "already", class: "stack" },
    h("p", { class: "label", id: "seats" }, "¿Ya estás en la lista?"),
    h(
      "div",
      { class: "chips", role: "group", "aria-labelledby": "seats" },
      state.people.map((person) =>
        h(
          "button",
          {
            type: "button",
            class: "pick-one",
            on: () =>
              openSheet({
                title: `¿Eres ${person.name}?`,
                body: () => [
                  h("p", {}, "Entrarás en su sitio, con lo que ya ha pedido."),
                  h("button", { type: "button", class: "main", on: (event) => run(event.currentTarget, () => table.join({ person: person.id }), closeSheet) }, "Sí, soy yo"),
                  h("button", { type: "button", class: "wide", on: closeSheet }, "No"),
                ],
              }),
          },
          face(person),
          h("span", {}, person.name),
        ),
      ),
    ),
  );
}

function gone() {
  dropCall();
  storage.set("tables", storage.get("tables", []).filter(({ token }) => !location.pathname.endsWith(token)));
  app.replaceChildren(
    h("main", { class: "door" }, cheers(), h("h1", {}, "Esta mesa ya no está"), h("p", { class: "line" }, "Las mesas se borran solas cuando pasa un tiempo sin usarlas. ¿Abrimos otra?"), h("a", { class: "button main", href: "/" }, "Abrir mesa")),
  );
}

function remember() {
  const token = location.pathname.slice(3);
  const tables = storage.get("tables", []);
  storage.set("tables", keep(tables, { ...summary(token, state, Date.now(), tables.find((one) => one.token === token)), sat: Date.now() }));
}

function enter(token, then) {
  link = `${location.origin}/m/${token}`;
  let lost = false;
  app.replaceChildren(h("main", { class: "door" }, cheers(), h("p", { class: "line", role: "status" }, "Buscando la mesa…")));
  table = follow(token, onState, gone, (arrived, reason) => {
    if (arrived && unsent) {
      if (Date.now() - unsent.since < FRESH_TAP) resend();
    } else if (arrived && lost) hush();
    if (!arrived && !lost) complain(reason === "day-over" ? reason : "offline-news");
    lost = !arrived;
  });
  // The first read found no network: there is no table to ask about yet, so nothing else tries.
  const again = () => !state && !document.hidden && resend(true);
  window.addEventListener("online", again);
  document.addEventListener("visibilitychange", again);
  return run(null, () => table.start(), then);
}
REASONS["offline-news"] = "Sin conexión con la mesa. Puede faltar algo.";

const address = location.pathname.match(/^\/m\/([\w-]{22})$/);
if (address) readyTools().then(() => enter(address[1]));
else renderStart();
window.addEventListener("popstate", () => location.reload());
// Coming back to the start page shows it as it was left: its tables are read again.
window.addEventListener("pageshow", (event) => event.persisted && document.getElementById("mine") && renderStart());
