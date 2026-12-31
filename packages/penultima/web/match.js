// Which line of the ticket is which order of the table. Only what is certain is taken as such: the
// rest is suggested when nothing else fits, or left for somebody to say.

import { OTHER, drinkOf } from "./drinks.js";
import { lineShares, split } from "./money.js";

/**
 * @typedef {import("./ticket.js").Item} Item
 * A line of the prices as the page has it while it is typed. `group` is the pair it came from, for
 * it to be taken apart; `ask`: nobody has said yet who had it; `absent`: ordered, and not on the
 * ticket, and `kept` when it has the price typed before; `inside` is the bucket it was in; `asked` how many had been ordered, if they are others;
 * `ordered` what the table calls it, when the line has the ticket's name; `ticket`: it is only there;
 * `bucket`: its price is of a whole bucket; `text` is the price as typed and `read` as the ticket gave it.
 * @typedef {import("./money.js").Line & { group?: number, how?: "sure" | "known" | "guess" | "hand", from?: string, doubt?: Item["doubt"],
 *   ask?: boolean, absent?: boolean, inside?: string, asked?: number, ordered?: string, kept?: boolean, ticket?: boolean, before?: boolean,
 *   bucket?: boolean, uid?: number, whole?: boolean, text?: string, read?: string }} Drafted
 * An order as `linesOf` gives it: `of` tells it from the others.
 * @typedef {{ name: string, n: number, of?: string }} Ordered
 * Lines of the ticket that are the same orders, by their places in each list. `known`: the table
 * has called it so before; `guess`: somebody has to agree. `bucket`: one price for what several drank.
 * @typedef {{ items: number[], orders: number[], how: "sure" | "known" | "guess", bucket: boolean }} Pair
 */

/** The beers with alcohol: the bar often charges one by the name of another. */
const PLAIN_BEERS = ["cana", "doble", "tercio"];
const BEERS = [...PLAIN_BEERS, "sin"];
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

const COLA = /\b(?:coca|cola|cocacola|pepsi|zero)\b/;
const TWO_ZEROS = /\b[0o] ?[.,] ?[0o]\b|\b00\b/;
/** "Sin" alone says without alcohol; not "sin gluten", "sin azúcar" nor "sin queso". */
const NO_ALCOHOL = /\bs\/ ?alc|\bsin\b(?= *(?:alc|tostada|tercio|botell|lata|cana|copa|jarra|$|[^a-z\s]))/;
const NO_CAFFEINE = /\bzero\W+zero\b|(?:\bsin |\bs\/ ?)caf|\bdescaf/;

/** Shorter ways of saying it, that only mean it after a beer. */
const AFTER_BEER = /\S\s+(?:0 ?['´`’-] ?0\b|0 0\b|s\/ ?a\b|s\.a\b)/;
/** What may be "zero zero" or only a slip. */
const PERHAPS = /\bz ?[/.-] ?z\b|\bzero\W+0\b/;

/** What a name says apart from its words: with alcohol or not, a cola with caffeine or not, with gas or not, a glass or the bottle. */
function marksOf(/** @type {string} */ name) {
  const text = name.normalize("NFD").replace(/\p{Mn}/gu, "").toLowerCase();
  const cola = () => (NO_CAFFEINE.test(text) || TWO_ZEROS.test(text) ? "zero-zero" : PERHAPS.test(text) ? "perhaps" : "");
  const without = () => NO_ALCOHOL.test(text) || TWO_ZEROS.test(text) || (AFTER_BEER.test(text) && said([...NAMES, ...KINDS], wordsOf(name)).some((id) => BEERS.includes(id)));
  return [COLA.test(text) ? cola() : without() ? "sin" : "", /\bsin gas\b/.test(text) ? "still" : /\bcon gas\b/.test(text) ? "gas" : "", /\bbotellas?\b/.test(text) ? "bottle" : ""].join(" ");
}
/** Said on a ticket of what goes without saying. */
const NEEDLESS = "mineral natural alcohol cafeina";

/** The words that count, without accents, plurals or figures. */
export function wordsOf(/** @type {string} */ name) {
  const words = name
    .normalize("NFD")
    .replace(/\p{Mn}/gu, "")
    .toLowerCase()
    .replace(/coca[\s-]*cola/g, "cocacola")
    .replace(/\bsin azucar\w*/g, "zero")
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
  const marks = marksOf(name);
  const [without, decaf] = [/\bsin\b/.test(marks), marks.includes("zero-zero")];
  const words = wordsOf(name).filter((word) => !decaf || !word.startsWith("descaf"));
  // "Zero sin cafeína" is a cola though it does not say so, and no coffee.
  if (decaf && !words.some((word) => word === "coca" || word === "pepsi")) words.push("coca");
  // Two words that are both of a mix are a mix: "ron cola" is not a soft drink.
  const kinds = said(KINDS, words);
  const mix = kinds.includes("cubata");
  const drinks = said(NAMES, words).filter((id) => !decaf || id !== "cafe");
  const dish = words.some((word) => isIn(FOOD, word) && !(without && word === "tostada"));
  // Without alcohol, and nothing says it is another thing: it is the beer, whatever its glass.
  const beer = without && !dish && [...drinks, ...kinds].every((id) => BEERS.includes(id));
  const named = beer ? ["sin"] : drinks;
  return {
    words,
    marks,
    bucket: isBucket(name),
    // What is cooked "al vino" or "a la sidra" is not the drink.
    food: dish || /\S\s+(?:al|a la)\s/i.test(name),
    // A coffee may be a "doble" too, and it is no beer.
    named: mix ? ["cubata"] : named.includes("cafe") ? ["cafe"] : named,
    kinds: beer ? BEERS : mix ? ["cubata"] : kinds,
  };
}

/** What an order is. What somebody typed counts as a drink only for its price: its own words say what it is. */
function whatWas(/** @type {Ordered} */ { name, of = "" }) {
  const drink = of.split(":")[0];
  const words = wordsOf(name);
  return { words, marks: marksOf(name), food: words.some((word) => isIn(FOOD, word)), typed: of.includes(":") && !drinkOf(of), drink, kinds: drink === OTHER ? [...said(NAMES, words), ...said(KINDS, words)] : [drink] };
}

/** Whether what the ticket says does not go against what was ordered. @param {ReturnType<typeof whatIs>} read @param {ReturnType<typeof whatWas>} asked */
function fits({ words, named, kinds }, asked) {
  const is = [...named, ...kinds];
  return !clash(words, asked.words) && (!is.length || !asked.kinds.length || asked.kinds.some((kind) => is.includes(kind)));
}

const isWithout = (/** @type {string} */ marks) => /\bsin\b/.test(marks);
/** Whether both are beers with alcohol, whatever the glass of each. @param {ReturnType<typeof whatIs>} read @param {ReturnType<typeof whatWas>} asked */
const bothBeers = (read, asked) => {
  const isOne = (/** @type {string[]} */ ids) => ids.some((id) => PLAIN_BEERS.includes(id));
  return !isWithout(read.marks) && !isWithout(asked.marks) && isOne([...read.named, ...read.kinds]) && isOne(asked.kinds);
};

/** Whether a line of the ticket could be this order, for somebody to say. */
export const couldBe = (/** @type {string} */ name, /** @type {Ordered} */ order) => {
  const [read, asked] = [whatIs(name), whatWas(order)];
  return !read.food && (fits(read, asked) || bothBeers(read, asked));
};
/** The same, when the ticket says what it is and it is as the order in what is not its name. */
const isLike = (/** @type {string} */ name, /** @type {Ordered} */ order) => {
  const [read, asked] = [whatIs(name), whatWas(order)];
  return read.named.length + read.kinds.length > 0 && isWithout(read.marks) === isWithout(asked.marks) && couldBe(name, order);
};

const has = (/** @type {string[]} */ all, /** @type {string} */ word) => all.some((one) => alike(one, word));

/** Whether every word asked for is on the ticket, whatever else it says. */
const sameName = (/** @type {string[]} */ ticket, /** @type {string[]} */ asked) => asked.length > 0 && (alike(ticket.join(""), asked.join("")) || (asked.every((word) => has(ticket, word)) && !(ticket.includes("zero") && !asked.includes("zero"))));

/** Whether the ticket says no word that the order leaves unexplained: "Carrillera al vino tinto" is no wine. @param {ReturnType<typeof whatIs>} read @param {ReturnType<typeof whatWas>} asked */
function explained(read, asked) {
  if (read.marks !== asked.marks) return false;
  const without = asked.drink === "sin";
  const own = asked.typed ? [] : [...NAMES, ...KINDS].filter(([ids]) => ids.includes(asked.drink) || (without && BEERS.includes(ids[0])));
  return read.words.every((word) => isIn(NEEDLESS, word) || (without && word === "tostada") || has(asked.words, word) || said(own, [word]).length > 0) || alike(read.words.join(""), asked.words.join(""));
}

/** How a name is remembered, whatever its accents, order or figures; empty when there is nothing in it to know it by. */
export function nameKey(/** @type {string} */ name) {
  const words = wordsOf(name).sort().join(" ");
  const marks = marksOf(name).trim().replace(/ +/g, " ");
  return words && marks ? `${words} (${marks})` : words;
}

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
  const pair = (/** @type {number[]} */ its, /** @type {number[]} */ theirs, /** @type {Pair["how"]} */ how, bucket = false) => {
    pairs.push({ items: its, orders: theirs, how, bucket });
    for (const i of its) freeItems.delete(i);
    for (const o of theirs) freeOrders.delete(o);
  };
  /** Pairs what fits only each other. */
  const onlyFit = (/** @type {(i: number, o: number) => boolean} */ fit, /** @type {Pair["how"]} */ how) => {
    const [its, theirs] = [[...freeItems], [...freeOrders]];
    const found = its.flatMap((i) => {
      const to = theirs.filter((o) => fit(i, o));
      return to.length === 1 && its.filter((one) => fit(one, to[0])).length === 1 ? [[i, to[0]]] : [];
    });
    for (const [i, o] of found) pair([i], [o], how);
  };

  const mayBe = (/** @type {number} */ i, /** @type {number} */ o) => fits(read[i], asked[o]);
  const named = (/** @type {number} */ i, /** @type {number} */ o) =>
    !read[i].bucket && mayBe(i, o) && (!read[i].food || asked[o].food) && (asked[o].typed ? sameName(read[i].words, asked[o].words) : read[i].named.includes(asked[o].drink));

  // By its name: one the table has said before, the one somebody typed, or the drink's own.
  onlyFit((i, o) => !read[i].bucket && known.get(nameKey(items[i].name)) === orders[o].of, "known");
  onlyFit((i, o) => asked[o].typed && mayBe(i, o) && read[i].marks === asked[o].marks && alike(read[i].words.join(""), asked[o].words.join("")), "sure");
  onlyFit((i, o) => named(i, o) && explained(read[i], asked[o]) && (asked[o].typed || read[i].named.length === 1), "sure");

  // What has a word nobody can place only comes after what has none: it must not hide a better one.
  const plain = (/** @type {number} */ i) => read[i].words.every((word) => isIn(NEEDLESS, word) || said([...NAMES, ...KINDS], [word]).length > 0);
  for (const could of [(/** @type {number} */ i, /** @type {number} */ o) => plain(i) && mayBe(i, o) && read[i].marks === asked[o].marks, mayBe]) {
    onlyFit((i, o) => named(i, o) && could(i, o), "guess");
    // By its kind: all the lines of a kind against all its orders.
    for (const [kind] of KINDS) {
      const ofKind = (/** @type {string[]} */ ids) => ids.some((id) => kind.includes(id));
      const theirs = [...freeOrders].filter((o) => ofKind(asked[o].kinds));
      const its = [...freeItems].filter((i) => !read[i].food && (ofKind(read[i].kinds) || ofKind(read[i].named)) && (could === mayBe || plain(i)));
      if (!theirs.length || !its.length) continue;
      const buckets = its.filter((i) => read[i].bucket);
      if (buckets.length) {
        if (buckets.length === its.length) pair(its, theirs, "guess", true);
        continue;
      }
      const agree = its.every((i) => theirs.every((o) => could(i, o)));
      if (agree && (its.length === 1 || theirs.length === 1) && (units(items, its) === units(orders, theirs) || its.length === theirs.length)) pair(its, theirs, "guess");
      else onlyFit((i, o) => its.includes(i) && theirs.includes(o) && could(i, o) && items[i].n === orders[o].n, "guess");
    }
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
    const own = drinkOf(of);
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
  /** @type {Drafted} */ ({ name: cut(item.name), n: item.n, cents: item.cents, who: Object.fromEntries(everybody.map((id) => [id, 1])), doubt: item.doubt, ask: item.cents !== 0, ticket: true });

/**
 * The lines of these orders with what the ticket says of them. One price for several orders is
 * shared by how many of each there were; a bucket stays whole, for whoever drank from it by how
 * many they had, and its other orders cost nothing more.
 * @param {Item[]} items
 * @param {Drafted[]} orders
 * @param {{ group: number, how: Pair["how"] | "hand", bucket?: boolean }} pair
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
    return [{ ...first, ...same, name: cut(items[0].name), ordered, n, cents, who, bucket: true }, ...rest.map((order) => ({ ...order, ...same, cents: cents === null ? null : 0, inside: items[0].name }))];
  }
  // What the table ordered says how many as well as the ticket does.
  if (how === "sure" && items.length === 1 && n === asked && same.doubt === "count" && orders.length === 1) same.doubt = null;
  if (orders.length === 1) return [{ ...orders[0], ...same, name: name ?? orders[0].name, ...(name ? { ordered } : {}), n, cents, ...(n === asked ? {} : { asked }) }];
  const parts = cents === null ? null : split(cents, orders.map((order) => order.n));
  return orders.map((order, i) => ({ ...order, ...same, cents: parts && parts[i] }));
}

/** Whether what the ticket says of several orders is told on this one: the first that carries its price. */
export const mainOf = (/** @type {Drafted[]} */ lines, /** @type {Drafted} */ line) => line.group === undefined || lines.find(({ group, inside }) => group === line.group && !inside) === line;

/**
 * The orders a line nobody ordered could be, for somebody to say: those that are not on the ticket,
 * and those it has fewer of. The ones with as many come first.
 * @param {Drafted} line
 * @param {Drafted[]} lines
 */
export function offersOf(line, lines) {
  if (!line.ask) return [];
  const lacks = (/** @type {Drafted} */ order) => (order.absent ? order.n : (order.asked ?? 0) - order.n);
  const sharing = (/** @type {Drafted} */ order) => lines.filter(({ group }) => group === order.group).length > 1;
  return lines
    .filter((order) => order.of && (order.absent ? order.cents === null && couldBe(line.name, order) : order.asked && !order.bucket && !sharing(order) && order.cents !== null && line.cents !== null && lacks(order) >= line.n && isLike(line.name, order)))
    .sort((a, b) => Number(lacks(b) === line.n) - Number(lacks(a) === line.n));
}

/** Under this much, in cents, what nobody ordered is a tapa that needs no question. */
const HEAVY = 1000;

/**
 * What the ticket has and nobody ordered, when it cannot be shared by all without asking: `same`,
 * it may be an order that is missing; `heavy`, it is more than half of the total, as when another
 * table's is on the ticket. Null when there is nothing to ask.
 * @param {Drafted[]} lines
 * @param {number | null} cents the total
 * @returns {{ kind: "same" | "heavy", lines: Drafted[], offers: Drafted[], cents: number } | null}
 */
export function strayOf(lines, cents) {
  const loose = lines.filter(({ ask }) => ask);
  for (const line of loose) {
    const offers = offersOf(line, lines);
    if (offers.length) return { kind: "same", lines: [line], offers, cents: line.cents ?? 0 };
  }
  const weight = total(loose.map((line) => line.cents ?? 0));
  const all = cents ?? total(lines.map((line) => line.cents ?? 0));
  return weight > HEAVY && weight * 2 > all ? { kind: "heavy", lines: loose, offers: [], cents: weight } : null;
}

/**
 * The ticket without some of its lines, that are another table's. Null when what is left to pay
 * cannot be told: a price that is missing, or a discount or a VAT that were for them too.
 * @template {import("./ticket.js").Ticket} T
 * @param {T} ticket
 * @param {Drafted[]} lines
 * @returns {T | null}
 */
export function without(ticket, lines) {
  if (ticket.off || ticket.discount || lines.some(({ cents }) => cents === null)) return null;
  const items = [...ticket.items];
  for (const { name, n, cents } of lines) {
    const at = items.findIndex((item) => cut(item.name) === name && item.n === n && item.cents === cents);
    if (at === -1) return null;
    items.splice(at, 1);
  }
  return { ...ticket, items, total: ticket.total === null ? null : ticket.total - total(lines.map(({ cents }) => cents ?? 0)) };
}

/** The lines with something still in doubt, for somebody to look at. */
export const pending = (/** @type {Drafted[]} */ lines) =>
  lines.filter((line) => line.ask || (line.absent && (line.cents === null || line.kept)) || (mainOf(lines, line) && (line.doubt || line.asked || line.how === "guess")));

/**
 * Whether `off`, what a total has over the lines, is only what the ticket itself explains to the
 * cent: its discount, or the VAT charged apart. Any other difference is for somebody to share out.
 * @param {import("./ticket.js").Ticket} ticket
 * @param {number | null} total
 * @param {number} off
 */
export const explains = (ticket, total, off) => ticket.total !== null && total === ticket.total && off === (ticket.off ?? 0) - ticket.discount && (ticket.tax || (ticket.off === 0 && ticket.discount > 0));

/**
 * What an order without a price would take in silence of a ticket's total: what the ticket has over
 * the prices, less its discount and its VAT. `lost`: there is something the ticket does not explain
 * and only orders that are not in it to put it on; `free`: it adds up without them; `unread`: some
 * of what has no price is on the ticket. Null when no line is left without its price or no order
 * takes anything.
 * @param {import("./ticket.js").Ticket} ticket
 * @param {Drafted[]} lines
 * @param {number | null} cents the total
 * @returns {{ kind: "lost" | "free" | "unread", missing: number, explained: number, blank: Drafted[] } | null}
 */
export function gapOf(ticket, lines, cents) {
  const blank = lines.filter((line) => line.cents === null);
  if (cents === null || !blank.length) return null;
  const explained = (ticket.tax ? Number(ticket.off) : 0) - ticket.discount;
  const rest = cents - total(lines.map((line) => line.cents ?? 0));
  const missing = rest - explained;
  const absent = blank.every((line) => line.absent);
  if (absent && missing === 0) return { kind: "free", missing, explained, blank };
  if (rest <= 0) return null;
  return { kind: absent && missing > 0 ? "lost" : "unread", missing, explained, blank };
}

/**
 * What each order of the gap comes to when what is missing is theirs: only that, since the
 * discount and the VAT are everybody's.
 * @param {Parameters<typeof lineShares>[0]} tab
 * @param {Drafted[]} lines
 * @param {{ blank: Drafted[], explained: number }} gap
 * @param {number} cents the total
 */
export function theirPrices(tab, lines, { blank, explained }, cents) {
  const { amounts } = lineShares(tab, lines, cents - explained);
  return blank.map((line) => amounts[lines.indexOf(line)]);
}

/**
 * The lines without anything the ticket said, for when it no longer goes with the rounds: its own
 * lines go and its prices are left empty. What was typed by hand stays; `typed` are the lines whose
 * price somebody changed after the ticket.
 * @param {Drafted[]} lines
 * @param {Drafted[]} orders the ones there are now
 * @param {Set<number | undefined>} typed
 * @returns {Drafted[]}
 */
export const handOnly = (lines, orders, typed) =>
  lines.flatMap((line) => {
    if (line.read === undefined && !line.ticket) return [{ ...line, absent: false, kept: false }];
    const mine = typed.has(line.uid);
    if (!line.of) return mine ? [{ ...line, ticket: false, ask: false, doubt: null, read: undefined }] : [];
    const order = orders.find(({ of }) => of === line.of);
    if (!order) return [];
    const keeps = mine && !line.bucket && (!line.whole || line.n === order.n);
    return [{ ...order, uid: line.uid, before: false, cents: null, text: keeps ? line.text : "", whole: keeps ? line.whole : false }];
  });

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
  const kept = orders.map((order) => placed.find(({ of }) => of === order.of) ?? { ...order, absent: true, ...(order.cents === null ? {} : { kept: true }) });
  const loose = items.filter((_, i) => !pairs.some((pair) => pair.items.includes(i)));
  for (const line of added) {
    const at = loose.findIndex(({ name }) => alike(nameKey(name), nameKey(line.name)));
    if (at === -1) kept.push(line);
    else kept.push({ ...line, n: loose[at].n, cents: loose[at].cents, doubt: loose.splice(at, 1)[0].doubt });
  }
  return { lines: [...kept, ...loose.map((item) => alone(item, everybody))], groups };
}
