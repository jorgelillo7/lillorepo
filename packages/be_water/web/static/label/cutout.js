// Cuts the bottle out of a photo with a small model (U²-Net p) and stands it on white, in the browser itself.

import { scaled } from "./ocr.js";

/** @typedef {import("./ocr.js").Picture} Picture */

const SEEN = 320;
const MEAN = [0.485, 0.456, 0.406];
const SPREAD = [0.229, 0.224, 0.225];
/** The ficha's photo: a square this big, and how much of it the bottle may take. */
export const SIDE = 1080;
const FILL = 0.86;
/** A bottle held or standing leans less than this; past it the photo was taken on purpose that way. */
const LEAN = Math.PI / 6;

/** How much each point of a small square is bottle, from 0 to 1, with only its largest piece left. */
function largestOf(mask, side) {
  const piece = new Int32Array(side * side);
  let [best, most, count] = [0, 0, 0];
  for (let start = 0; start < mask.length; start++) {
    if (piece[start] || mask[start] < 0.5) continue;
    const stack = [start];
    piece[start] = ++count;
    let size = 0;
    while (stack.length) {
      const at = stack.pop();
      size++;
      const x = at % side;
      for (const next of [x > 0 ? at - 1 : -1, x < side - 1 ? at + 1 : -1, at - side, at + side]) {
        if (next < 0 || next >= mask.length || piece[next] || mask[next] < 0.5) continue;
        piece[next] = count;
        stack.push(next);
      }
    }
    if (size > most) [best, most] = [count, size];
  }
  if (!best) return 0;
  // The soft edge belongs to the piece it touches.
  const near = (at) => {
    const [x, y] = [at % side, Math.floor(at / side)];
    for (let j = Math.max(0, y - 3); j <= Math.min(side - 1, y + 3); j++) for (let i = Math.max(0, x - 3); i <= Math.min(side - 1, x + 3); i++) if (piece[j * side + i] === best) return true;
    return false;
  };
  for (let at = 0; at < mask.length; at++) if (mask[at] > 0 && piece[at] !== best && !near(at)) mask[at] = 0;
  return most / mask.length;
}

/** Each value as the mean of a square round it. */
function blurred(values, width, height, reach) {
  const sums = new Float64Array((width + 1) * (height + 1));
  for (let y = 0; y < height; y++) {
    let row = 0;
    for (let x = 0; x < width; x++) {
      row += values[y * width + x];
      sums[(y + 1) * (width + 1) + x + 1] = sums[y * (width + 1) + x + 1] + row;
    }
  }
  const out = new Float32Array(values.length);
  for (let y = 0; y < height; y++) for (let x = 0; x < width; x++) {
    const [l, r, t, b] = [Math.max(0, x - reach), Math.min(width, x + reach + 1), Math.max(0, y - reach), Math.min(height, y + reach + 1)];
    out[y * width + x] = (sums[b * (width + 1) + r] - sums[t * (width + 1) + r] - sums[b * (width + 1) + l] + sums[t * (width + 1) + l]) / ((r - l) * (b - t));
  }
  return out;
}

/** A coarse mask drawn to the edges of the picture under it (a guided filter on its light). */
function fitted(mask, light, width, height, reach, slack = 0.0004) {
  const product = (a, b) => a.map((value, i) => value * b[i]);
  const mean = (list) => blurred(list, width, height, reach);
  const [light1, mask1] = [mean(light), mean(mask)];
  const [both, square] = [mean(product(light, mask)), mean(product(light, light))];
  const slope = both.map((value, i) => (value - light1[i] * mask1[i]) / (square[i] - light1[i] ** 2 + slack));
  const rest = mask1.map((value, i) => value - slope[i] * light1[i]);
  const [slope1, rest1] = [mean(slope), mean(rest)];
  return light.map((value, i) => Math.max(0, Math.min(1, slope1[i] * value + rest1[i])));
}

/**
 * The bottle of a photo, upright on a white square; null when none stands out.
 * @param {any} ort onnxruntime-web
 * @param {any} model
 * @param {Picture} photo
 * @returns {Promise<Picture | null>}
 */
export async function bottleOnWhite(ort, model, photo) {
  const k = Math.min(1, 1400 / Math.max(photo.width, photo.height));
  const picture = scaled(photo, Math.round(photo.width * k), Math.round(photo.height * k));
  const { width, height, data } = picture;
  const small = scaled(picture, SEEN, SEEN);
  let top = 1;
  for (let i = 0; i < small.data.length; i++) if (i % 4 < 3 && small.data[i] > top) top = small.data[i];
  const input = new Float32Array(3 * SEEN * SEEN);
  for (let i = 0; i < SEEN * SEEN; i++) for (let c = 0; c < 3; c++) input[c * SEEN * SEEN + i] = (small.data[i * 4 + c] / top - MEAN[c]) / SPREAD[c];
  const answer = (await model.run({ [model.inputNames[0]]: new ort.Tensor("float32", input, [1, 3, SEEN, SEEN]) }))[model.outputNames[0]].data;
  const coarse = Float32Array.from(answer.subarray(0, SEEN * SEEN));
  const [low, high] = [coarse.reduce((a, b) => Math.min(a, b)), coarse.reduce((a, b) => Math.max(a, b))];
  for (let i = 0; i < coarse.length; i++) coarse[i] = (coarse[i] - low) / (high - low || 1);
  if (largestOf(coarse, SEEN) < 0.03) return null;

  const [light, rough] = [new Float32Array(width * height), new Float32Array(width * height)];
  for (let y = 0; y < height; y++) for (let x = 0; x < width; x++) {
    const at = y * width + x;
    light[at] = (data[at * 4] * 0.299 + data[at * 4 + 1] * 0.587 + data[at * 4 + 2] * 0.114) / 255;
    const u = Math.max(0, Math.min(SEEN - 1.001, ((x + 0.5) * SEEN) / width - 0.5));
    const v = Math.max(0, Math.min(SEEN - 1.001, ((y + 0.5) * SEEN) / height - 0.5));
    const [i, j] = [u | 0, v | 0];
    const [s, t, a] = [u - i, v - j, j * SEEN + i];
    rough[at] = (coarse[a] * (1 - s) + coarse[a + 1] * s) * (1 - t) + (coarse[a + SEEN] * (1 - s) + coarse[a + SEEN + 1] * s) * t;
  }
  const fine = fitted(rough, light, width, height, Math.max(2, Math.round(Math.max(width, height) / 200)));
  // The picture decides only where the edge is; well inside or outside, the model does.
  const mask = fine.map((value, i) => {
    const t = Math.max(0, Math.min(1, ((rough[i] > 0.95 ? 1 : rough[i] < 0.05 ? 0 : value) - 0.3) / 0.5));
    return t * t * (3 - 2 * t);
  });

  let [sum, mx, my] = [0, 0, 0];
  for (let i = 0; i < mask.length; i++) [sum, mx, my] = [sum + mask[i], mx + mask[i] * (i % width), my + mask[i] * Math.floor(i / width)];
  [mx, my] = [mx / sum, my / sum];
  let [xx, yy, xy] = [0, 0, 0];
  for (let i = 0; i < mask.length; i++) {
    if (!mask[i]) continue;
    const [dx, dy] = [(i % width) - mx, Math.floor(i / width) - my];
    [xx, yy, xy] = [xx + mask[i] * dx * dx, yy + mask[i] * dy * dy, xy + mask[i] * dx * dy];
  }
  const lean = 0.5 * Math.atan2(2 * xy, yy - xx);
  // A short piece of bottle has no axis to trust.
  const turn = Math.abs(lean) < LEAN && yy > xx * 2.5 ? lean : 0;
  const [cos, sin] = [Math.cos(turn), Math.sin(turn)];
  let [left, right, up, down] = [Infinity, -Infinity, Infinity, -Infinity];
  for (let i = 0; i < mask.length; i++) {
    if (mask[i] < 0.5) continue;
    const [dx, dy] = [(i % width) - mx, Math.floor(i / width) - my];
    const [p, q] = [dx * cos - dy * sin, dx * sin + dy * cos];
    [left, right, up, down] = [Math.min(left, p), Math.max(right, p), Math.min(up, q), Math.max(down, q)];
  }
  const zoom = (SIDE * FILL) / Math.max(right - left, down - up);
  const out = new Uint8ClampedArray(SIDE * SIDE * 4).fill(255);
  const n = Math.max(1, Math.round(1 / zoom));
  for (let y = 0; y < SIDE; y++) for (let x = 0; x < SIDE; x++) {
    const total = [0, 0, 0];
    for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) {
      const p = (x + (i + 0.5) / n - SIDE / 2) / zoom + (left + right) / 2;
      const q = (y + (j + 0.5) / n - SIDE / 2) / zoom + (up + down) / 2;
      const [u, v] = [mx + p * cos + q * sin, my - p * sin + q * cos];
      if (u < 0 || v < 0 || u >= width - 1 || v >= height - 1) {
        for (let c = 0; c < 3; c++) total[c] += 255;
        continue;
      }
      const [x0, y0] = [u | 0, v | 0];
      const [s, t, at] = [u - x0, v - y0, y0 * width + x0];
      const mix = (/** @type {(i: number) => number} */ of) => (of(at) * (1 - s) + of(at + 1) * s) * (1 - t) + (of(at + width) * (1 - s) + of(at + width + 1) * s) * t;
      const solid = mix((i) => mask[i]);
      for (let c = 0; c < 3; c++) total[c] += 255 * (1 - solid) + (solid ? mix((i) => data[i * 4 + c]) * solid : 0);
    }
    for (let c = 0; c < 3; c++) out[(y * SIDE + x) * 4 + c] = total[c] / (n * n);
  }
  return { width: SIDE, height: SIDE, data: out };
}
