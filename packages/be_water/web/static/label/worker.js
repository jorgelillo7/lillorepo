// Reads labels and cuts bottles out, away from the page so it never freezes. Nothing leaves the browser.
// Messages in: {id, files, job: "label" | "text" | "bottle", picture}. Out: {id, loading | step | done | failed}.

import * as ort from "./vendor/ort.wasm.min.mjs";
import { bottleOnWhite } from "./cutout.js";
import { agreed, isAboutMinerals, linesOf, mineralsIn, tableIn } from "./label.js";
import { textReader, turned } from "./ocr.js";

/** Kept by the browser once downloaded. A change of these files is a new name, here and in `config.READER_FILES`. */
const CACHE = "reader-1";
/** Size and hash of each file as published: a file that is not that one is refused. */
const FILES = {
  "bottle.onnx": [4574861, "sha384-UpjzLoU+lZEVpKFraDciVxXXwOeulVBvJo0I/V2HCFa+3IfH/NVWG+LnDKlaZDM4"],
  "find.onnx": [4826518, "sha384-/GxxLrDt2KOoFUMLijL/crn4/tLCJipCEanvFXQTvh6XTyhj+Ew1vBRJjZqUB1uV"],
  "ort-wasm-simd-threaded.wasm": [14848852, "sha384-bQJgW/bZhNOlc9KU45Zu0dyd0EFfNpkOZjfHyH/90dkZQSBBGkFTsAJaabSyYA4Z"],
  "read.onnx": [8042023, "sha384-S5niZF9f82Q+G0BX6N+CXv8oAgPqoQc4w2DXIIwOtePcsir4nrUc7pTi0psfZlWp"],
};

/** @type {Map<string, Promise<any>>} */
const ready = new Map();
const once = (name, make) => {
  if (!ready.has(name)) ready.set(name, make().catch((error) => { ready.delete(name); throw error; }));
  return ready.get(name);
};

/** One of the files, from the browser's own store or from the network. */
async function bytesOf(base, name, told) {
  const url = `${base}/${name}`;
  const cache = await self.caches?.open(CACHE).catch(() => null);
  const kept = await cache?.match(url);
  const answer = kept ?? (await fetch(url, { integrity: FILES[name][1], referrerPolicy: "no-referrer" }));
  if (!answer.ok) throw new Error(`${name}: ${answer.status}`);
  const copy = kept ? null : answer.clone();
  const parts = [];
  const from = answer.body.getReader();
  for (;;) {
    const { done, value } = await from.read();
    if (done) break;
    parts.push(value);
    told(value.length);
  }
  // A full or private store only means downloading it again.
  if (copy) await cache?.put(url, copy).catch(() => {});
  return new Uint8Array(await new Blob(parts).arrayBuffer());
}

/** The models of a job, loaded the first time it is asked for. */
async function models(base, names, tell) {
  const missing = ["ort-wasm-simd-threaded.wasm", ...names].filter((name) => !ready.has(name));
  const all = missing.reduce((sum, name) => sum + FILES[name][0], 0);
  let come = 0;
  const told = (/** @type {number} */ more) => tell({ loading: Math.min(1, (come += more) / all) });
  const engine = once("ort-wasm-simd-threaded.wasm", async () => {
    ort.env.wasm.numThreads = 1;
    ort.env.wasm.wasmBinary = (await bytesOf(base, "ort-wasm-simd-threaded.wasm", told)).buffer;
    ort.env.wasm.wasmPaths = { mjs: new URL("./vendor/ort-wasm-simd-threaded.mjs", import.meta.url).href };
  });
  return Promise.all(names.map((name) => once(name, async () => {
    const [bytes] = await Promise.all([bytesOf(base, name, told), engine]);
    return ort.InferenceSession.create(bytes, { logSeverityLevel: 3 });
  })));
}

async function reader(base, tell) {
  const [find, read] = await models(base, ["find.onnx", "read.onnx"], tell);
  const letters = await once("letters", async () => (await fetch(new URL("./letters.json", import.meta.url))).json());
  return textReader(ort, { find, read, letters });
}

/** The minerals of a label and every line of text on it. */
async function readLabel(piecesOf, picture, tell) {
  const weight = (pieces) => pieces.filter(isAboutMinerals).length;
  let first = await piecesOf(picture, 1280);
  tell({ step: 1 / 3 });
  // A bottle photographed lying down.
  let turn = 0;
  if (weight(first) < 2) for (const quarter of [1, 3]) {
    const other = await piecesOf(turned(picture, quarter), 1280);
    if (weight(other) > weight(first) + 1) [first, turn] = [other, quarter];
  }
  if (turn) picture = turned(picture, turn);
  const lines = [linesOf(first)];
  const zone = tableIn(first, picture);
  if (zone) for (const side of [1280, 1600]) {
    lines.push(linesOf(await piecesOf(picture, side, zone, 1.8)));
    tell({ step: lines.length / 3 });
  }
  return { minerals: agreed(lines.map(mineralsIn)).minerals, lines: lines.toReversed().flat() };
}

async function work({ files, job, picture }, tell) {
  if (job === "bottle") {
    const [model] = await models(files, ["bottle.onnx"], tell);
    return bottleOnWhite(ort, model, picture);
  }
  const piecesOf = await reader(files, tell);
  if (job === "label") return readLabel(piecesOf, picture, tell);
  return { minerals: {}, lines: linesOf(await piecesOf(picture, 1600)) };
}

/** What an earlier reader kept is never asked for again. */
async function forgetOld() {
  for (const name of (await self.caches?.keys()) ?? []) if (name.startsWith("reader-") && name !== CACHE) await caches.delete(name);
}
forgetOld().catch(() => {});

let last = Promise.resolve();
self.onmessage = ({ data }) => {
  const tell = (/** @type {object} */ what) => self.postMessage({ id: data.id, ...what });
  // One at a time: two at once would take twice the memory of a phone.
  last = last.then(() => work(data, tell)).then((done) => tell({ done }), (error) => tell({ failed: String(error?.message ?? error) }));
};
