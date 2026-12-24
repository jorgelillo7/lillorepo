import { el, when, getJSON, post, postPhoto, plural, showError } from "/common.js";
import { Failure, canRetry, failureKind, messageFor } from "/failure.js";
import { byPerson } from "/people.js";

const rows = document.getElementById("rows");
const dialog = document.getElementById("giftDialog");
const form = document.getElementById("giftForm");
const fields = {
  title: document.getElementById("giftTitle"),
  recipient: document.getElementById("giftFor"),
  category: document.getElementById("giftKind"),
  detail: document.getElementById("giftDetail"),
  note: document.getElementById("giftNote"),
};
const preview = document.getElementById("preview");
const formError = document.getElementById("giftError");
const save = document.getElementById("giftSave");
let list = { gifts: [], recipients: [], categories: [] };
let editing = null;
let chosen = null;
let previewUrl = null;

// A photo is resized and re-encoded through a canvas before it leaves the phone: a canvas
// writes a fresh JPEG, so the EXIF (GPS included) never goes up, and the upload is small.
// The Worker strips and checks it again.
const LONG_EDGE = 1280;
const QUALITY = 0.82;

async function decode(file) {
  try {
    return await createImageBitmap(file, { imageOrientation: "from-image" });
  } catch {
    const url = URL.createObjectURL(file);
    try {
      const image = new Image();
      image.src = url;
      await image.decode();
      return image;
    } finally {
      URL.revokeObjectURL(url);
    }
  }
}

async function resize(file) {
  const image = await decode(file);
  const width = image.width ?? image.naturalWidth;
  const height = image.height ?? image.naturalHeight;
  const scale = Math.min(1, LONG_EDGE / Math.max(width, height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(width * scale);
  canvas.height = Math.round(height * scale);
  canvas.getContext("2d").drawImage(image, 0, 0, canvas.width, canvas.height);
  return new Promise((resolve, reject) =>
    canvas.toBlob((blob) => (blob ? resolve(blob) : reject(new Error("canvas"))), "image/jpeg", QUALITY),
  );
}

function showPreview(source) {
  if (previewUrl) URL.revokeObjectURL(previewUrl);
  previewUrl = source instanceof Blob ? URL.createObjectURL(source) : null;
  preview.src = previewUrl ?? source ?? "";
  preview.hidden = !preview.src;
}

for (const button of document.querySelectorAll("[data-pick]")) {
  button.addEventListener("click", () => document.getElementById(button.dataset.pick).click());
}

for (const id of ["photoCamera", "photoLibrary"]) {
  const input = document.getElementById(id);
  input.addEventListener("change", async () => {
    const file = input.files[0];
    input.value = "";
    if (!file) return;
    formError.hidden = true;
    try {
      chosen = await resize(file);
      showPreview(chosen);
    } catch {
      chosen = null;
      formError.textContent = "No se ha podido leer esa foto. Prueba con otra.";
      formError.hidden = false;
    }
  });
}

function openForm(gift) {
  editing = gift;
  chosen = null;
  formError.hidden = true;
  document.getElementById("giftHeading").textContent = gift ? "Editar regalo" : "Añadir regalo";
  fields.recipient.replaceChildren(
    el("option", { value: "" }, "Sin destinatario"),
    ...list.recipients.map((r) => el("option", { value: r.id }, r.label)),
  );
  fields.category.replaceChildren(
    el("option", { value: "" }, "Sin tipo"),
    ...list.categories.map((c) => el("option", { value: c.id }, c.label)),
  );
  fields.title.value = gift?.title ?? "";
  fields.recipient.value = gift?.for ?? "";
  fields.category.value = gift?.category ?? "";
  fields.detail.value = gift?.detail ?? "";
  fields.note.value = gift?.note ?? "";
  showPreview(gift?.photo ?? null);
  dialog.showModal();
}

const FAILED = {
  photo: "La foto no es válida. Haz otra.",
  "photo-size": "La foto es demasiado grande.",
  title: "Falta el nombre del regalo.",
};

/** Cloudflare's refusals (429, 5xx) are no answer of the Worker's, and carry no JSON. */
const refused = (response) => response.status === 429 || response.status >= 500;

async function reason(response) {
  if (refused(response)) return messageFor("save", failureKind(response.status));
  const { error } = await response.json().catch(() => ({}));
  return FAILED[error] ?? "No se ha podido guardar. Prueba otra vez.";
}

/** What to tell the owner when a write threw: no answer at all, or an error already worded. */
const wording = (error) => (error instanceof Failure ? messageFor("save", error.kind) : error.message);

form.addEventListener("submit", async (event) => {
  if (event.submitter?.value !== "save") return;
  event.preventDefault();
  if (!form.reportValidity()) return;
  save.disabled = true;
  formError.hidden = true;
  try {
    let photo = editing?.photo;
    if (chosen) {
      const uploaded = await postPhoto("/admin/api/photo", chosen);
      if (!uploaded.ok) throw new Error(await reason(uploaded));
      photo = (await uploaded.json()).photo;
    } else if (!editing) {
      throw new Error("Falta la foto del regalo.");
    }
    const body = {
      title: fields.title.value,
      recipient: fields.recipient.value,
      category: fields.category.value,
      detail: fields.detail.value,
      note: fields.note.value,
      photo,
    };
    const response = await post(editing ? "/admin/api/gift/edit" : "/admin/api/gift/add", {
      ...body,
      ...(editing ? { id: editing.id } : {}),
    });
    if (!response.ok) throw new Error(await reason(response));
    dialog.close();
    await refresh();
  } catch (error) {
    formError.textContent = wording(error);
    formError.hidden = false;
  } finally {
    save.disabled = false;
  }
});

dialog.addEventListener("close", () => showPreview(null));

const occasionDialog = document.getElementById("occasionDialog");
const occasionForm = document.getElementById("occasionForm");
const occasionError = document.getElementById("occasionError");

function openOccasion() {
  occasionError.hidden = true;
  document.getElementById("occasionTitle").value = list.title ?? "";
  document.getElementById("occasionSubtitle").value = list.subtitle ?? "";
  const theme = document.getElementById("occasionTheme");
  theme.replaceChildren(...(list.themes ?? []).map((t) => el("option", { value: t.id }, t.label)));
  theme.value = list.theme ?? "navidad";
  const fieldset = document.getElementById("occasionRecipients");
  fieldset.replaceChildren(
    el("legend", {}, "Para quién"),
    ...list.recipients.map((recipient, index) =>
      el(
        "div",
        { class: "occasion-recipient", "data-id": recipient.id },
        el("input", {
          type: "text",
          value: recipient.label,
          maxlength: "40",
          required: "",
          autocomplete: "off",
          "aria-label": `Nombre ${index + 1}`,
        }),
        el("label", {}, el("input", { type: "checkbox", ...(recipient.active ? { checked: "" } : {}) }), "Activo"),
      ),
    ),
  );
  occasionDialog.showModal();
}

occasionForm.addEventListener("submit", async (event) => {
  if (event.submitter?.value !== "save") return;
  event.preventDefault();
  const recipients = [...document.querySelectorAll(".occasion-recipient")].map((row) => ({
    id: row.dataset.id,
    label: row.querySelector('input[type="text"]').value,
    active: row.querySelector('input[type="checkbox"]').checked,
  }));
  let response;
  try {
    response = await post("/admin/api/occasion", {
      title: document.getElementById("occasionTitle").value,
      subtitle: document.getElementById("occasionSubtitle").value,
      theme: document.getElementById("occasionTheme").value,
      recipients,
    });
  } catch (error) {
    occasionError.textContent = wording(error);
    occasionError.hidden = false;
    return;
  }
  if (!response.ok) {
    occasionError.textContent = refused(response)
      ? await reason(response)
      : "No se ha podido guardar: revisa que el título y los nombres no estén vacíos.";
    occasionError.hidden = false;
    return;
  }
  occasionDialog.close();
  await refresh();
});

document.getElementById("editOccasion").addEventListener("click", openOccasion);
document.getElementById("hideAll").addEventListener("click", () =>
  change("/admin/api/gift/hide-all", { hidden: true }, "¿Ocultar todos los regalos de la lista pública? Luego puedes mostrar uno a uno los que quieras."),
);
document.getElementById("showAll").addEventListener("click", () =>
  change("/admin/api/gift/hide-all", { hidden: false }, "¿Mostrar todos los regalos en la lista pública?"),
);
document.getElementById("addGift").addEventListener("click", () => openForm(null));

const peopleDialog = document.getElementById("peopleDialog");
document.getElementById("byPerson").addEventListener("click", () => {
  renderPeople();
  peopleDialog.showModal();
});

function personGift({ gift, claim }, time) {
  const meta = [gift.for && recipientName(gift.for), when(time)].filter(Boolean).join(" · ");
  return el(
    "li",
    {},
    el("img", { class: "thumb", src: gift.photo, alt: "" }),
    el("span", { class: "gift-name" }, gift.title, el("span", { class: "when" }, meta)),
  );
}

/** The «Por persona» sheet: each claimer with what they bought, then what they reserved. */
function renderPeople() {
  const groups = byPerson(list.gifts, state);
  document.getElementById("people").replaceChildren(
    ...(groups.length
      ? groups.map((group) =>
          el(
            "section",
            { class: "person" },
            el("h3", {}, group.name),
            el(
              "p",
              { class: "when" },
              [plural(group.bought.length, "comprado", "comprados"), plural(group.reserved.length, "reservado", "reservados")].join(" · "),
            ),
            group.bought.length > 0 && el("h4", {}, "Comprados"),
            group.bought.length > 0 && el("ul", { class: "person-gifts" }, group.bought.map((x) => personGift(x, x.claim.boughtAt))),
            group.reserved.length > 0 && el("h4", {}, "Reservados, sin comprar"),
            group.reserved.length > 0 &&
              el("ul", { class: "person-gifts" }, group.reserved.map((x) => personGift(x, x.claim.reservedAt))),
          ),
        )
      : [el("p", { class: "empty" }, "Nadie ha reservado nada todavía.")]),
  );
}

/** POST a change and say how it went; `answered` is true when the Worker replied, so the page may need reading again. A reply of `askAgainOn` is left for the caller to word. */
async function write(path, body, failed, askAgainOn = 0) {
  let response;
  try {
    response = await post(path, body);
  } catch (error) {
    showError(wording(error), { reveal: true });
    return { response: null, answered: false };
  }
  if (refused(response)) {
    showError(await reason(response), { reveal: true });
    return { response, answered: false };
  }
  showError(response.ok || response.status === askAgainOn ? "" : failed, { reveal: true });
  return { response, answered: true };
}

async function change(path, body, question) {
  if (question && !confirm(question)) return;
  const { answered } = await write(path, body, "No se ha podido guardar. Recarga y prueba otra vez.");
  if (answered) await refresh();
}

async function remove(gift, claim) {
  if (!confirm(`¿Borrar «${gift.title}»? No se puede deshacer.`)) return;
  const failed = "No se ha podido borrar. Recarga y prueba otra vez.";
  let { response, answered } = await write("/admin/api/gift/delete", { id: gift.id }, failed, 409);
  if (response?.status === 409) {
    const who = claim?.name ? ` por ${claim.name}` : "";
    if (!confirm(`«${gift.title}» está reservado${who}. ¿Borrarlo de todos modos? Se pierde la reserva.`)) return;
    ({ answered } = await write("/admin/api/gift/delete", { id: gift.id, force: true }, failed));
  }
  if (answered) await refresh();
}

function button(label, kind, handler) {
  const node = el("button", { class: `button ${kind}`, type: "button" }, label);
  node.addEventListener("click", handler);
  return node;
}

function recipientName(id) {
  const recipient = list.recipients.find((r) => r.id === id);
  if (!recipient) return id;
  return recipient.active === false ? `${recipient.label} (desactivado)` : recipient.label;
}

// Fixed glyphs from this file, never visitor text: the list's own stickers.
const CHECK = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m5 12.5 4.5 4.5L19 7"/></svg>';
const CLOCK = '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/></svg>';

function status(gift, claim) {
  if (gift.hidden) return el("span", { class: "state" }, "Oculto");
  if (!claim) return el("span", { class: "state" }, "Libre");
  const bought = Boolean(claim.boughtAt);
  const node = el("span", { class: `sticker inline ${bought ? "bought" : "reserved"}` }, bought ? "Comprado" : "Reservado");
  node.insertAdjacentHTML("afterbegin", bought ? CHECK : CLOCK);
  return node;
}

function render(state) {
  const claims = new Map(state.map((claim) => [claim.id, claim]));
  rows.replaceChildren(
    ...list.gifts.map((gift) => {
      const claim = claims.get(gift.id);
      // One action leads: what the owner most likely came to do with this gift.
      const lead =
        claim && !claim.boughtAt
          ? button("Marcar comprado", "secondary lead", () =>
              change("/admin/api/bought", { id: gift.id }, `¿Marcar «${gift.title}» como comprado?`),
            )
          : claim
            ? button("No está comprado", "ghost lead", () =>
                change("/admin/api/unbought", { id: gift.id }, `¿Quitar «${gift.title}» de comprados? Vuelve a estar reservado.`),
              )
            : null;
      const others = [];
      if (claim) {
        others.push(
          button("Liberar", "ghost", () =>
            change("/admin/api/release", { id: gift.id }, `¿Dejar «${gift.title}» libre otra vez? Se borra la reserva.`),
          ),
        );
      }
      const star = button("★ Destacado", "ghost star", () =>
        change("/admin/api/gift/feature", { id: gift.id, featured: !gift.featured }),
      );
      star.setAttribute("aria-pressed", String(Boolean(gift.featured)));
      others.push(star);
      others.push(button("Editar", "ghost", () => openForm(gift)));
      others.push(
        button(gift.hidden ? "Mostrar" : "Ocultar", "ghost", () =>
          change("/admin/api/gift/hide", { id: gift.id, hidden: !gift.hidden }),
        ),
      );
      others.push(button("Borrar", "ghost danger", () => remove(gift, claim)));
      const kind = gift.category && (list.categories.find((c) => c.id === gift.category)?.label ?? gift.category);
      const meta = [gift.for && recipientName(gift.for), kind].filter(Boolean).join(" · ");
      return el(
        "tr",
        { class: gift.hidden ? "is-hidden" : "" },
        el(
          "th",
          { scope: "row" },
          el(
            "div",
            { class: "gift-cell" },
            el("img", { class: "thumb", src: gift.photo, alt: "" }),
            el("span", { class: "gift-name" }, gift.featured ? `★ ${gift.title}` : gift.title, meta && el("span", { class: "when" }, meta)),
          ),
        ),
        el("td", { class: "state-cell" }, status(gift, claim)),
        el("td", { class: "col-who" }, claim ? (claim.name ?? "Sin nombre") : ""),
        el("td", { class: "col-reserved" }, when(claim?.reservedAt)),
        el("td", { class: "col-bought" }, when(claim?.boughtAt)),
        el("td", { class: "actions-cell" }, el("div", { class: "row" }, lead, ...others)),
      );
    }),
  );
  // What the public list shows: not hidden, and not for a switched-off recipient.
  const shown = list.gifts.filter((gift) => !gift.hidden && list.recipients.find((r) => r.id === gift.for)?.active !== false);
  const live = state.filter((claim) => shown.some((gift) => gift.id === claim.id));
  const bought = live.filter((claim) => claim.boughtAt).length;
  document.getElementById("counts").textContent = [
    plural(shown.length, "regalo", "regalos"),
    plural(shown.length - live.length, "libre", "libres"),
    plural(live.length - bought, "reservado", "reservados"),
    plural(bought, "comprado", "comprados"),
    ...(list.gifts.length > shown.length ? [plural(list.gifts.length - shown.length, "sin publicar", "sin publicar")] : []),
  ].join(" · ");
}

// Set while the alert holds a failed load, so only a good load clears it.
let loadFailed = false;

async function refresh() {
  try {
    [list, state] = await Promise.all([getJSON("/admin/api/gifts"), getJSON("/admin/api/state")]);
    document.documentElement.dataset.theme = list.theme ?? "navidad";
    if (loadFailed) showError("");
    loadFailed = false;
    render(state);
  } catch (error) {
    loadFailed = true;
    const kind = error instanceof Failure ? error.kind : "server";
    showError(messageFor("list", kind), { retry: canRetry("list", kind) ? refresh : null });
  }
}

let state = [];
await refresh();
