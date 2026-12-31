// What a bar's ticket says, from the lines of text read in its photo. Nothing is put right in
// silence: an amount is only repaired when the ticket's own arithmetic leaves one way to do it, and
// what stays in doubt says so.

/**
 * One line of the ticket. `cents` is null when its amount could not be read. `doubt`:
 * `price`, no amount was read; `amount`, it was read badly; `fixed`, it was put right from the
 * others; `sum`, units by price is not the amount; `count`, how many was put right from both, or
 * nothing on the line says it is right and something says it may not be.
 * @typedef {"price" | "amount" | "fixed" | "sum" | "count"} Doubt
 * @typedef {{ name: string, n: number, cents: number | null, unit: number | null, doubt: Doubt | null }} Item
 * `off` is what the total has over the lines, less the discounts; null with no total read. `tax`:
 * that difference is the VAT, charged apart: the quotas printed add up to it, and there is a
 * subtotal or it says so. `vat`: they add up to it and nothing says it goes apart. `notax`: the
 * ticket says it is not in the total. `advance`: what was paid before, on account; the total is
 * the whole bill, with it in. `other`: another total that two more figures of the ticket agree on.
 * @typedef {{ items: Item[], total: number | null, discount: number, off: number | null, tax: boolean, vat: boolean, notax: boolean, advance: number, other: number | null }} Ticket
 * How an amount could be read, the likeliest first; not `sure` when none of them is as printed.
 * @typedef {{ values: number[], sure: boolean }} Amount
 */

const plain = (/** @type {string} */ text) => text.normalize("NFD").replace(/\p{Mn}/gu, "").toUpperCase();
const sum = (/** @type {number[]} */ numbers) => numbers.reduce((a, b) => a + b, 0);

const TOTAL = /\b(?:T[O0]TA[L1I]|A PAGAR)\b/;
const NOT_THE_TOTAL = /SUB ?-?T[O0]TA[L1I]|\b(?:BASE|NETO|CUOTA|IVA|IGIC|UNIDADES|ARTICULOS|DTO|DESCUENTO|PUNTOS|AHORRO)\b/;
/** "Pizza base fina" is not a tax, nor a "Café desc." a discount: those words count where a line starts. */
const TAX = /\b[I1L]\.?V\.?A\b|\bIGIC\b|\bIMPONIBLE\b|^[^\p{L}]*(?:CUOTA|IMPUESTOS?|BASE|NETO)\b/u;
/** A rate before its tax looks like how many of something. */
const RATED = /^\W*\d{1,2}(?:[.,]\d{1,2})? ?(?:%|(?:DE )?(?:[I1L]\.?V\.?A|IGIC)\b)/;
const WITH_TAX = /\(? ?\b(?:CON )?(?:[I1L]\.?V\.?A\b\.?|IGIC|IMPUESTOS?)(?: ?\d{1,2} ?%)? ?(?:INCL\w*|INC\b)\.? ?\)?|\bCON [I1L]\.?V\.?A\b/;
/** The rates of the VAT and of the Canary Islands' own, in parts of a hundred. */
const RATES = [4, 5, 7, 10, 21];
/** The line of a VAT, however its letters were read: a few of them and a rate. */
const RATE_LINE = /^(.{0,9}?)(?<!\d)(\d{1,2})(?:[.,]\d{1,2})? ?%/;
const CHANGE = /\bCAMB[I1L]O\b|\bDEVOLUCION\b|^[^\p{L}]*(?:(?:SU|TOTAL|IMPORTE) )?(?:A )?(?:VUELTAS?|DEVOLVER|DEVUELTO)[^\p{L}]*(?:EUR(?:OS?)?\W*)?$/u;
const CASH = /\b(?:EFECTIVO|METALICO|CONTADO)\b/;
const PAID = /\b(?:EFECTIVO|METALICO|CONTADO|TARJETA|VISA|MASTERCARD|TEF|CAMB[I1L]O|ENTREGAD?[OA]?|DEVOLUCION|COBRADO|PAGADO|FORMA DE PAGO|BIZUM|CONTACTLESS|POR PERSONA|PROPINA)\b/;
const HEADING = /\b(?:FACTURA|TICKET|MESA|FECHA|HORA|CAMARER[OA]|ATENDIO|ATENDID[OA]|C\.?I\.?F|N\.?I\.?F|TEL|TLFN?O?|TELEFONO|PAX|COMENSALES|NOMBRE|CALLE|AVDA|PLAZA|GRACIAS|SERIE|PEDIDO)\b|\bC\//;
const COLUMNS = /\b(?:CANT|CANTIDAD|UDS?|UNID|DESCRIPCION|CONCEPTO|ARTICULO|PRODUCTO|PRECIO|IMPORTE)\b/;
const DISCOUNT = /^[^\p{L}]*(?:DTO|DESCUENTO|DESC)\b/u;
/** What was paid before the day; "ENTREGA" alone may also be the cash handed over. */
const ADVANCE = /^[^\p{L}]*(?:(?:(?:ENTREGAD?[OA]?|PAG[OA]D?[OA]?|DEJAD[OA]) )?A CUENTA|ANTICIPO|SENAL|ENTREGA)\b/u;
const WHEN = /\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\b\d{1,2}:\d{2}\b/;

/** The amounts a piece of text can stand for, or null when it is not one; "9,0027,00" is two. */
function amountsIn(/** @type {string} */ token) {
  let text = token.replace(/(?:€|EUR|E)+$/i, "").replace(/^[€'"“”‘’`]+|['"“”‘’`;:|]+$/g, "");
  // The beer without alcohol.
  if (/^[0O][.,][0O]$/i.test(text)) return null;
  const minus = /^-|-$/.test(text) ? -1 : 1;
  text = text.replace(/^-|-$/g, "");
  if (/^\d{1,3}\/\d{2}$/.test(text)) return [{ values: [minus * Number(text.replace("/", ""))], sure: false }];
  if (/^[\dOolISB]+[.,][\dOolISB]+$/.test(text) && /\d/.test(text)) text = text.replace(/[Oo]/g, "0").replace(/[lI]/g, "1").replace(/S/g, "5").replace(/B/g, "8");
  /** @type {(value: string) => number} */
  const cents = (value) => minus * Math.round(Number(value.replace(",", ".")) * 100);
  /** @type {(values: number[], sure: boolean) => Amount} */
  const as = (values, sure) => ({ values, sure });
  if (/^\d{1,4}[.,]\d{2}$/.test(text)) return [as([cents(text)], true)];
  if (/^\d{1,3}\.\d{3},\d{2}$/.test(text)) return [as([cents(text.replace(".", ""))], true)];
  const two = text.match(/^(\d{1,4}[.,]\d{2})(\d{1,4}[.,]\d{2})$/);
  if (two) return [as([cents(two[1])], true), as([cents(two[2])], true)];
  if (/^\d{1,4}[.,]\d$/.test(text)) return [as([cents(text)], false)];
  // A figure too many: any of the three may be the one that is not there.
  const three = text.match(/^(\d{1,3})[.,](\d)(\d)(\d)$/);
  if (three) return [as([...new Set([three[2] + three[3], three[3] + three[4], three[2] + three[4]].map((end) => cents(`${three[1]}.${end}`)))], false)];
  // The comma was lost, in one amount or in two together.
  const half = text.length / 2;
  if (/^\d{6}$|^\d{8}$/.test(text)) return [as([minus * Number(text.slice(0, half))], false), as([minus * Number(text.slice(half))], false)];
  if (/^\d{3,5}$/.test(text)) return [as([minus * Number(text)], false)];
  return null;
}
const hasPoint = (/** @type {string} */ token) => /\d[.,]\d|^\d{1,3}\/\d{2}(?:€|$)/.test(token);
/** A name has letters, or is only the "0,0" of the beer without alcohol. */
const isNamed = (/** @type {string} */ name) => letters(name) >= 2 || /^[0O][.,][0O]/i.test(name);
const letters = (/** @type {string} */ text) => (text.match(/\p{L}/gu) ?? []).length;

/**
 * A line in its parts: how many (null when it does not say), what, and its amounts from left to right.
 * `stuck`: a figure was stuck to the name, and may be one of its letters. `tail`: it ends in a number,
 * that is how many when the ticket has it there; `after`: it was, as the price of one proves.
 * @returns {{ n: number | null, name: string, amounts: Amount[], stuck?: boolean, tail?: { n: number, name: string }, after?: boolean }}
 */
function partsOf(/** @type {string} */ line) {
  const tokens = line
    .replace(/^(\W*\d{1,2})[-–—_=]{1,3}(?=\p{L}{2})/u, "$1 ")
    .replace(/(^|\s)(\d{1,2})[xX*](?=\d{1,3}[.,]\d{2})/g, "$1$2 x ")
    .replace(/(\p{L}{2})(?=\d{1,3}[.,]\d{2}(?:\s|€|$))/gu, "$1 ")
    .replace(/(\d) ?([.,]) (\d{2})(?!\d)/g, "$1$2$3")
    .replace(/(\d) ([.,]\d{2})(?!\d)/g, "$1$2")
    .replace(/-\s+(?=\d+[.,]\d{2})/g, "-")
    .replace(/(\d)\s+(?:€|EUR\b)/gi, "$1€")
    .trim()
    .split(/\s+/);
  let end = tokens.findLastIndex((token) => hasPoint(token) && amountsIn(token));
  // After the last amount there are only specks, or an amount that has lost its comma.
  if (end !== -1 && end < tokens.length - 1 && /^\d{3,5}€?$/.test(tokens[end + 1])) end++;
  if (end === -1) end = tokens.findLastIndex((token) => /^\d{6}$|^\d{8}$/.test(token));
  if (end !== -1 && letters(tokens.slice(end + 1).join("")) > 6) end = -1;
  /** @type {Amount[]} */
  const amounts = [];
  let start = end;
  for (; start >= 0 && amounts.length < 3; start--) {
    const found = amountsIn(tokens[start]);
    if (!found || (start === 0 && end !== 0 && !hasPoint(tokens[0]))) break;
    // A bare number is part of the name unless it makes sense of the amount beside it.
    if (start !== end && !hasPoint(tokens[start]) && !/^0+$/.test(tokens[start])) {
      const beside = amounts[0]?.values[0];
      if (!beside || !found.some(({ values }) => values.some((value) => value > 0 && beside % value === 0 && beside / value < 100))) break;
    }
    amounts.unshift(...found);
  }
  let text = (end === -1 ? tokens : tokens.slice(0, start + 1)).join(" ");
  /** @type {number | null} */
  let n = null;
  let after = false;
  const spaced =
    text.match(/^(?:[^\p{L}\d]+|[^\p{L}\d]*\p{L}{1,2}[^\p{L}\d]*\s+)?(\d{1,2})(?:[.,]0{2,3})?(?:\s*(?:x|X|uds?\.?|u\.)\s+|\s*[^\p{L}\d\s]*\s+)(?=.*\p{L}{2})/u);
  const leading =
    spaced ??
    // Glued to the name, with or without a speck taken for a letter; not "2x1" nor "7up".
    text.match(/^[^\p{L}\d]*(\d{1,2})[.,]?(?!\s*[xX]\s*\d|up\b)(?=\p{Lu}[\p{L}\d]{2})/iu);
  const times = text.match(/^(.*?)\s*\b(\d{1,2})\s*[xX*]$/) ?? text.match(/^(.*\p{L}.*?)\s+[xX*]\s?(\d{1,2})$/u);
  const paid = amounts.at(-1)?.values[0] ?? 0;
  let each = amounts.length > 1 ? amounts[0].values[0] : 0;
  const second = leading && text.slice(leading[0].length).match(/^(\d{1,2})\s+(?=.*\p{L}{2})/u);
  const trailing = text.match(/^(.*\p{L}.*?)\s+(\d{1,2})$/u);
  // The figures before a price are not of it when without them it makes the amount.
  const said = Number(leading?.[1] ?? times?.[2] ?? trailing?.[2] ?? 1);
  if (each > 999 && said * each !== paid) {
    const less = [1000, 10_000, 100_000].map((most) => each % most).find((cents) => cents > 99 && said * cents === paid);
    if (less) [each, amounts[0]] = [less, { values: [less], sure: true }];
  }
  // Two numbers before the name: the one that makes sense of the amounts is how many.
  if (leading && second && each && Number(leading[1]) * each !== paid && Number(second[1]) * each === paid) [n, text] = [Number(second[1]), text.slice(leading[0].length + second[0].length)];
  else if (leading) [n, text] = [Number(leading[1]), text.slice(leading[0].length)];
  else if (times) [n, text] = [Number(times[2]), times[1]];
  else if (trailing && each && Number(trailing[2]) * each === paid && Number(trailing[2]) > 1) [n, text, after] = [Number(trailing[2]), trailing[1], true];
  if (n === 0) n = null;
  const stuck = !spaced && (leading !== null || /^[^\p{L}\d]*\d{2,}\p{L}/u.test(text));
  const alone = text.match(/^\W*(?:(\d{1,2}) +)?([0O][.,][0O]%?)\W*$/i);
  if (alone) return { n: alone[1] ? Number(alone[1]) : null, name: alone[2], amounts };
  return { n, name: tidy(text, !leading), amounts, stuck, after, ...(n === null && trailing ? { tail: { n: Number(trailing[2]), name: tidy(trailing[1], true) } } : {}) };
}

/** A name without the specks round it. `first`: what comes before it may be a quantity read badly. */
function tidy(/** @type {string} */ text, first = false) {
  const name = text
    .replace(/[.·_\-–—=~*]{2,}|[|«»“”"[\]{}<>~^]/g, " ")
    .replace(first ? /^(?:\s*(?:[^\p{L}\d]+|\p{L})\s+)+/u : /^[^\p{L}\d]+/u, "")
    .replace(/^(?:\p{L}?[^\p{L}\d\s]+\s+)+/u, "")
    .replace(/[^\p{L}\d.)%]+$/u, "")
    .replace(/\s+/g, " ")
    .trim();
  return name;
}

/**
 * The ways of reading a line's units and amounts, the likeliest first. `firm` when units by price
 * is the amount; `verified` later, by the total.
 * @param {ReturnType<typeof partsOf>} parts
 * @returns {{ n: number, options: number[], unit: number | null, firm: boolean, doubt: Doubt | null }}
 */
function weigh({ n, amounts }) {
  if (!amounts.length) return { n: n ?? 1, options: [], unit: null, firm: false, doubt: "price" };
  const last = /** @type {Amount} */ (amounts.at(-1));
  const units = amounts.length > 1 ? amounts[0].values : [];
  // Free, at no price and for nothing.
  if (last.sure && last.values[0] === 0 && units[0] === 0) return { n: n ?? 1, options: [0], unit: 0, firm: true, doubt: null };
  for (const paid of last.values) {
    for (const unit of units) {
      if (unit > 0 && unit * (n ?? 1) === paid) return { n: n ?? 1, options: [paid], unit, firm: true, doubt: null };
    }
  }
  // How many was not read: price and amount say it.
  if (n === null && units[0] > 0 && last.sure && last.values[0] > 0 && last.values[0] % units[0] === 0 && last.values[0] / units[0] < 100) return { n: last.values[0] / units[0], options: [last.values[0]], unit: units[0], firm: true, doubt: null };
  // A speck beside the quantity was read as one more digit: "74" for 4.
  const times = units[0] > 0 && last.sure ? last.values[0] / units[0] : 0;
  if (n !== null && n > 9 && Number.isInteger(times) && times > 0 && String(n).includes(String(times))) return { n: times, options: [last.values[0]], unit: units[0], firm: true, doubt: null };
  const worked = amounts.length > 1 ? units.map((unit) => unit * (n ?? 1)) : [];
  return { n: n ?? 1, options: [...new Set([...last.values, ...worked])].filter((cents) => cents >= 0), unit: units[0] ?? null, firm: false, doubt: last.sure ? (units.length ? "sum" : null) : "amount" };
}

/** The one way of taking an option of each that adds up to `target`; null when there is none or several. */
function onlyWay(/** @type {number[][]} */ options, /** @type {number} */ target) {
  /** @type {number[][]} */
  let found = [];
  let tries = 0;
  /** @type {(at: number, left: number, taken: number[]) => void} */
  const walk = (at, left, taken) => {
    if (found.length > 1 || ++tries > 20_000) return;
    if (at === options.length) {
      if (left === 0) found.push(taken);
      return;
    }
    for (const cents of options[at]) if (cents <= left) walk(at + 1, left - cents, [...taken, cents]);
  };
  walk(0, target, []);
  return found.length === 1 && tries <= 20_000 ? found[0] : null;
}

/** The amounts of a line of taxes, wherever they are in it. */
const amountsOf = (/** @type {string} */ line) => line.split(/\s+/).flatMap((token) => (hasPoint(token) && !token.includes("%") ? (amountsIn(token) ?? []) : [])).map(({ values }) => values[0]);
const isQuota = (/** @type {number} */ quota, /** @type {number} */ base) => quota > 0 && RATES.some((rate) => Math.abs((base * rate) / 100 - quota) <= 1);

/**
 * What the VAT charged on top of the lines may be, for a total: one quota, or several each with its
 * own base. The rate, the base or a quota that is not of this total are nobody's difference.
 * @param {number[][]} taxes the amounts of each line of taxes
 * @param {number} total
 */
function quotasOf(taxes, total) {
  const alone = taxes.map((amounts) => amounts.at(-1) ?? 0).filter((quota) => isQuota(quota, total - quota));
  const rows = new Map(
    taxes.flatMap((amounts) => {
      const quota = amounts.at(-1) ?? 0;
      const base = amounts.slice(0, -1).findLast((cents) => isQuota(quota, cents));
      return base ? [[`${base} ${quota}`, [base, quota]]] : [];
    }),
  );
  const all = [...rows.values()];
  const quota = sum(all.map((row) => row[1]));
  return all.length > 1 && sum(all.map((row) => row[0])) + quota === total ? [...alone, quota] : alone;
}

/** What nobody charges for one of anything, in cents. */
const CHEAP = 50;
/**
 * The lines whose how many has nothing on them to prove it, as they have no price of one, and
 * something to doubt it: it was stuck to the name, or missing where all the others say it; the
 * amount does not part into so many, or each would come to nearly nothing or to a price unlike the
 * others of the bar, that end in 0 or 5.
 * @param {Item[]} items
 * @param {ReturnType<typeof partsOf>[]} parts what each was read from
 */
function countsInDoubt(items, parts) {
  const each = items.map(({ n, cents }) => (cents ?? 0) / n);
  const isRound = (/** @type {number} */ cents) => cents % 5 === 0;
  const stuck = parts.filter((part) => part.stuck).length === 1;
  return items.filter((item, i) => {
    if (item.unit !== null || !item.cents || item.doubt) return false;
    const [others, theirs] = [parts.filter((_, at) => at !== i), each.filter((_, at) => at !== i)];
    const lacks = parts[i].n === null && !/\d ?x ?\d/i.test(item.name) && others.every(({ n }) => n !== null) && others.some(({ n }) => n === 1);
    // The price of one is on at least half of them, and here it was lost with how many.
    const bare = parts[i].n === null && items.length > 2 && items.filter(({ unit }) => unit !== null).length * 2 >= items.length;
    return (stuck && parts[i].stuck) || lacks || bare || item.cents % item.n !== 0 || each[i] < CHEAP || (!isRound(each[i]) && theirs.length > 1 && theirs.every(isRound));
  });
}

/** Whether some line says how many and nothing proves it, for want of the price of one. @param {{ items: { n?: number, unit?: number | null }[] }} ticket */
export const hasLooseCounts = ({ items }) => items.some(({ n }) => (n ?? 1) > 1) && items.some(({ unit }) => unit === null);

/**
 * A ticket, with the counts that another reading of it does not agree on in doubt.
 * @template {{ items: { n?: number, unit?: number | null, cents: number | null, doubt: unknown }[] }} T
 * @param {T} ticket
 * @param {T | null} other
 * @returns {T}
 */
export function agreed(ticket, other) {
  if (!other || other.items.length !== ticket.items.length || other.items.some(({ cents }, i) => cents !== ticket.items[i].cents)) return ticket;
  return { ...ticket, items: ticket.items.map((item, i) => (item.unit === null && !item.doubt && item.n !== other.items[i].n ? { ...item, doubt: "count" } : item)) };
}

/**
 * Reads the lines of a ticket. Null when they are not one.
 * @param {string[]} lines
 * @returns {Ticket | null}
 */
export function readTicket(lines) {
  /** @type {{ parts: ReturnType<typeof partsOf>, name: string, line?: string }[]} */
  const read = [];
  /** @type {{ n: number | null, name: string } | null} */
  let waiting = null;
  /** @type {number | null} */
  let total = null;
  /** Whether the total was printed as amounts are, and whether some of it was paid in cash. */
  let [clear, cash] = [false, false];
  let subtotal = false;
  let discount = 0;
  let advance = 0;
  let notax = false;
  let included = false;
  /** An amount alone under the lines: the total, when nothing else says it is. @type {number | null} */
  let last = null;
  /** @type {number[][]} */
  const taxes = [];
  /** @type {number[]} */
  const paid = [];
  /** What was handed over in cash and what was given back. @type {number[]} */
  const [given, change] = [[], []];
  /** "ENTREGA" alone, which is said of both what was paid before and the cash. @type {number[]} */
  const handed = [];
  const counted = () => read.filter(({ parts }) => parts.n !== null).length * 2 >= read.length;
  /** A name with no amount: the start of the next line, the rest of the one before or something with no price. */
  const settle = () => {
    if (!waiting) return;
    if (waiting.n !== null) read.push({ parts: { n: waiting.n, name: waiting.name, amounts: [] }, name: waiting.name });
    else if (read.length) read[read.length - 1].name += ` ${waiting.name}`;
    waiting = null;
  };
  for (let i = 0; i < lines.length; i++) {
    const whole = plain(lines[i]);
    const text = whole.replace(WITH_TAX, "");
    if (/\bIVA\b.*\bNO\b.*\bINCL|\bSIN IVA\b|\bIVA APARTE\b/.test(whole)) notax = true;
    else if (WITH_TAX.test(whole)) included = true;
    if (TOTAL.test(text) && !NOT_THE_TOTAL.test(text) && !PAID.test(text) && !CHANGE.test(text)) {
      // Big letters often leave the amount on the line below. The word alone may be the head of a column.
      const own = partsOf(text).amounts.at(-1);
      const below = own ? undefined : partsOf(lines[i + 1] ?? "");
      const cents = own ?? (below && letters(below.name) < 2 ? below.amounts.at(-1) : undefined);
      if (!cents) continue;
      if (cents.values[0] >= (total ?? 0)) [total, clear] = [cents.values[0], cents.sure];
      continue;
    }
    const parts = partsOf(lines[i]);
    const amount = parts.amounts.at(-1)?.values[0];
    // Something with how many and an amount is something sold, whatever its words.
    const sold = parts.n !== null && amount !== undefined && amount > 0 && isNamed(parts.name) && !RATED.test(text);
    if (!sold && amount !== undefined && ADVANCE.test(text)) {
      settle();
      if (!/ENTREGA\W*$/.test(plain(parts.name)) || amount < 0) advance += Math.abs(amount);
      else if (lines.some((line) => CHANGE.test(plain(line)))) given.push(amount);
      else handed.push(amount);
      continue;
    }
    if (!sold && (TAX.test(whole) || (subtotal && RATED.test(text)))) {
      taxes.push(amountsOf(lines[i]));
      continue;
    }
    if (/SUB ?-?T[O0]TA[L1I]/.test(text)) {
      settle();
      subtotal = true;
      continue;
    }
    // What was handed over in cash also has the change in it.
    if (PAID.test(text) && !CASH.test(text) && !/ENTREG|CAMB[I1L]O|PROPINA|PERSONA/.test(text)) paid.push(...parts.amounts.flatMap(({ values }) => values));
    if (CASH.test(text) && parts.amounts.length) cash = true;
    if (amount !== undefined && !sold && CASH.test(text)) given.push(amount);
    if (amount !== undefined && !sold && CHANGE.test(text)) change.push(amount);
    if (total !== null || PAID.test(text) || WHEN.test(text) || (!sold && CHANGE.test(text))) continue;
    const cents = amount;
    if (cents !== undefined && (cents < 0 || (!sold && DISCOUNT.test(text)))) {
      settle();
      discount += Math.abs(cents);
      continue;
    }
    if (cents === undefined && COLUMNS.test(text)) continue;
    if (cents !== undefined && parts.n === null && /^\W*IMPORTE\W*$/.test(plain(parts.name))) {
      settle();
      last = cents;
      continue;
    }
    if (HEADING.test(text) && (parts.n === null || cents === undefined)) continue;
    const named = isNamed(parts.name);
    if (cents === undefined) {
      // Specks read as letters are short; what somebody can order is not.
      if (!/\p{L}{3}/u.test(parts.name) || (!read.length && parts.n === null && !/\d\s*[xX*]\s*\d/.test(lines[i + 1] ?? ""))) continue;
      settle();
      waiting = { n: parts.n, name: parts.name };
      continue;
    }
    if (waiting && (!named || (parts.n === null && (waiting.n !== null || (read.length > 0 && counted()))))) {
      const name = `${waiting.name} ${named ? parts.name : ""}`.trim();
      read.push({ parts: { ...parts, n: waiting.n ?? parts.n, name }, name });
      waiting = null;
      continue;
    }
    settle();
    last = null;
    if (named || cents > 0) read.push({ parts, name: named ? parts.name : "", line: lines[i] });
  }
  settle();
  total ??= last;
  // A VAT whose letters were spoiled looks like something sold: its rate gives it away.
  for (let i = read.length - 1; i > 0 && total !== null; i--) {
    const rated = read[i].line?.trim().match(RATE_LINE);
    const quota = read[i].parts.amounts.at(-1)?.values[0] ?? 0;
    const rate = rated && letters(rated[1]) < 5 && RATES.includes(Number(rated[2])) ? Number(rated[2]) : null;
    if (rate === null && (!subtotal || letters(read[i].line ?? "") > 4)) continue;
    const rest = sum(read.map(({ parts }, at) => (at === i ? 0 : (weigh(parts).options[0] ?? 0)))) - discount;
    const apart = total === rest + quota && (rate === null ? isQuota(quota, rest) : Math.abs((rest * rate) / 100 - quota) <= 1);
    if (!apart && !(rate !== null && total === rest && Math.abs((rest * rate) / (100 + rate) - quota) <= 1)) continue;
    read.splice(i, 1);
    taxes.push([quota]);
    subtotal ||= apart;
  }
  // How many goes after the name when it is there on some line that proves it, and on nearly all of them.
  const tails = read.filter(({ parts }) => parts.tail || parts.after);
  if (tails.length > 1 && tails.length >= read.length * 0.7 && tails.some(({ parts }) => parts.after)) {
    for (const one of tails) if (one.parts.tail?.n) [one.name, one.parts] = [one.name.replace(one.parts.name, one.parts.tail.name), { ...one.parts, ...one.parts.tail }];
  }
  const priced = read.filter(({ parts }) => parts.amounts.length);
  // With no total, a page of anything else may have a couple of numbers that look like prices.
  const solid = priced.filter(({ parts, name }) => name && weigh(parts).doubt === null);
  if (!priced.length || (total === null && solid.length < 2 && !solid.some(({ parts }) => weigh(parts).firm))) return null;
  // The bar's name, taken for something with no price, before the lines that already add up.
  const from = read.indexOf(priced[0]);
  if (from > 0 && total !== null && sum(priced.map(({ parts }) => weigh(parts).options[0] ?? 0)) - discount === total) read.splice(0, from);

  const weighed = read.map(({ parts }) => weigh(parts));
  // The total was not seen, or was read badly, and the one payment by card is what the lines add up to.
  const lined = sum(weighed.map(({ options }) => options[0] ?? 0)) - discount;
  if (lined > 0 && !clear && !cash && paid.length > 0 && paid.every((cents) => cents === lined)) total = lined;
  const bases = new Map(taxes.flatMap((amounts) => (amounts.length > 1 && isQuota(amounts[amounts.length - 1], amounts[amounts.length - 2]) ? [[amounts.join(" "), amounts[amounts.length - 2] + amounts[amounts.length - 1]]] : [])));
  const taxed = bases.size ? sum([...bases.values()]) : null;
  const fits = (/** @type {number} */ all) => lined === all || quotasOf(taxes, all).includes(all - lined);
  // As much as the whole bill is the cash, unless the total is what was left to pay after it.
  for (const cents of handed) if (total === null || cents < total || (!fits(total) && fits(total + cents))) advance += cents;
  // The total may be what was left to pay.
  if (total !== null && advance) {
    if (!fits(total) && fits(total + advance)) total += advance;
  }
  /** The total printed, when it was read badly: the lines add up to the VAT and its base. @type {number | null} */
  let misread = null;
  if (total !== null && lined > 0 && lined !== total && lined === taxed) [misread, total] = [total, lined];
  /** What the lines may have to add up to: with the VAT in it or, if it is charged apart, without. */
  const could = total === null || included ? [] : quotasOf(taxes, total);
  const quotas = subtotal || notax ? could : [];
  const targets = total === null ? [] : [total + discount, ...quotas.map((quota) => Number(total) + discount - quota)];
  const first = weighed.map(({ options }) => options[0] ?? 0);
  const complete = weighed.every(({ options }) => options.length);
  let cents = first;
  let right = complete && targets.includes(sum(first));
  if (!right && complete && total !== null) {
    // The column was the price of one, and there was no other.
    const each = weighed.map(({ n, unit, options }) => (unit === null ? options[0] * n : options[0]));
    const mended = targets.includes(sum(each)) ? each : onlyWay(weighed.map(({ options }) => options), total + discount);
    if (mended) [cents, right] = [mended, true];
  }
  const items = read.map(({ name }, i) => {
    const { n, unit, options, doubt } = weighed[i];
    const amount = options.length ? cents[i] : null;
    /** @type {Doubt | null} */
    const left = right ? (amount !== first[i] ? "fixed" : doubt === "sum" && !/\d ?x ?\d/i.test(name) ? "sum" : null) : doubt;
    // The amount is right and has the price of one so many times: what was read badly is how many.
    const unsaid = left === "sum" || (left === null && unit !== null && n * unit !== amount && !/\d ?x ?\d/i.test(name));
    const times = right && unsaid && unit && amount ? amount / unit : 0;
    if (Number.isInteger(times) && times > 0) return { name: name || "Sin nombre", n: times, cents: amount, unit, doubt: "count" };
    return { name: name || "Sin nombre", n, cents: amount, unit, doubt: unsaid ? "sum" : left };
  });
  for (const item of countsInDoubt(items, read.map(({ parts }) => parts))) item.doubt = "count";
  // One line without its amount is worth what the others leave, and is said to be worked out.
  const blank = items.filter((item) => item.cents === null);
  const known = sum(items.map((item) => item.cents ?? 0));
  if (blank.length === 1 && total !== null && total + discount > known && weighed.every(({ firm, options }) => firm || !options.length)) Object.assign(blank[0], { cents: total + discount - known, doubt: "fixed" });
  // The same thing asked for twice is one line with both.
  for (let i = items.length - 1; i > 0; i--) {
    const twin = items.findIndex((item) => item.name === items[i].name && item.unit === items[i].unit);
    if (twin === i || items[i].cents === null || items[twin].cents === null || items[i].doubt || items[twin].doubt) continue;
    const [{ n, cents }] = items.splice(i, 1);
    Object.assign(items[twin], { n: items[twin].n + n, cents: Number(items[twin].cents) + Number(cents) });
  }
  const added = sum(items.map((item) => item.cents ?? 0));
  const off = total === null ? null : total + discount - added;
  // What was paid by card, or in cash less the change, and the VAT with its base.
  const said = [cash ? null : paid.length === 1 ? paid[0] : null, given.length === 1 && change.length === 1 && !paid.length ? given[0] - change[0] : null, taxed].filter((cents) => cents !== null);
  const other = total !== null && said.length > 1 && said[0] !== total && said.every((cents) => cents === said[0]) ? said[0] : misread;
  return { items, total, discount, off, tax: off !== null && off > 0 && quotas.includes(off), vat: off !== null && off > 0 && !quotas.length && could.includes(off), notax, advance, other };
}
