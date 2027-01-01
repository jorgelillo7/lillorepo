// The photo of a ticket, from the file to its lines of text. All of it happens in this phone: the
// photo is never sent nor kept, and what is downloaded is only the program that reads it.

import { agreed, hasLooseCounts } from "./ticket.js";

/** Where the reader's files are; the name changes with them, since the browser keeps them for good. */
const READER = "/vendor/tesseract-7.0.0/";
/** What each one takes to download, in bytes. */
export const PARTS = { "core.wasm.gz": 1_055_812, "spa.traineddata.gz": 1_127_456 };
export const DOWNLOAD = Object.values(PARTS).reduce((a, b) => a + b, 0);

/** With no news for this long, the download or the reading is given up. */
const QUIET = 25_000;
/** After this long, no more ways of reading a photo are tried. */
const PATIENCE = 12_000;
/** What the reading that only checks another one may take. */
const CHECKING = 8_000;
/** A phone's photo has far more than the letters need, and an iPhone's canvas takes 16 million at most. */
const MOST_PIXELS = 6_000_000;

/** The largest photo that is opened: whole in memory it takes four bytes a pixel. */
export const MOST_DECODED = 80_000_000;
/** The heaviest one, for those that do not say their size at the start. */
const MOST_BYTES = 40_000_000;

/** A picture in greys, a byte a pixel. @typedef {{ width: number, height: number, data: Uint8Array | Uint8ClampedArray }} Grey */
/** How much the top and the bottom of a sheet curl, as a part of its height; under zero, upwards. @typedef {[number, number]} Bend */
/** Corners as parts of the width and the height: top left, top right, bottom right, bottom left. @typedef {[number, number][]} Corners */

/** Why a photo could not be read: `unable`, `photo`, `huge`, `offline`, `slow`, `reader`, `cancelled`. */
export class Unread extends Error {
  /** @param {string} reason */
  constructor(reason) {
    super(reason);
    this.reason = reason;
  }
}

/** Whether this browser has what the reader needs; both came to iPhones in iOS 16.4. */
export const canRead = () => typeof WebAssembly === "object" && typeof DecompressionStream === "function" && typeof createImageBitmap === "function" && typeof Worker === "function" && typeof Array.prototype.findLast === "function";

/* ---- The picture ---- */

export function greyOf(/** @type {{ width: number, height: number, data: Uint8ClampedArray | Uint8Array }} */ { width, height, data }) {
  const grey = new Uint8Array(width * height);
  for (let i = 0; i < grey.length; i++) grey[i] = (data[i * 4] * 77 + data[i * 4 + 1] * 150 + data[i * 4 + 2] * 29) >> 8;
  return { width, height, data: grey };
}

/** A quarter turn to the right, `times` over. @param {Grey} grey @param {number} times @returns {Grey} */
export function turned(grey, times) {
  let { width, height, data } = grey;
  for (let turn = 0; turn < ((times % 4) + 4) % 4; turn++) {
    const next = new Uint8Array(data.length);
    for (let y = 0; y < height; y++) for (let x = 0; x < width; x++) next[x * height + (height - 1 - y)] = data[y * width + x];
    [width, height, data] = [height, width, next];
  }
  return { width, height, data };
}

/** How wide and tall what is inside the corners is, in the photo's own pixels. @param {Grey} grey @param {Corners} corners */
function sizeOf({ width, height }, corners) {
  const [a, b, c, d] = corners.map(([x, y]) => [x * width, y * height]);
  const long = (/** @type {number[]} */ from, /** @type {number[]} */ to) => Math.hypot(to[0] - from[0], to[1] - from[1]);
  return { wide: Math.max(long(a, b), long(d, c)), tall: Math.max(long(a, d), long(b, c)) };
}

/**
 * What is inside four corners, laid flat and `wide` pixels across.
 * @param {Grey} grey @param {Corners} corners @param {number} wide @param {Bend} [bend] @returns {Grey}
 */
export function flattened(grey, corners, wide, [head, foot] = [0, 0]) {
  const size = sizeOf(grey, corners);
  const width = Math.max(1, Math.round(wide));
  const height = Math.max(1, Math.min(Math.round((size.tall * width) / Math.max(1, size.wide)), Math.floor(MOST_PIXELS / width)));
  const [[x0, y0], [x1, y1], [x2, y2], [x3, y3]] = corners.map(([x, y]) => [x * grey.width, y * grey.height]);
  // The plane that takes the unit square to the four corners.
  const [ax, bx, cx, ay, by, cy] = [x1 - x2, x3 - x2, x0 - x1 + x2 - x3, y1 - y2, y3 - y2, y0 - y1 + y2 - y3];
  const area = ax * by - bx * ay || 1e-9;
  const [g, h] = [(cx * by - bx * cy) / area, (ax * cy - cx * ay) / area];
  const [a, b, d, e] = [x1 - x0 + g * x1, x3 - x0 + h * x3, y1 - y0 + g * y1, y3 - y0 + h * y3];
  const data = new Uint8Array(width * height);
  const [right, bottom] = [grey.width - 1.001, grey.height - 1.001];
  // Taking one pixel of every several loses strokes: the mean of a few of them is taken instead.
  const step = Math.max(1, Math.min(3, Math.round(size.wide / width)));
  for (let row = 0; row < height; row++) {
    for (let column = 0; column < width; column++) {
      let shade = 0;
      for (let j = 0; j < step; j++) {
        for (let i = 0; i < step; i++) {
          const [u, down] = [(column + (i + 0.5) / step) / width, (row + (j + 0.5) / step) / height];
          const v = down + (head * (1 - down) + foot * down) * 4 * u * (1 - u);
          const z = g * u + h * v + 1;
          const x = Math.max(0, Math.min(right, (a * u + b * v + x0) / z - 0.5));
          const y = Math.max(0, Math.min(bottom, (d * u + e * v + y0) / z - 0.5));
          const [left, above] = [x | 0, y | 0];
          const [s, t, at] = [x - left, y - above, above * grey.width + left];
          shade += (grey.data[at] * (1 - s) + grey.data[at + 1] * s) * (1 - t) + (grey.data[at + grey.width] * (1 - s) + grey.data[at + grey.width + 1] * s) * t;
        }
      }
      data[row * width + column] = shade / (step * step);
    }
  }
  return { width, height, data };
}

/** Evens out shadows: each point against the paper round it. @param {Grey} grey @returns {Grey} */
export function lit({ width, height, data }) {
  const reach = Math.max(12, Math.round(width / 28));
  const line = width + 1;
  const sums = new Float64Array(line * (height + 1));
  for (let y = 0; y < height; y++) {
    let row = 0;
    for (let x = 0; x < width; x++) {
      row += data[y * width + x];
      sums[(y + 1) * line + x + 1] = sums[y * line + x + 1] + row;
    }
  }
  const even = new Uint8Array(data.length);
  for (let y = 0; y < height; y++) {
    const [top, bottom] = [Math.max(0, y - reach) * line, Math.min(height, y + reach + 1) * line];
    for (let x = 0; x < width; x++) {
      const [left, right] = [Math.max(0, x - reach), Math.min(width, x + reach + 1)];
      const paper = (sums[bottom + right] - sums[top + right] - sums[bottom + left] + sums[top + left]) / (((bottom - top) / line) * (right - left));
      even[y * width + x] = Math.max(0, Math.min(255, (data[y * width + x] / Math.max(paper, 1) - 0.5) * 567));
    }
  }
  return { width, height, data: even };
}

/** The corners of the paper in a photo, or null. @param {Grey} grey @returns {Corners | null} */
export const paperIn = (grey) => findPaper(grey)?.corners ?? null;

/**
 * The paper in a photo: the largest bright patch, when it has the shape of a sheet and stands out
 * from what is round it. Null when nothing does. `sure`: its sides are straight and go two by two,
 * so nobody has to look at its corners; it may fill the photo and reach its edges.
 * @param {Grey} grey @returns {{ corners: Corners, bend: Bend, sure: boolean } | null}
 */
export function findPaper(grey) {
  const scale = Math.max(1, Math.max(grey.width, grey.height) / 240);
  const [width, height] = [Math.floor(grey.width / scale), Math.floor(grey.height / scale)];
  const [data, counts] = [new Uint8Array(width * height), new Array(256).fill(0)];
  // The brightest near each point: the letters are not holes in the paper.
  const step = Math.max(1, Math.floor(scale / 3));
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      let most = 0;
      for (let v = Math.floor(y * scale); v < (y + 1) * scale && v < grey.height; v += step) for (let u = Math.floor(x * scale); u < (x + 1) * scale && u < grey.width; u += step) most = Math.max(most, grey.data[v * grey.width + u]);
      data[y * width + x] = most;
      counts[most]++;
    }
  }
  // The level that best parts the photo in two, bright and dark.
  const all = data.length;
  const sum = counts.reduce((total, count, shade) => total + count * shade, 0);
  let [level, best, under, dark] = [0, 0, 0, 0];
  for (let shade = 0; shade < 255; shade++) {
    under += counts[shade];
    dark += counts[shade] * shade;
    if (!under || under === all) continue;
    const apart = under * (all - under) * (dark / under - (sum - dark) / (all - under)) ** 2;
    if (apart > best) [best, level] = [apart, shade];
  }
  const seen = new Uint8Array(all);
  /** @type {number[]} */
  let patch = [];
  for (let start = 0; start < all; start++) {
    if (seen[start] || data[start] <= level) continue;
    const found = [start];
    seen[start] = 1;
    for (let i = 0; i < found.length; i++) {
      const [at, x] = [found[i], found[i] % width];
      for (const next of [x > 0 ? at - 1 : -1, x < width - 1 ? at + 1 : -1, at - width, at + width]) {
        if (next < 0 || next >= all || seen[next] || data[next] <= level) continue;
        seen[next] = 1;
        found.push(next);
      }
    }
    if (found.length > patch.length) patch = found;
  }
  if (patch.length < all * 0.08 || patch.length > all * 0.92) return null;
  const furthest = (/** @type {(x: number, y: number) => number} */ far) => {
    let [most, point] = [-Infinity, [0, 0]];
    for (const at of patch) {
      const [x, y] = [at % width, Math.floor(at / width)];
      if (far(x, y) > most) [most, point] = [far(x, y), [x, y]];
    }
    return point;
  };
  const corners = [furthest((x, y) => -x - y), furthest((x, y) => x - y), furthest((x, y) => x + y), furthest((x, y) => y - x)];
  const inside = Math.abs(corners.reduce((total, [x, y], i) => total + x * corners[(i + 1) % 4][1] - corners[(i + 1) % 4][0] * y, 0)) / 2;
  // A sheet fills its four corners; a stain, a hand or a lit table does not.
  if (!inside || patch.length / inside < 0.85 || patch.length / inside > 1.2) return null;
  const [a, b, c, d] = corners;
  const alike = (/** @type {number[][]} */ [p, q], /** @type {number[][]} */ [r, s]) => {
    const [one, other] = [Math.hypot(p[0] - q[0], p[1] - q[1]), Math.hypot(r[0] - s[0], r[1] - s[1])];
    return Math.min(one, other) / Math.max(one, other) > 0.7;
  };
  const sure = patch.length > all * 0.12 && Math.abs(patch.length / inside - 1) < 0.1 && alike([a, b], [d, c]) && alike([a, d], [b, c]);
  const inPatch = new Uint8Array(all);
  for (const at of patch) inPatch[at] = 1;
  const isPaper = (/** @type {number} */ x, /** @type {number} */ y) => x >= 0 && y >= 0 && x < width && y < height && inPatch[Math.round(y) * width + Math.round(x)] === 1;
  /** How far an edge is from the straight line between its corners, `from` and `to`, looking `away` along the sides. */
  const bow = (/** @type {number[]} */ from, /** @type {number[]} */ to, /** @type {number[]} */ away) => {
    const tall = Math.hypot(away[0], away[1]);
    const found = [0.2, 0.35, 0.5, 0.65, 0.8].map((u) => {
      const [x, y] = [from[0] + (to[0] - from[0]) * u, from[1] + (to[1] - from[1]) * u];
      for (let far = Math.round(tall * 0.2); far > -tall * 0.2; far--) {
        const [dx, dy] = [(away[0] / tall) * far, (away[1] / tall) * far];
        if (isPaper(x + dx, y + dy) && isPaper(x + dx - (away[0] / tall) * 2, y + dy - (away[1] / tall) * 2)) return { u: 4 * u * (1 - u), far: far + 0.5 };
      }
      return { u: 0, far: NaN };
    });
    const high = found.reduce((total, one) => total + one.u * one.far, 0) / found.reduce((total, one) => total + one.u ** 2, 0);
    // An arch, and not a torn edge nor one a hand is on.
    return Math.abs(high) > 2 && found.every((one) => Math.abs(one.far - one.u * high) < Math.max(1.6, Math.abs(high) * 0.3)) ? high / tall : 0;
  };
  const up = [(a[0] + b[0] - c[0] - d[0]) / 2, (a[1] + b[1] - c[1] - d[1]) / 2];
  const [above, below] = [-bow(a, b, up), bow(d, c, [-up[0], -up[1]])];
  // Paper curls all of it alike: one edge alone is something else.
  const bend = /** @type {Bend} */ (above * below > 0 ? [above, below] : [0, 0]);
  return { sure, bend, corners: corners.map(([x, y], i) => [(x + (i === 1 || i === 2 ? 1 : 0)) / width, (y + (i > 1 ? 1 : 0)) / height]) };
}

/** The width and height a JPEG or a PNG says it has in its first bytes; null when it does not. @param {Uint8Array} bytes @returns {[number, number] | null} */
export function imageSize(bytes) {
  const two = (/** @type {number} */ at) => bytes[at] * 256 + bytes[at + 1];
  if (bytes.length > 23 && two(0) === 0x8950) return [two(16) * 65536 + two(18), two(20) * 65536 + two(22)];
  if (two(0) !== 0xffd8) return null;
  for (let at = 2; at + 8 < bytes.length && bytes[at] === 0xff; at += 2 + two(at + 2)) {
    const kind = bytes[at + 1];
    // The start of the picture itself; three of these marks are tables and not that.
    if (kind >= 0xc0 && kind <= 0xcf && ![0xc4, 0xc8, 0xcc].includes(kind)) return [two(at + 7), two(at + 5)];
  }
  return null;
}

/** The photo of a file, upright as its camera says and no bigger than needed. @param {Blob} file */
export async function openPhoto(file) {
  const start = await file.slice(0, 1_000_000).arrayBuffer().catch(() => {
    throw new Unread("photo");
  });
  const size = imageSize(new Uint8Array(start));
  if (size ? size[0] * size[1] > MOST_DECODED : file.size > MOST_BYTES) throw new Unread("huge");
  /** @type {ImageBitmap} */
  let bitmap;
  try {
    bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
  } catch {
    try {
      // The whole of a very large one may not fit in the phone's memory.
      bitmap = await createImageBitmap(file, { imageOrientation: "from-image", resizeWidth: 1600, resizeQuality: "high" });
    } catch {
      throw new Unread("photo");
    }
  }
  const scale = Math.min(1, Math.sqrt(MOST_PIXELS / (bitmap.width * bitmap.height)));
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(bitmap.width * scale));
  canvas.height = Math.max(1, Math.round(bitmap.height * scale));
  const context = canvas.getContext("2d", { willReadFrequently: true });
  if (!context) throw new Unread("photo");
  context.imageSmoothingQuality = "high";
  context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  bitmap.close();
  return canvas;
}

/* ---- The reader ---- */

/**
 * Starts the reader, which downloads itself the first time. It lives until `stop`. `tell` hears how
 * it goes, from 0 to 1, of `loading` and of `reading`.
 * @param {(what: "loading" | "reading", part: number) => void} tell
 */
export function startReader(tell) {
  const worker = new Worker("/reader.js");
  /** @type {{ resolve: (value: any) => void, reject: (error: Unread) => void } | null} */
  let asked = null;
  /** @type {Unread | null} */
  let broken = null;
  /** @type {ReturnType<typeof setTimeout> | undefined} */
  let quiet;
  const fail = (/** @type {string} */ reason) => {
    if (broken) return;
    broken = new Unread(reason);
    clearTimeout(quiet);
    document.removeEventListener("visibilitychange", look);
    worker.terminate();
    asked?.reject(broken);
    asked = null;
  };
  const wait = () => {
    clearTimeout(quiet);
    if (!document.hidden) quiet = setTimeout(() => fail("slow"), QUIET);
  };
  /** A phone looking at something else stops the reader too: that time does not count. */
  const look = () => (document.hidden ? clearTimeout(quiet) : asked && wait());
  document.addEventListener("visibilitychange", look);
  const ask = (/** @type {object} */ message, /** @type {Transferable[]} */ move = []) =>
    new Promise((resolve, reject) => {
      if (broken) return reject(broken);
      asked = { resolve, reject };
      wait();
      worker.postMessage(message, move);
    });
  worker.addEventListener("error", (event) => (event.preventDefault(), fail("reader")));
  worker.addEventListener("message", ({ data }) => {
    if (data.failed) return fail(data.failed);
    if (data.part !== undefined) {
      wait();
      return tell(data.what, data.part);
    }
    clearTimeout(quiet);
    asked?.resolve(data.done);
    asked = null;
  });
  const ready = ask({ load: READER, parts: PARTS });
  // Whoever is still looking at the corners hears of a failure when the reading is asked for.
  ready.catch(() => {});
  return {
    /** The lines of text of a picture. `columns`: taken as a table with one font size per line or not. */
    read: async (/** @type {Grey} */ { width, height, data }, /** @type {"6" | "4"} */ layout) => {
      await ready;
      const copy = new Uint8Array(data);
      return /** @type {string[]} */ (await ask({ width, height, grey: copy, layout }, [copy.buffer]));
    },
    ready,
    stop: () => fail("cancelled"),
  };
}

/** Counts milliseconds, without those the phone spends looking at something else. */
function stopwatch() {
  const page = typeof document === "undefined" ? null : document;
  let [before, from] = [0, Date.now()];
  let still = page?.hidden ?? false;
  const spent = () => before + (still ? 0 : Date.now() - from);
  const look = () => {
    [before, from] = [spent(), Date.now()];
    still = page?.hidden ?? false;
  };
  page?.addEventListener("visibilitychange", look);
  return { spent, stop: () => page?.removeEventListener("visibilitychange", look) };
}

/** The ways a photo is tried, until one of them adds up. The turns are only for one that says nothing. */
/** @type {{ wide: number, layout: "6" | "4", turn: number }[]} */
const TRIES = [
  { wide: 1100, layout: "6", turn: 0 },
  { wide: 1600, layout: "4", turn: 0 },
  { wide: 1300, layout: "6", turn: 0 },
  { wide: 1100, layout: "6", turn: 2 },
  { wide: 1100, layout: "6", turn: 1 },
  { wide: 1100, layout: "6", turn: 3 },
];

/** The size at which the counts that nothing proves are read again: a "1" taken for a "4" when large is often a "1" here. */
const CHECK = 800;

/**
 * Reads what is inside the corners in several ways and keeps the one whose sums are right or, with
 * none, the one with fewest doubts. Null when no way gives a ticket.
 * @template {{ items: { doubt: unknown, cents: number | null, n?: number, unit?: number | null }[], off: number | null, tax: boolean, other?: number | null }} T
 * @param {{ read: (grey: Grey, layout: "6" | "4") => Promise<string[]> }} reader
 * @param {Grey} grey
 * @param {Corners} corners
 * @param {(lines: string[]) => T | null} understand
 * @param {(part: number) => void} [tell]
 * @param {Bend} [bend]
 * @returns {Promise<T | null>}
 */
export async function readPhoto(reader, grey, corners, understand, tell = () => {}, bend) {
  const watch = stopwatch();
  try {
    const { wide } = sizeOf(grey, corners);
    /** @type {T | null} */
    let best = null;
    const good = (/** @type {T | null} */ ticket) => ticket !== null && (ticket.off === 0 || ticket.tax) && !ticket.other && ticket.items.every(({ doubt }) => !doubt);
    const worth = (/** @type {T | null} */ ticket) => (ticket ? ticket.items.filter(({ cents, doubt }) => cents !== null && !doubt).length * 2 + ticket.items.length / 100 + (ticket.off === 0 ? 1000 : ticket.off === null ? 0 : 2) : -1);
    for (const [i, attempt] of TRIES.entries()) {
      // A slow phone is not kept trying: whoever took the photo can turn it or take another.
      if (i && (attempt.turn ? best || watch.spent() > PATIENCE : watch.spent() > PATIENCE * 1.5)) break;
      // A small photo gains nothing past twice its size.
      const flat = lit(flattened(grey, corners, Math.min(attempt.wide, wide * 2), bend));
      const ticket = understand(await reader.read(turned(flat, attempt.turn), attempt.layout));
      if (worth(ticket) > worth(best)) best = ticket;
      tell((i + 1) / 3);
      if (good(best)) break;
    }
    // Its sums are right, and they do not tell how many: another way of reading it has to agree.
    if (!best || !good(best) || !hasLooseCounts(best) || watch.spent() > PATIENCE) return best;
    tell(2 / 3);
    /** @type {ReturnType<typeof setTimeout> | undefined} */
    let timer;
    try {
      const late = new Promise((_, reject) => (timer = setTimeout(() => reject(new Unread("slow")), CHECKING)));
      const lines = await Promise.race([reader.read(lit(flattened(grey, corners, Math.min(CHECK, wide * 2), bend)), "6"), late]);
      return agreed(best, understand(lines));
    } catch {
      // What was read well already is worth more than checking it.
      return best;
    } finally {
      clearTimeout(timer);
    }
  } finally {
    watch.stop();
  }
}
