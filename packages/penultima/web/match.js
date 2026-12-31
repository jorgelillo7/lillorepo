// Which line of the ticket is which order of the table. Only what is certain is taken as such: the
// rest is suggested when nothing else fits, or left for somebody to say.

import { DRINK, OTHER } from "./drinks.js";
import { split } from "./money.js";

/**
 * @typedef {import("./ticket.js").Item} Item
 * A line of the prices as the page has it while it is typed. `group` is the pair it came from, for
 * it to be taken apart; `ask`: nobody has said yet who had it; `absent`: ordered, and not on the
 * ticket; `inside` is the bucket it was in; `asked` how many had been ordered, if they are others;
 * `ordered` what the table calls it, when the line has the ticket's name; `ticket`: it is only there.
 * @typedef {import("./money.js").Line & { group?: number, how?: "sure" | "guess" | "hand", from?: string, doubt?: Item["doubt"],
 *   ask?: boolean, absent?: boolean, inside?: string, asked?: number, ordered?: string, ticket?: boolean, before?: boolean }} Drafted
 * An order as `linesOf` gives it: `of` tells it from the others.
 * @typedef {{ name: string, n: number, of?: string }} Ordered
 * Lines of the ticket that are the same orders, by their places in each list. `guess`: somebody has
 * to agree. `bucket`: one price for what several drank.
 * @typedef {{ items: number[], orders: number[], how: "sure" | "guess", bucket: boolean }} Pair
 */

const BEERS = ["cana", "doble", "tercio"];
/** What a word on a ticket says it is. The first list names the drink, the second only its kind. */
/** @type {[string[], string][]} */
const NAMES = [
  [["cana"], "cana canita corto zurito penalti"],
  [["doble"], "doble jarra copa500 pinta"],
  [["tercio"], "tercio botellin quinto botella33 mediana"],
  [["vermu"], "vermu vermut vermouth martini yzaguirre"],
  [["vino"], "vino copavino tinto blanco rosado"],
  [["refresco"], "refresco"],
  [["mosto"], "mosto"],
  [["cubata"], "cubata combinado cubalibre copazo gintonic"],
  [["agua"], "agua"],
  [["cafe"], "cafe cortado descafeinado carajillo capuchino americano"],
];
/** @type {[string[], string][]} */
const KINDS = [
  [BEERS, "cerveza cerv birra beer heineken mahou estrella galicia damm cruzcampo ambar alhambra moritz amstel corona budweiser paulaner guinness voll 1906 turia victoria"],
  [["vino"], "rioja ribera verdejo albarino rueda crianza cava godello mencia jumilla"],
  [["refresco"], "coca cola cocacola zero pepsi fanta kas nestea aquarius tonica schweppes sprite seven bitter naranjada limonada trina"],
  [["cubata"], "ron ginebra gin whisky whiskey vodka barcelo brugal havana bacardi beefeater seagram tanqueray bombay larios nordes puerto ballantine jb jack daniels cutty absolut smirnoff cacique"],
  [["agua"], "mineral bezoya lanjaron solan vichy"],
  [["cafe"], "espresso expreso"],
];
const FOOD =
  "montadito bocadillo bocata sandwich pan tostada brava patata croqueta tortilla racion media tapa pincho pintxo plato menu queso jamon lomo chorizo ensalada ensaladilla calamar gamba pulpo boqueron sepia mejillon huevo hamburguesa burger pizza nacho aceituna oliva alita pollo ternera carne pescado postre tarta helado flan servicio cubierto terraza suplemento hielo bolsa salsa alioli empanadilla empanada oreja torrezno callo pimiento almendra fruto";
/** What is said in several ways, by one of them. */
/** @type {Record<string, string>} */
const SAME = { ginebra: "gin", whiskey: "whisky", wiski: "whisky", guisqui: "whisky", cocacola: "coca", cola: "coca", coke: "coca", vermut: "vermu", vermouth: "vermu", gintonic: "gin tonica", tonic: "tonica", cubalibre: "ron coca", limon: "lemon", light: "zero" };
/** What tells two of a kind apart, by the words that say it: a gin is not a rum, nor a verdejo a red. */
const SORTS = [
  "ron barcelo brugal havana bacardi cacique",
  "gin beefeater seagram tanqueray bombay larios nordes",
  "whisky ballantine jb jack daniel cutty",
  "vodka absolut smirnoff",
  "tinto rioja ribera crianza mencia jumilla",
  "blanco verdejo albarino rueda godello",
  "rosado",
  "coca zero pepsi",
  "fanta kas naranjada limonada",
  "tonica schweppes",
  "nestea",
  "aquarius",
  "sprite seven",
];
/** The mixer is not what tells a drink with a spirit in it. */
const SPIRITS = 4;
const EMPTY = new Set("de del con y la el los las al a en un una cl ml copa vaso botella ud uds sin gas casero casera casa".split(" "));

/** The words that count, without accents, plurals or figures. */
export function wordsOf(/** @type {string} */ name) {
  const words = name
    .normalize("NFD")
    .replace(/\p{Mn}/gu, "")
    .toLowerCase()
    .replace(/coca[\s-]*cola/g, "cocacola")
    .replace(/gin[\s-]*tonic\w*/g, "gintonic")
    .replace(/tinto\s+(?:de\s+)?[vb]erano/g, "tintoverano")
    .split(/[^a-z0-9]+/)
    .filter((word) => word.length > 1 && !EMPTY.has(word) && !/^\d+(?:cl|ml|l)?$/.test(word))
    .map((word) => (word.length > 4 ? word.replace(/([lnrdt])es$|s$/, "$1") : word));
  return [...new Set(words.flatMap((word) => (SAME[word] ?? word).split(" ")))];
}

/** Whether two words are the same but for a slip: one letter in short ones, two in long ones. */
export function alike(/** @type {string} */ a, /** @type {string} */ b) {
  if (a === b) return true;
  const most = Math.min(a.length, b.length) >= 8 ? 2 : Math.min(a.length, b.length) >= 5 ? 1 : 0;
  // A brand is often heard before it is read: "eneken", "jeineken".
  const bare = (/** @type {string} */ word) => word.replace(/^j|h/g, "").replace(/ei|ey/g, "e").replace(/[ck]+|qu/g, "k").replace(/v/g, "b").replace(/(.)\1/g, "$1");
  if (a.length > 3 && b.length > 3 && bare(a) === bare(b)) return true;
  if (!most || Math.abs(a.length - b.length) > most) return false;
  let row = Array.from({ length: b.length + 1 }, (_, i) => i);
  for (let i = 1; i <= a.length; i++) {
    const next = [i];
    for (let j = 1; j <= b.length; j++) next[j] = Math.min(row[j] + 1, next[j - 1] + 1, row[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
    row = next;
  }
  return row[b.length] <= most;
}

/** A short word has to be the very one: "fanta" is a slip away from many others. */
const isIn = (/** @type {string} */ list, /** @type {string} */ word) => list.split(" ").some((known) => word === (SAME[known] ?? known) || (word.length > 5 && known.length > 5 && alike(word, known)));
const said = (/** @type {[string[], string][]} */ lists, /** @type {string[]} */ words) => lists.filter(([, list]) => words.some((word) => isIn(list, word))).flatMap(([ids]) => ids);

function sortsOf(/** @type {string[]} */ words) {
  const found = SORTS.flatMap((list, i) => (words.some((word) => isIn(list, word)) ? [i] : []));
  return found.some((i) => i < SPIRITS) ? found.filter((i) => i < SPIRITS) : found;
}
/** Whether each says what it is and they are not the same. */
const clash = (/** @type {string[]} */ a, /** @type {string[]} */ b) => {
  const [one, other] = [sortsOf(a), sortsOf(b)];
  return one.length > 0 && other.length > 0 && !one.some((sort) => other.includes(sort));
};

const isBucket = (/** @type {string} */ name) => /\b(?:cubos?|cubetas?|pack|torre|barril|\d+ ?(?:botellin|tercio|quinto)\w*)\b/i.test(name.normalize("NFD").replace(/\p{Mn}/gu, ""));

/** What a line of the ticket is: `named` with its own name of the menu, or only of a `kind`. */
function whatIs(/** @type {string} */ name) {
  const words = wordsOf(name);
  // Two words that are both of a mix are a mix: "ron cola" is not a soft drink.
  const kinds = said(KINDS, words);
  const mix = kinds.includes("cubata");
  return {
    words,
    bucket: isBucket(name),
    food: words.some((word) => isIn(FOOD, word)),
    named: mix ? ["cubata"] : said(NAMES, words),
    kinds: mix ? ["cubata"] : kinds,
  };
}

/** What an order is. What somebody typed counts as a drink only for its price: its own words say what it is. */
function whatWas(/** @type {Ordered} */ { name, of = "" }) {
  const drink = of.split(":")[0];
  const words = wordsOf(name);
  return { words, typed: of.includes(":"), drink, kinds: drink === OTHER ? [...said(NAMES, words), ...said(KINDS, words)] : [drink] };
}

/** Whether what the ticket says does not go against what was ordered. @param {ReturnType<typeof whatIs>} read @param {ReturnType<typeof whatWas>} asked */
function fits({ words, named, kinds }, asked) {
  const is = [...named, ...kinds];
  return !clash(words, asked.words) && (!is.length || !asked.kinds.length || asked.kinds.some((kind) => is.includes(kind)));
}

/** Whether a line of the ticket could be this order, for somebody to say. */
export const couldBe = (/** @type {string} */ name, /** @type {Ordered} */ order) => {
  const read = whatIs(name);
  return !read.food && fits(read, whatWas(order));
};

/** Whether the ticket's words are those of what somebody asked for by name. */
function sameName(/** @type {string[]} */ ticket, /** @type {string[]} */ asked) {
  if (!ticket.length || !asked.length) return false;
  if (alike(ticket.join(""), asked.join(""))) return true;
  const has = (/** @type {string[]} */ all, /** @type {string} */ word) => all.some((one) => alike(one, word));
  // "Heineken" is the "Heineken botellín" of the ticket; "Coca-Cola" is not its "Coca-Cola Zero".
  const extra = ticket.filter((word) => !has(asked, word));
  return asked.every((word) => has(ticket, word)) && !extra.includes("zero");
}

/** How a name is remembered, whatever its accents, order or figures. */
export const nameKey = (/** @type {string} */ name) => wordsOf(name).sort().join(" ");

/**
 * Matches the lines of a ticket with the orders it covers. `known` are the names somebody at the
 * table already said were an order.
 * @param {{ name: string, n: number }[]} items
 * @param {Ordered[]} orders
 * @param {Map<string, string>} [known]
 * @returns {Pair[]}
 */
export function matchTicket(items, orders, known = new Map()) {
  const read = items.map(({ name }) => whatIs(name));
  const asked = orders.map(whatWas);
  /** @type {Pair[]} */
  const pairs = [];
  const freeItems = new Set(items.keys());
  const freeOrders = new Set(orders.keys());
  const units = (/** @type {{ n: number }[]} */ list, /** @type {number[]} */ at) => at.reduce((all, i) => all + list[i].n, 0);
  const pair = (/** @type {number[]} */ its, /** @type {number[]} */ theirs, /** @type {"sure" | "guess"} */ how, bucket = false) => {
    pairs.push({ items: its, orders: theirs, how, bucket });
    for (const i of its) freeItems.delete(i);
    for (const o of theirs) freeOrders.delete(o);
  };
  /** Pairs what fits only each other. */
  const onlyFit = (/** @type {(i: number, o: number) => boolean} */ fit, /** @type {(i: number, o: number) => "sure" | "guess"} */ how) => {
    const [its, theirs] = [[...freeItems], [...freeOrders]];
    const found = its.flatMap((i) => {
      const to = theirs.filter((o) => fit(i, o));
      return to.length === 1 && its.filter((one) => fit(one, to[0])).length === 1 ? [[i, to[0]]] : [];
    });
    for (const [i, o] of found) pair([i], [o], how(i, o));
  };

  // By its name: one the table has said before, the one somebody typed, or the drink's own.
  onlyFit((i, o) => !read[i].bucket && known.get(nameKey(items[i].name)) === orders[o].of, () => "sure");
  const mayBe = (/** @type {number} */ i, /** @type {number} */ o) => fits(read[i], asked[o]);
  onlyFit((i, o) => asked[o].typed && mayBe(i, o) && alike(read[i].words.join(""), asked[o].words.join("")), () => "sure");
  onlyFit(
    (i, o) => !read[i].bucket && mayBe(i, o) && (asked[o].typed ? sameName(read[i].words, asked[o].words) : !read[i].food && read[i].named.includes(asked[o].drink)),
    (i, o) => (items[i].n === orders[o].n || asked[o].typed || read[i].named.length === 1 ? "sure" : "guess"),
  );

  // By its kind: all the lines of a kind against all its orders.
  for (const [kind] of KINDS) {
    const ofKind = (/** @type {string[]} */ ids) => ids.some((id) => kind.includes(id));
    const theirs = [...freeOrders].filter((o) => ofKind(asked[o].kinds));
    const its = [...freeItems].filter((i) => !read[i].food && (ofKind(read[i].kinds) || ofKind(read[i].named)));
    if (!theirs.length || !its.length) continue;
    const buckets = its.filter((i) => read[i].bucket);
    if (buckets.length) {
      if (buckets.length === its.length) pair(its, theirs, "guess", true);
      continue;
    }
    const agree = its.every((i) => theirs.every((o) => mayBe(i, o)));
    if (agree && (its.length === 1 || theirs.length === 1) && (units(items, its) === units(orders, theirs) || its.length === theirs.length)) pair(its, theirs, "guess");
    else onlyFit((i, o) => its.includes(i) && theirs.includes(o) && mayBe(i, o) && items[i].n === orders[o].n, () => "guess");
  }

  // By elimination: one line that could be a drink, one order, and as many of each.
  const drinks = [...freeItems].filter((i) => !read[i].food && !read[i].bucket);
  const [i, o] = [drinks[0], [...freeOrders][0]];
  if (drinks.length === 1 && freeOrders.size === 1 && items[i].n === orders[o].n) {
    if (mayBe(i, o)) pair([i], [o], "guess");
  }
  return pairs;
}

/** The names of a ticket the table has taken as an order, from the lines it has noted. */
export function namesKnown(/** @type {{ name: string, of?: string }[]} */ lines) {
  /** @type {Map<string, string>} */
  const known = new Map();
  for (const { name, of } of lines) {
    const own = DRINK.get(of ?? "");
    if (!of || name === own?.one || name === own?.many) continue;
    const key = nameKey(name);
    if (key) known.set(key, of);
  }
  return known;
}

const total = (/** @type {number[]} */ numbers) => numbers.reduce((a, b) => a + b, 0);
const textOf = (/** @type {{ n: number, name: string }} */ { n, name }) => `${n} ${name}`;

/** The most characters the table keeps of a line's name. */
const LONGEST = 40;
const cut = (/** @type {string} */ name) => (name.length > LONGEST ? `${name.slice(0, LONGEST - 1).trim()}…` : name);

/** One line of the ticket nobody has a place for: shared by all until somebody says who had it. */
export const alone = (/** @type {Item} */ item, /** @type {number[]} */ everybody) =>
  /** @type {Drafted} */ ({ name: cut(item.name), n: item.n, cents: item.cents, who: Object.fromEntries(everybody.map((id) => [id, 1])), doubt: item.doubt, ask: true, ticket: true });

/**
 * The lines of these orders with what the ticket says of them. One price for several orders is
 * shared by how many of each there were; a bucket stays whole, for whoever drank from it by how
 * many they had, and its other orders cost nothing more.
 * @param {Item[]} items
 * @param {Drafted[]} orders
 * @param {{ group: number, how: "sure" | "guess" | "hand", bucket?: boolean }} pair
 * @returns {Drafted[]}
 */
export function joined(items, orders, { group, how, bucket = false }) {
  const cents = items.some((item) => item.cents === null) ? null : total(items.map((item) => item.cents ?? 0));
  const n = total(items.map((item) => item.n));
  const asked = total(orders.map((order) => order.n));
  const same = { group, how, from: items.map(textOf).join(", "), doubt: items.find(({ doubt }) => doubt)?.doubt ?? null, absent: false, before: false };
  // Somebody has agreed, or will, that this is what the ticket calls it: the table remembers it so.
  const name = how !== "sure" && items.length === 1 ? cut(items[0].name) : null;
  const ordered = orders.map(textOf).join(", ");
  if (bucket) {
    const [first, ...rest] = [...orders].sort((a, b) => b.n - a.n);
    /** @type {Record<string, number>} */
    const who = {};
    for (const order of orders) for (const [id, units] of Object.entries(order.who)) who[id] = (who[id] ?? 0) + units;
    return [{ ...first, ...same, name: cut(items[0].name), ordered, n, cents, who }, ...rest.map((order) => ({ ...order, ...same, cents: cents === null ? null : 0, inside: items[0].name }))];
  }
  if (orders.length === 1) return [{ ...orders[0], ...same, name: name ?? orders[0].name, ...(name ? { ordered } : {}), n, cents, ...(n === asked ? {} : { asked }) }];
  const parts = cents === null ? null : split(cents, orders.map((order) => order.n));
  return orders.map((order, i) => ({ ...order, ...same, cents: parts && parts[i] }));
}

/**
 * The lines of the prices once a ticket is read: each order with its price, the ones the ticket
 * does not have marked, and every other line of the ticket after them. Nothing is left out.
 * What was added by hand stays, with the ticket's price if it is there, and so do the prices of
 * `lines` for what the ticket does not have.
 * @param {Item[]} items
 * @param {Drafted[]} lines the ones there were
 * @param {number[]} everybody
 * @param {Map<string, string>} [known]
 * @returns {{ lines: Drafted[], groups: Map<number, { items: Item[], of: string[] }> }}
 */
export function linesFrom(items, lines, everybody, known) {
  const orders = lines.filter(({ of }) => of);
  const added = lines.filter(({ of }) => !of);
  /** @type {Map<number, { items: Item[], of: string[] }>} */
  const groups = new Map();
  const pairs = matchTicket(items, orders, known);
  /** @type {Drafted[]} */
  const placed = [];
  pairs.forEach((pair, group) => {
    const [its, theirs] = [pair.items.map((i) => items[i]), pair.orders.map((o) => orders[o])];
    groups.set(group, { items: its, of: theirs.map(({ of }) => /** @type {string} */ (of)) });
    placed.push(...joined(its, theirs, { ...pair, group }));
  });
  const kept = orders.map((order) => placed.find(({ of }) => of === order.of) ?? { ...order, absent: true });
  const loose = items.filter((_, i) => !pairs.some((pair) => pair.items.includes(i)));
  for (const line of added) {
    const at = loose.findIndex(({ name }) => alike(nameKey(name), nameKey(line.name)));
    if (at === -1) kept.push(line);
    else kept.push({ ...line, n: loose[at].n, cents: loose[at].cents, doubt: loose.splice(at, 1)[0].doubt });
  }
  return { lines: [...kept, ...loose.map((item) => alone(item, everybody))], groups };
}
