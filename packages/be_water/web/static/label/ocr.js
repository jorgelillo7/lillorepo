// Finds and reads the text of a picture with two small models (PP-OCRv5), in the browser itself.

/** @typedef {{ width: number, height: number, data: Uint8ClampedArray | Uint8Array }} Picture RGBA, four bytes a pixel */
/** @typedef {{ text: string, sure: number, corners: number[][] }} Piece corners: top left, top right, bottom right, bottom left */

/** As the model was taught: these three go with blue, green and red, in that order. */
const MEAN = [0.485, 0.456, 0.406];
const SPREAD = [0.229, 0.224, 0.225];
const ROW = 48;
/** How much taller than the patch the model marks a line really is. */
const THICKER = 1.1;

/** A part of a picture at another size; each pixel is the mean of those it covers. */
export function scaled(picture, width, height, from = { x: 0, y: 0, width: picture.width, height: picture.height }) {
  const out = new Uint8ClampedArray(width * height * 4);
  const [kx, ky] = [from.width / width, from.height / height];
  const [nx, ny] = [Math.max(1, Math.round(kx)), Math.max(1, Math.round(ky))];
  const { data, width: W, height: H } = picture;
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      let [r, g, b] = [0, 0, 0];
      for (let j = 0; j < ny; j++) {
        const v = Math.max(0, Math.min(H - 1.001, from.y + (y + (j + 0.5) / ny) * ky - 0.5));
        for (let i = 0; i < nx; i++) {
          const u = Math.max(0, Math.min(W - 1.001, from.x + (x + (i + 0.5) / nx) * kx - 0.5));
          const [x0, y0] = [u | 0, v | 0];
          const [s, t, at] = [u - x0, v - y0, (y0 * W + x0) * 4];
          const [a, c, d, e] = [(1 - s) * (1 - t), s * (1 - t), (1 - s) * t, s * t];
          const below = at + W * 4;
          r += data[at] * a + data[at + 4] * c + data[below] * d + data[below + 4] * e;
          g += data[at + 1] * a + data[at + 5] * c + data[below + 1] * d + data[below + 5] * e;
          b += data[at + 2] * a + data[at + 6] * c + data[below + 2] * d + data[below + 6] * e;
        }
      }
      const [to, n] = [(y * width + x) * 4, nx * ny];
      out[to] = r / n;
      out[to + 1] = g / n;
      out[to + 2] = b / n;
      out[to + 3] = 255;
    }
  }
  return { width, height, data: out };
}

/** A quarter turn to the right, `times` over. */
export function turned(picture, times) {
  let { width, height, data } = picture;
  for (let n = 0; n < times % 4; n++) {
    const [from, next] = [new Uint32Array(data.buffer, data.byteOffset, width * height), new Uint32Array(width * height)];
    for (let y = 0; y < height; y++) for (let x = 0; x < width; x++) next[x * height + (height - 1 - y)] = from[y * width + x];
    [width, height, data] = [height, width, new Uint8ClampedArray(next.buffer)];
  }
  return { width, height, data };
}

/** The smallest rectangle, at any angle, round some points. */
function boxRound(points) {
  points.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  const half = (list) => {
    const hull = [];
    for (const p of list) {
      while (hull.length > 1 && (hull.at(-1)[0] - hull.at(-2)[0]) * (p[1] - hull.at(-2)[1]) - (hull.at(-1)[1] - hull.at(-2)[1]) * (p[0] - hull.at(-2)[0]) <= 0) hull.pop();
      hull.push(p);
    }
    return hull.slice(0, -1);
  };
  const hull = [...half(points), ...half(points.toReversed())];
  let best = null;
  for (let i = 0; i < hull.length; i++) {
    const [a, b] = [hull[i], hull[(i + 1) % hull.length]];
    const long = Math.hypot(b[0] - a[0], b[1] - a[1]);
    if (!long) continue;
    const [ux, uy] = [(b[0] - a[0]) / long, (b[1] - a[1]) / long];
    let [left, right, top, bottom] = [Infinity, -Infinity, Infinity, -Infinity];
    for (const [x, y] of hull) {
      const [p, q] = [x * ux + y * uy, y * ux - x * uy];
      [left, right, top, bottom] = [Math.min(left, p), Math.max(right, p), Math.min(top, q), Math.max(bottom, q)];
    }
    const area = (right - left) * (bottom - top);
    if (!best || area < best.area) best = { area, ux, uy, left, right, top, bottom };
  }
  return best;
}

/** The curve `q = a + b·p + c·p² + …` nearest to some weighted points, `p` from -1 to 1. */
function curveOf(points, terms) {
  const rows = Array.from({ length: terms }, () => new Float64Array(terms + 1));
  for (const [p, q, weight] of points) {
    for (let i = 0; i < terms; i++) {
      for (let j = 0; j < terms; j++) rows[i][j] += weight * p ** (i + j);
      rows[i][terms] += weight * q * p ** i;
    }
  }
  for (let i = 0; i < terms; i++) {
    const pivot = rows[i][i] || 1e-9;
    for (let j = i; j <= terms; j++) rows[i][j] /= pivot;
    for (let n = 0; n < terms; n++) if (n !== i) for (let j = terms, by = rows[n][i]; j >= i; j--) rows[n][j] -= by * rows[i][j];
  }
  return rows.map((row) => row[terms]);
}

/**
 * Where there is text: the middle of each line, from left to right, and how tall it is. A line round
 * a bottle is a curve, and a straight box over it would take in the lines above and below.
 * @returns {{ path: number[][], tall: number }[]}
 */
function findLines(map, width, height, { level = 0.3, least = 0.4, grow = 1.5 } = {}) {
  const seen = new Uint8Array(width * height);
  const lines = [];
  for (let start = 0; start < map.length; start++) {
    if (seen[start] || map[start] <= level) continue;
    const patch = [start];
    seen[start] = 1;
    let sum = 0;
    for (let i = 0; i < patch.length; i++) {
      const at = patch[i];
      sum += map[at];
      const x = at % width;
      for (let dy = -width; dy <= width; dy += width) for (let dx = -1; dx <= 1; dx++) {
        const next = at + dy + dx;
        if ((x === 0 && dx < 0) || (x === width - 1 && dx > 0) || next < 0 || next >= map.length || seen[next] || map[next] <= level) continue;
        seen[next] = 1;
        patch.push(next);
      }
    }
    if (patch.length < 12 || sum / patch.length < least) continue;
    const box = boxRound(patch.flatMap((at) => { const x = at % width, y = (at - x) / width; return [[x, y], [x + 1, y + 1], [x + 1, y], [x, y + 1]]; }));
    if (!box) continue;
    let { ux, uy, left, right, top, bottom } = box;
    // Along the text, and to the right.
    if (Math.abs(ux) < Math.abs(uy)) [ux, uy, left, right, top, bottom] = [-uy, ux, top, bottom, -right, -left];
    if (ux < 0) [ux, uy, left, right, top, bottom] = [-ux, -uy, -right, -left, -bottom, -top];
    const long = right - left;
    let [tall, curve] = [bottom - top, [(top + bottom) / 2]];
    if (long > tall * 2.5) {
      const columns = Array.from({ length: Math.ceil(long) }, () => [Infinity, -Infinity]);
      for (const at of patch) {
        const x = (at % width) + 0.5, y = Math.floor(at / width) + 0.5;
        const column = columns[Math.min(columns.length - 1, Math.max(0, Math.floor(x * ux + y * uy - left)))];
        const q = y * ux - x * uy;
        [column[0], column[1]] = [Math.min(column[0], q), Math.max(column[1], q)];
      }
      const used = columns.map(([from, to], i) => [((i + 0.5) / long) * 2 - 1, (from + to) / 2, to - from + 1]).filter(([, , thick]) => thick > 0);
      const thick = used.map((one) => one[2]).sort((a, b) => a - b);
      tall = Math.min(tall, thick[Math.floor(thick.length * 0.8)] * THICKER);
      curve = curveOf(used, long > tall * 20 ? 6 : long > tall * 10 ? 4 : 3);
    }
    const more = (long * tall * grow) / (2 * (long + tall));
    const path = [];
    const steps = Math.max(1, Math.ceil(long / tall));
    for (let i = 0; i <= steps; i++) {
      const p = left - more + ((long + more * 2) * i) / steps;
      // Past its ends a line goes on straight.
      const t = Math.max(-1, Math.min(1, ((p - left) / long) * 2 - 1));
      const over = ((p - left) / long) * 2 - 1 - t;
      const q = curve.reduce((total, by, n) => total + by * (t ** n + (n ? n * t ** (n - 1) * over : 0)), 0);
      path.push([p * ux - q * uy, p * uy + q * ux]);
    }
    lines.push({ path, tall: tall + more * 2 });
  }
  return lines;
}

/** A line of text laid flat in a row, as the reading model wants it. */
function rowOf(picture, { path, tall }, stretch) {
  const far = [0];
  for (let i = 1; i < path.length; i++) far.push(far[i - 1] + Math.hypot(path[i][0] - path[i - 1][0], path[i][1] - path[i - 1][1]));
  const wide = far.at(-1);
  const width = Math.max(16, Math.min(3200, Math.round((wide / tall) * ROW * stretch)));
  const n = Math.max(1, Math.min(4, Math.round(tall / ROW)));
  const { data, width: W, height: H } = picture;
  const out = new Float32Array(3 * ROW * width);
  // Across the line at each of its points.
  const across = path.map((_, i) => {
    const [a, b] = [path[Math.max(0, i - 1)], path[Math.min(path.length - 1, i + 1)]];
    const long = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1;
    return [-(b[1] - a[1]) / long, (b[0] - a[0]) / long];
  });
  let leg = 0;
  for (let x = 0; x < width; x++) for (let i = 0; i < n; i++) {
    const along = ((x + (i + 0.5) / n) / width) * wide;
    while (leg < path.length - 2 && far[leg + 1] < along) leg++;
    const s = (along - far[leg]) / (far[leg + 1] - far[leg] || 1);
    const mix = (list, k) => list[leg][k] * (1 - s) + list[leg + 1][k] * s;
    const [cx, cy, ax, ay] = [mix(path, 0), mix(path, 1), mix(across, 0), mix(across, 1)];
    for (let y = 0; y < ROW; y++) for (let j = 0; j < n; j++) {
      const t = ((y + (j + 0.5) / n) / ROW - 0.5) * tall;
      const u = Math.max(0, Math.min(W - 1.001, cx + ax * t - 0.5));
      const v = Math.max(0, Math.min(H - 1.001, cy + ay * t - 0.5));
      const [x0, y0] = [u | 0, v | 0];
      const [p, q, at] = [u - x0, v - y0, (y0 * W + x0) * 4];
      for (let k = 0; k < 3; k++) out[(2 - k) * ROW * width + y * width + x] += (data[at + k] * (1 - p) + data[at + 4 + k] * p) * (1 - q) + (data[at + W * 4 + k] * (1 - p) + data[at + W * 4 + 4 + k] * p) * q;
    }
  }
  for (let i = 0; i < out.length; i++) out[i] = out[i] / (n * n) / 127.5 - 1;
  const end = (i, side) => [path.at(i)[0] + (across.at(i)[0] * tall * side) / 2, path.at(i)[1] + (across.at(i)[1] * tall * side) / 2];
  return { data: out, width, tall, wide, corners: [end(0, -1), end(-1, -1), end(-1, 1), end(0, 1)] };
}

/**
 * @param {any} ort onnxruntime-web
 * @param {{ find: any, read: any, letters: string[] }} models
 */
export function textReader(ort, { find, read, letters }) {
  /**
   * Every piece of text of a picture, in the picture's own pixels. `side`: how long it is made to look
   * for it. `stretch`: how much each line is widened to read it, as labels use type too narrow for the model.
   */
  return async function piecesOf(picture, side, part = { x: 0, y: 0, width: picture.width, height: picture.height }, stretch = 1.4) {
    const k = side / Math.max(part.width, part.height);
    const [width, height] = [part.width, part.height].map((n) => Math.max(32, Math.round((n * k) / 32) * 32));
    const seen = scaled(picture, width, height, part);
    const input = new Float32Array(3 * width * height);
    for (let i = 0; i < width * height; i++) for (let c = 0; c < 3; c++) input[c * width * height + i] = (seen.data[i * 4 + 2 - c] / 255 - MEAN[c]) / SPREAD[c];
    const marked = await find.run({ [find.inputNames[0]]: new ort.Tensor("float32", input, [1, 3, height, width]) });
    const lines = findLines(marked[find.outputNames[0]].data, width, height);
    /** @type {Piece[]} */
    const pieces = [];
    const [kx, ky] = [part.width / width, part.height / height];
    for (const { path, tall } of lines) {
      if (tall < 5) continue;
      // Found on the small picture, read on the large one.
      const row = rowOf(picture, { path: path.map(([x, y]) => [part.x + x * kx, part.y + y * ky]), tall: (tall * (kx + ky)) / 2 }, stretch);
      if (row.tall < 5 || row.wide < row.tall * 0.25) continue;
      const answer = (await read.run({ [read.inputNames[0]]: new ort.Tensor("float32", row.data, [1, 3, ROW, row.width]) }))[read.outputNames[0]];
      const [, steps, kinds] = answer.dims;
      let [text, sure, count, before] = ["", 0, 0, 0];
      for (let s = 0; s < steps; s++) {
        let best = 0;
        for (let c = 1; c < kinds; c++) if (answer.data[s * kinds + c] > answer.data[s * kinds + best]) best = c;
        if (best && best !== before) {
          text += letters[best - 1] ?? " ";
          sure += answer.data[s * kinds + best];
          count++;
        }
        before = best;
      }
      if (text.trim()) pieces.push({ text, sure: sure / count, corners: row.corners });
    }
    return pieces;
  };
}
