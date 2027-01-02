// What a water's label says, from the pieces of text read on it.

/** @typedef {{ text: string, corners: number[][] }} Piece corners: top left, top right, bottom right, bottom left */

const NAMES = {
  residuo: "tds", residue: "tds", bicarbonato: "bicarbonates", bicarbonatos: "bicarbonates", cloruro: "chlorides", cloruros: "chlorides",
  sulfato: "sulfates", sulfatos: "sulfates", calcio: "calcium", magnesio: "magnesium", sodio: "sodium", potasio: "potassium",
  fluor: "fluoride", fluoruro: "fluoride", fluoruros: "fluoride", silice: "silica", nitrato: "nitrates", nitratos: "nitrates",
};
const SYMBOLS = [
  ["bicarbonates", /^(h?c[o0][s3z]h?|hc[o0]|hc[o0]3)$/], ["sulfates", /^([s5$][o0]4?)$/], ["chlorides", /^c[l1i]$/], ["calcium", /^ca$/], ["magnesium", /^m[gq]$/],
  ["sodium", /^na$/], ["potassium", /^k$/], ["fluoride", /^f$/], ["silica", /^[s5][i1l][o0]2?$/], ["nitrates", /^n[o0]3$/], ["ph", /^ph$/],
];

/** How many letters have to change for one word to be the other. */
function apart(a, b) {
  let row = Array.from({ length: b.length + 1 }, (_, i) => i);
  for (let i = 1; i <= a.length; i++) {
    const next = [i];
    for (let j = 1; j <= b.length; j++) next[j] = Math.min(row[j] + 1, next[j - 1] + 1, row[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
    row = next;
  }
  return row[b.length];
}

const plain = (text) => text.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

/** The mineral a word names, a letter or two wrong at most. */
function mineralOf(word) {
  if (NAMES[word]) return NAMES[word];
  if (word.startsWith("residuos")) return word === "residuos" ? null : "tds";
  if (word.length < 5) return null;
  let [best, least] = [null, Infinity];
  for (const name in NAMES) {
    const far = apart(word, name);
    if (far < least) [best, least] = [NAMES[name], far];
  }
  return least <= (word.length >= 8 ? 2 : 1) ? best : null;
}

/** Whether a piece of text belongs to a table of minerals. */
export const isAboutMinerals = ({ text }) =>
  (plain(text).match(/[a-z]{5,}/g) ?? []).some(mineralOf) || /mg\s?\/\s?[l1i]|hc[o0]|\((na|ca|mg|k)\)/i.test(text);

/** Pieces of text in lines. Text round a bottle tilts one way at its left and the other at its right. */
export function linesOf(pieces) {
  const all = pieces.map(({ text, corners: [a, b, c, d] }) => {
    const [left, right] = [[(a[0] + d[0]) / 2, (a[1] + d[1]) / 2], [(b[0] + c[0]) / 2, (b[1] + c[1]) / 2]];
    const wide = Math.hypot(right[0] - left[0], right[1] - left[1]);
    return { text, left, right, wide, tall: (Math.hypot(d[0] - a[0], d[1] - a[1]) + Math.hypot(c[0] - b[0], c[1] - b[1])) / 2, tilt: (right[1] - left[1]) / (right[0] - left[0] || 1) };
  });
  const long = all.filter((one) => one.wide > one.tall * 3 && Math.abs(one.tilt) < 0.5);
  const weight = long.reduce((sum, one) => sum + one.wide, 0) || 1;
  const centre = (one) => (one.left[0] + one.right[0]) / 2;
  const middle = long.reduce((sum, one) => sum + one.wide * centre(one), 0) / weight;
  const mean = long.reduce((sum, one) => sum + one.wide * one.tilt, 0) / weight;
  const span = Math.max(1, ...all.map((one) => one.right[0])) - Math.min(...all.map((one) => one.left[0]), 0);
  let [rise, spread] = [0, weight * (span * 0.15) ** 2];
  for (const one of long) {
    rise += one.wide * (centre(one) - middle) * (one.tilt - mean);
    spread += one.wide * (centre(one) - middle) ** 2;
  }
  const tiltAt = (x) => mean + (rise / spread) * (x - middle);
  const pairs = [];
  for (const from of all) {
    for (const to of all) {
      const gap = to.left[0] - from.right[0];
      if (from === to || gap < -from.tall * 0.6 || Math.min(from.tall, to.tall) * 2.2 < Math.max(from.tall, to.tall)) continue;
      const off = Math.abs(from.right[1] + gap * tiltAt((from.right[0] + to.left[0]) / 2) - to.left[1]);
      if (off < Math.min(from.tall, to.tall) * 0.6) pairs.push({ from, to, cost: gap * 0.3 + off * 8 });
    }
  }
  const [next, taken] = [new Map(), new Set()];
  for (const { from, to } of pairs.sort((a, b) => a.cost - b.cost)) {
    if (next.has(from) || taken.has(to)) continue;
    next.set(from, to);
    taken.add(to);
  }
  return all
    .filter((one) => !taken.has(one))
    .sort((a, b) => a.left[1] - b.left[1])
    .map((one) => {
      const line = [];
      for (let piece = one; piece; piece = next.get(piece)) line.push(piece.text);
      return line.join("  ");
    });
}

/** Without the temperature the dry residue was weighed at. */
const withoutHeat = (text) =>
  text
    .replace(/(s[eo]{1,2}[co]+[a-z/ ]*?)\s*[([]?\s*a?\s*1\d\d\s*[-ºo°?'r. ]{0,3}\s*c?\b[.)\]:]*(?=\D*\d)/g, "$1 ")
    .replace(/[([]?\s*\b1[8b][0o]\s*[ºo°?'.-]{0,2}\s*c\b[)\]]?/g, " ");

/** Minerals and their amounts in lines of text: `{ sodium: { value: 6.2, exact: true } }`. `exact`: with its decimals. */
export function mineralsIn(lines) {
  let given = plain(lines.join("\n"));
  // "189,7 (HCO3), 57,9 (Na)": a label that says the amount first is turned round.
  const first = /(\d+(?:\s?[.,]\s?\d+)?)\s*[([]\s*([a-z][^()[\]]{0,40}?)\s*(?:[)\]]+|(?=[,;]|\s\d))/g;
  const named = [...given.matchAll(first)].filter(([, , name]) => (name.match(/[a-z$][a-z0-9$]*/g) ?? []).some((word) => SYMBOLS.some(([, shape]) => shape.test(word)) || mineralOf(word)));
  const after = [...given.matchAll(/(?:[a-z]{4,}|[)\]])\s*[:.]*\s*[<\d]/g)].length;
  // Type where an "a" looks like an "o": "Co 43,6-Mg 10,4-No 12,8".
  given = given.replace(/^.*\b(?:mg|hco3?)\b.*$/gm, (line) => line.replace(/\b([cn])o(?=\s?\d+\s?[.,]\s?\d)/g, "$1a"));
  const turnedRound = named.length >= 3 && named.length > after;
  if (turnedRound) given = given.replace(/\(?mg\s?\/\s?[l1i]\)?\s*:?/g, " ").replace(first, "\n\n$2 $1 \n\n");
    const bare = given
    .replace(/[''`´‘’"“”*]/g, " ")
    // The unit, which looks like magnesium.
    .replace(/\(?\s*\b[mn][gq]\s*[/|]\s*[l1i|]?\s*[).:]*/g, " | ");
  const text = (turnedRound ? bare : withoutHeat(bare))
    // The symbol after its name: "Sulfatos (SO4) 8".
    .replace(/([a-z]{4,})\s*[([]{1,2}[^)\]\n]{0,7}[)\]]{1,2}/g, "$1 ")
    .replace(/([a-z]{5,})\s*\((?:[a-z$][a-z0-9$]{0,4})\s/g, "$1 ")
    // The charge of an ion: "Ca+2: 135", "SO4-2", "Mg²+".
    .replace(/\b(hco3?|so4|cl|ct|ca|mg|na|f|k)\s*[-+*.=²]{1,2}[123l]?[+*-]?(?=\s*[:/)]?\s*[<\d])/g, "$1 ")
    .replace(/\b(hco3?|so4?|cl|ca|mg|na|f|k)\s+[123]\s*(?=[:)]\s*[<\d])/g, "$1 ")
    .replace(/\b(hco|so)([34s])(?=\s?\d)/g, (_, ion, n) => `${ion}${n === "s" ? 3 : n} `)
    .replace(/(\d)\s?[.,]\s?(?=\d)/g, "$1,")
    .replace(/(\d)\s*[·•-]\s*(?=\S)/g, "$1 | ");
  const found = {};
  let [mineral, breaks] = [null, 0];
  for (const [token] of text.matchAll(/[a-z$][a-z0-9$]*|\d+(?:,\d+)?|\n|\|/g)) {
    if (token === "|") continue;
    if (token === "\n") {
      if (++breaks > 1) mineral = null;
    } else if (/^\d/.test(token)) {
      if (mineral && !(mineral in found)) {
        const value = Number(token.replace(",", "."));
        if (mineral === "ph" ? value >= 4 && value <= 10 : value < 10000) found[mineral] = { value, exact: token.includes(",") };
      }
      mineral = null;
    } else {
      // "na13" and "ca25" are read together when the type is tight.
      const tight = /^(hco3|so4|cl|ca|mg|na)(\d+)$/.exec(token);
      const [word, amount] = tight ? [tight[1], Number(tight[2])] : [token, null];
      const name = SYMBOLS.find(([, shape]) => shape.test(word))?.[0] ?? mineralOf(word.replace(/[^a-z]/g, ""));
      if (name) {
        [mineral, breaks] = [name, 0];
        if (amount !== null && !(name in found)) [found[name], mineral] = [{ value: amount, exact: false }, null];
      } else if (word.length > 4) mineral = null;
    }
  }
  return found;
}

/** What each ion weighs for its charge. */
const CHARGES = { calcium: 20.04, magnesium: 12.15, sodium: 22.99, potassium: 39.1, bicarbonates: -61.02, chlorides: -35.45, sulfates: -48.03, nitrates: -62 };

/**
 * How far a composition is from being a water, from 0 to 1: dissolved salts have as much positive
 * charge as negative. Null when an ion that always weighs is missing.
 */
export function imbalance(values) {
  if (!["calcium", "magnesium", "sodium", "bicarbonates", "chlorides", "sulfates"].every((name) => values[name] !== undefined)) return null;
  let [plus, minus] = [0, 0];
  for (const [name, weight] of Object.entries(CHARGES)) {
    if (weight > 0) plus += (values[name] ?? 0) / weight;
    else minus -= (values[name] ?? 0) / weight;
  }
  return Math.abs(plus - minus) / Math.max(plus + minus, 0.01);
}

/** The part of a picture where its table of minerals is, with room for figures apart from their names. */
export function tableIn(pieces, picture) {
  const found = pieces.filter(isAboutMinerals);
  const used = found.length ? found : pieces;
  if (!used.length) return null;
  const sorted = (/** @type {number[]} */ list) => list.sort((a, b) => a - b);
  const [xs, ys] = [0, 1].map((n) => sorted(used.flatMap(({ corners }) => corners.map((corner) => corner[n]))));
  const tall = sorted(used.map(({ corners: [a, , , d] }) => Math.hypot(d[0] - a[0], d[1] - a[1])))[used.length >> 1];
  const wide = xs.at(-1) - xs[0];
  let [left, right] = [Math.max(0, xs[0] - wide * 0.25 - tall * 2), Math.min(picture.width, xs.at(-1) + wide * 0.5 + tall * 3)];
  // The lines around it say how far the text goes: half a table may not have been read yet.
  for (const { corners } of pieces) {
    const [from, to] = [Math.min(...corners.map(([x]) => x)), Math.max(...corners.map(([x]) => x))];
    const middle = corners.reduce((sum, [, y]) => sum + y / 4, 0);
    if (to - from < tall * 8 || middle < ys[0] - tall * 6 || middle > ys.at(-1) + tall * 6 || from > right || to < left) continue;
    [left, right] = [Math.max(0, Math.min(left, from - tall * 2)), Math.min(picture.width, Math.max(right, to + tall * 2))];
  }
  const [top, bottom] = [Math.max(0, ys[0] - tall * 2.5), Math.min(picture.height, ys.at(-1) + tall * 3)];
  return { x: left, y: top, width: right - left, height: bottom - top };
}

/** Several readings of one label in one, with what has to be looked at marked as `doubt`. */
export function agreed(readings) {
  const out = {};
  for (const name of new Set(readings.flatMap((one) => Object.keys(one)))) {
    const votes = new Map();
    for (const one of readings) if (one[name]) votes.set(one[name].value, (votes.get(one[name].value) ?? 0) + 1);
    const order = [...votes].sort((a, b) => b[1] - a[1]);
    let [value, count] = order[0];
    // The same figures with a comma and without it: the comma was seen, and nobody makes one up.
    const figures = (number) => String(number).replace(".", "");
    const exact = order.find(([other]) => other < value && figures(other) === figures(value));
    if (exact) [value, count] = exact;
    out[name] = { value, doubt: count < Math.max(2, Math.ceil(readings.length * 0.6)) };
  }
  // On a label with decimals, a figure without them may have lost its comma.
  const all = Object.entries(out);
  const whole = ([, { value }]) => Number.isInteger(value);
  if (all.filter((one) => !whole(one)).length >= 2) for (const one of all) if (whole(one) && one[1].value >= 20 && one[0] !== "tds") one[1].doubt = true;
  for (const one of all) if (one[1].value === 0) one[1].doubt = true;
  const off = imbalance(Object.fromEntries(all.map(([name, { value }]) => [name, value])));
  return { minerals: out, balanced: off === null ? null : off < 0.12 };
}
