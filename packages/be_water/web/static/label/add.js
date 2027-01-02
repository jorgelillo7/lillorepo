// The add-water form: reads the label and cuts the bottle out in the browser, then sends what it found with
// the photos. When any of it fails the photos still go, and the form is filled by hand.

/** As many pixels as a phone's own camera; more only costs memory. */
const MOST_PIXELS = 12e6;

const files = document.querySelector("[data-reader-files]")?.getAttribute("data-reader-files") ?? "";
/** @type {Worker | null} */
let worker = null;
let count = 0;
/** @type {Map<number, { tell: (what: any) => void, settle: (done: any) => void, fail: (error: Error) => void }>} */
const waiting = new Map();

function ask(job, picture, tell = () => {}) {
  if (!worker) {
    worker = new Worker(new URL("./worker.js", import.meta.url), { type: "module" });
    worker.onmessage = ({ data }) => {
      const one = waiting.get(data.id);
      if (!one) return;
      if (!("done" in data) && !("failed" in data)) return one.tell(data);
      waiting.delete(data.id);
      if ("failed" in data) one.fail(new Error(data.failed));
      else one.settle(data.done);
    };
    worker.onerror = (event) => {
      for (const one of waiting.values()) one.fail(new Error(event.message || "worker"));
      waiting.clear();
      worker?.terminate();
      worker = null;
    };
  }
  const id = ++count;
  return new Promise((settle, fail) => {
    waiting.set(id, { tell, settle, fail });
    worker?.postMessage({ id, files, job, picture }, [picture.data.buffer]);
  });
}

/** A chosen photo as pixels, upright. */
async function pixelsOf(file) {
  const bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
  const k = Math.min(1, Math.sqrt(MOST_PIXELS / (bitmap.width * bitmap.height)));
  const canvas = Object.assign(document.createElement("canvas"), { width: Math.round(bitmap.width * k), height: Math.round(bitmap.height * k) });
  const context = /** @type {CanvasRenderingContext2D} */ (canvas.getContext("2d", { willReadFrequently: true }));
  context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  bitmap.close();
  const { width, height, data } = context.getImageData(0, 0, canvas.width, canvas.height);
  canvas.width = canvas.height = 0;
  return { width, height, data };
}

async function jpegOf(picture) {
  const canvas = Object.assign(document.createElement("canvas"), { width: picture.width, height: picture.height });
  canvas.getContext("2d")?.putImageData(new ImageData(picture.data, picture.width, picture.height), 0, 0);
  return /** @type {Promise<Blob | null>} */ (new Promise((settle) => canvas.toBlob(settle, "image/jpeg", 0.92)));
}

const $ = (/** @type {string} */ id) => /** @type {any} */ (document.getElementById(id));

function steps() {
  const form = $("photo-form");
  if (!form) return;
  const bar = $("reader-bar");
  const say = (text, value = null) => {
    // Said aloud by screen readers each time it is written.
    if ($("reader-state").textContent !== text) $("reader-state").textContent = text;
    bar.hidden = value === null;
    if (value !== null) bar.value = value;
  };
  const shown = (doing) => (what) => {
    if (what.loading !== undefined) say("Preparando el lector (la primera vez se descarga)…", what.loading);
    else if (what.step !== undefined) say(doing, what.step);
  };
  /** What each photo gave, still being worked out or already known. */
  const found = { photo: Promise.resolve(null), beauty: Promise.resolve(null), bottle: Promise.resolve(null) };
  let turn = 0;
  /** What came of the label, to say again once the bottle is cut out. */
  let outcome = "";

  const cut = (file) => {
    const mine = ++turn;
    $("bottle").hidden = true;
    found.bottle = pixelsOf(file)
      .then((picture) => ask("bottle", picture, shown("Recortando la botella…")))
      .then(async (picture) => {
        const jpeg = picture && (await jpegOf(picture));
        if (!jpeg || mine !== turn) return null;
        URL.revokeObjectURL($("bottle-photo").src);
        $("bottle-photo").src = URL.createObjectURL(jpeg);
        $("bottle").hidden = false;
        return jpeg;
      })
      .catch(() => null)
      .finally(() => say(outcome));
  };

  form.photo.addEventListener("change", () => {
    const [file] = form.photo.files;
    if (!file) return;
    say(outcome = "Leyendo la etiqueta…", 0);
    const reading = pixelsOf(file)
      .then((picture) => ask("label", picture, shown("Leyendo la etiqueta…")))
      .then((done) => {
        const many = Object.keys(done.minerals).length;
        say(outcome = many ? `Etiqueta leída: ${many} valores.` : "No veo la tabla de minerales. Prueba más de cerca, o sigue y rellena a mano.");
        return done;
      })
      .catch(() => {
        say(outcome = "No he podido leer la etiqueta aquí. Sigue y rellena a mano.");
        return null;
      });
    found.photo = reading;
    if (!form.beauty.files.length) cut(file);
  });
  form.beauty.addEventListener("change", () => {
    const [file] = form.beauty.files;
    if (!file) return;
    found.beauty = pixelsOf(file).then((picture) => ask("text", picture, shown("Leyendo el frontal…"))).catch(() => null);
    cut(file);
  });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    $("processing").hidden = false;
    form.querySelector("button").disabled = true;
    const [label, front, bottle] = await Promise.all([found.photo, found.beauty, found.bottle]);
    form.photo_reading.value = label ? JSON.stringify(label) : "";
    form.beauty_reading.value = front ? JSON.stringify(front) : "";
    if (bottle && $("bottle-use").checked) {
      const carried = new DataTransfer();
      carried.items.add(new File([bottle], "bottle.jpg", { type: "image/jpeg" }));
      form.studio.files = carried.files;
    }
    form.submit();
  });
  // Back from a failed save can restore this page as it was left.
  addEventListener("pageshow", () => {
    $("processing").hidden = true;
    form.querySelector("button").disabled = false;
  });
}

/** The face with the origin: only its text is sent, never the photo. */
function origin() {
  const button = $("origin-read");
  const photo = $("origin");
  if (!button || !photo) return;
  let read = false;
  button.addEventListener("click", async (event) => {
    if (read || !photo.files.length) return;
    event.preventDefault();
    button.disabled = true;
    button.textContent = "Leyendo…";
    const done = await pixelsOf(photo.files[0]).then((picture) => ask("text", picture)).catch(() => null);
    $("origin_reading").value = done ? JSON.stringify(done) : "";
    photo.disabled = read = true;
    button.disabled = false;
    button.click();
  });
}

/** A value looked at and changed is no longer in doubt. */
function doubts() {
  for (const field of document.querySelectorAll(".field--doubt")) {
    field.addEventListener("input", () => {
      field.classList.remove("field--doubt");
      document.getElementById(`${field.id}-doubt`)?.remove();
      field.removeAttribute("aria-describedby");
    }, { once: true });
  }
}

steps();
origin();
doubts();
