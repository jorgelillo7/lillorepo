// Who owes what. A round is shared in equal parts by whoever drinks in it or, if the table says
// so, by the approximate price of what each one drinks. With the bar's prices noted (`lines`), each
// one pays exactly what they had. Amounts are whole cents, and nothing here is stored: it is worked
// out again from the rounds and the payments every time.

import { DRINK, DRINKS, OTHER, PASS, drinkOf } from "./drinks.js";

/**
 * @typedef {{ d: string, t?: string, as?: string, late?: boolean }} Pick
 * One line of what the bar charged: `n` of something for `cents` in all, null when nobody knows
 * its price. `who` had it, with how many units each: they weigh the split and need not add up to
 * `n`. `of` is the order it comes from (`keyOf`) and `d` the drink whose approximate price it takes.
 * @typedef {{ name: string, n: number, cents: number | null, who: Record<string, number>, of?: string, d?: string }} Line
 * `moved`: an order changed after its prices were noted, and nobody has looked at them since.
 * @typedef {{ n: number, by: number, state: "open" | "closed" | "void", payer: number | null,
 *   cents: number | null, picks: Record<string, Pick>, closer?: number, served?: boolean, bill?: number, pot?: boolean,
 *   lines?: Line[], moved?: boolean }} Round
 * `cents` is null when nobody typed the total: it is what the `lines` add up to or, once orders
 * that changed have left none, an estimate.
 * @typedef {{ id: number, payer: number, cents: number | null, pot?: boolean, lines?: Line[], moved?: boolean }} Bill
 * @typedef {{ keeper: number, puts: { id: number, person: number, cents: number }[], closed?: boolean }} Pot
 * @typedef {{ id: number, from: number, to: number, cents: number }} Payment
 * @typedef {{ people: { id: number }[], rounds: Round[], payments: Payment[],
 *   prices: Record<string, number>, byDrink?: boolean, bills?: Bill[], pot?: Pot | null }} Tab
 */

/**
 * Splits `total` by weight. The cents left over go one each to the largest remainders, the
 * first in the list on a tie, so the parts always add up to the total.
 * @param {number} total
 * @param {number[]} weights
 * @returns {number[]}
 */
export function split(total, weights) {
  const sum = weights.reduce((a, b) => a + b, 0);
  if (sum === 0) return weights.map(() => 0);
  const parts = weights.map((weight) => Math.floor((total * weight) / sum));
  const left = total - parts.reduce((a, b) => a + b, 0);
  weights
    .map((weight, index) => ({ index, rest: (total * weight) % sum }))
    .sort((a, b) => b.rest - a.rest || a.index - b.index)
    .slice(0, left)
    .forEach(({ index }) => parts[index]++);
  return parts;
}

/**
 * The table's approximate price of a pick; 0 for whoever sits the round out.
 * @param {Tab} tab
 * @param {Pick} pick
 */
export function priceOf(tab, pick) {
  if (pick.d === PASS) return 0;
  const id = weightOf(pick);
  return tab.prices[id] ?? DRINK.get(id)?.cents ?? DRINKS[0].cents;
}

const sum = (/** @type {number[]} */ numbers) => numbers.reduce((a, b) => a + b, 0);

/**
 * What each line comes to and each person's exact part of them all. Lines without a price share
 * what the others leave of the total `cents`, by their approximate prices; with no total typed, or
 * nothing left of it, they count at those prices.
 * @param {Tab} tab
 * @param {Line[]} lines
 * @param {number | null} cents the total typed, if any
 */
export function lineShares(tab, lines, cents) {
  const blank = lines.filter((line) => line.cents === null);
  const known = sum(lines.map((line) => line.cents ?? 0));
  const guesses = blank.map(({ n, d }) => n * priceOf(tab, { d: d ?? "" }));
  const filled = cents !== null && cents > known ? split(cents - known, guesses) : guesses;
  const amounts = lines.map((line) => line.cents ?? filled[blank.indexOf(line)]);
  const people = tab.people.filter(({ id }) => lines.some(({ who }) => who[id]));
  const own = people.map(() => 0);
  lines.forEach(({ who }, index) => split(amounts[index], people.map(({ id }) => who[id] ?? 0)).forEach((part, i) => (own[i] += part)));
  const added = sum(amounts);
  const total = cents ?? added;
  // A discount or a tip, in proportion to what each one had.
  const parts = total === added ? own : split(total, added ? own : people.map(() => 1));
  return {
    total,
    amounts,
    /** What the lines add up to, and what the total typed is over it or, below zero, under it. */
    added,
    off: total - added,
    estimated: cents === null && blank.length > 0,
    /** Whose part has some guess in it: they had a line without a price, or one spreads over all. */
    guessed: new Set(people.filter(({ id }) => blank.length > 0 && (total !== added || blank.some(({ who }) => who[id]))).map(({ id }) => id)),
    parts: new Map(people.map(({ id }, index) => /** @type {[number, number]} */ ([id, parts[index]]))),
  };
}

/**
 * Whether a total typed can go with the prices already noted, which then stay.
 * @param {Tab} tab
 * @param {{ cents: number | null, lines?: Line[] }} held
 * @param {number | null} cents
 */
export const pricesFit = (tab, held, cents) => !held.lines || cents === held.cents || lineShares(tab, held.lines, cents).off === 0;

/**
 * What a round cost and each person's part of it. `estimated` when nobody knows what the bar charged.
 * @param {Tab} tab
 * @param {Round} round
 */
export function shares(tab, round) {
  const drinkers = tab.people.filter((person) => round.picks[person.id] && round.picks[person.id].d !== PASS);
  const prices = drinkers.map((person) => priceOf(tab, round.picks[person.id]));
  const estimate = sum(prices);
  if (round.lines) {
    const { total, estimated, parts } = lineShares(tab, round.lines, round.cents);
    return { total, estimate, estimated, uneven: false, parts };
  }
  const total = drinkers.length ? (round.cents ?? estimate) : 0;
  const parts = split(total, tab.byDrink ? prices : prices.map(() => 1));
  return {
    total,
    estimate,
    estimated: round.cents === null,
    /** Somebody's drink costs twice somebody else's: equal parts would not be fair to all. */
    uneven: Math.max(...prices) >= 2 * Math.min(...prices),
    parts: new Map(drinkers.map((person, index) => [person.id, parts[index]])),
  };
}

/** Whether a round was drunk and nobody has said who paid it, alone or in a bill. */
export function owing(/** @type {Round} */ round) {
  return round.state === "closed" && round.payer === null && round.bill === undefined && order(round).length > 0;
}

/**
 * Each person's part of a bill for several rounds: by how many of them they drank in or, if the
 * table says so, by the approximate price of what they drank in all of them.
 * @param {Tab} tab
 * @param {Round[]} rounds
 * @param {number} cents
 * @returns {Map<number, number>}
 */
export function billShares(tab, rounds, cents) {
  const weights = tab.people.map(({ id }) =>
    rounds.reduce((sum, { picks }) => {
      const pick = picks[id];
      return sum + (!pick || pick.d === PASS ? 0 : tab.byDrink ? priceOf(tab, pick) : 1);
    }, 0),
  );
  const parts = split(cents, weights);
  return new Map(tab.people.map(({ id }, index) => /** @type {[number, number]} */ ([id, parts[index]])).filter(([, part]) => part > 0));
}

/** The rounds of a bill that still count. */
export const roundsOf = (/** @type {Tab} */ tab, /** @type {Bill} */ bill) => tab.rounds.filter((round) => round.bill === bill.id && round.state === "closed");

/**
 * What a bill cost and each person's part of it: by its lines, if it has them.
 * @param {Tab} tab
 * @param {Bill} bill
 */
export function billOf(tab, bill) {
  if (bill.lines) return lineShares(tab, bill.lines, bill.cents);
  const rounds = roundsOf(tab, bill);
  const total = bill.cents ?? sum(rounds.map((round) => shares(tab, round).estimate));
  return { total, estimated: bill.cents === null, parts: billShares(tab, rounds, total) };
}

/**
 * The rounds and the bills somebody has to look at: an order changed after their prices were
 * noted, or left a bill without any. What a pot already shared out paid stays as it is.
 * @param {Tab} tab
 */
export function toReview(tab) {
  const stays = (/** @type {Round | Bill} */ { pot }) => pot && tab.pot?.closed;
  return {
    rounds: tab.rounds.filter((round) => round.state === "closed" && round.moved && round.payer !== null && !stays(round)),
    bills: (tab.bills ?? []).filter((bill) => (bill.moved || (bill.cents === null && !bill.lines)) && billOf(tab, bill).parts.size > 0 && !stays(bill)),
  };
}

/**
 * What was put in the pot, what it has paid and what is left, below zero when whoever keeps it
 * has had to add their own. `estimated` when some round it paid has no bill typed.
 * @param {Tab} tab
 */
export function potOf(tab) {
  const put = sum((tab.pot?.puts ?? []).map(({ cents }) => cents));
  const rounds = tab.rounds.filter((round) => round.pot && round.state === "closed").map((round) => shares(tab, round));
  const bills = (tab.bills ?? []).filter((bill) => bill.pot).map((bill) => billOf(tab, bill));
  const paid = [...rounds, ...bills.filter(({ parts }) => parts.size > 0)];
  const spent = sum(paid.map(({ total }) => total));
  return { put, spent, left: put - spent, estimated: paid.some(({ estimated }) => estimated) };
}

/**
 * Per person: what they put in, at the bar or in the pot, what they drank and their balance,
 * payments between them included. The balances always add up to zero. An open pot is nobody's
 * debt yet; once closed, whoever keeps it owes what was put in and is owed what it paid.
 * @param {Tab} tab
 */
export function accounts(tab) {
  const { pot } = tab;
  const held = pot != null && !pot.closed;
  /** @type {Map<number, { paid: number, drank: number, balance: number }>} */
  const all = new Map(tab.people.map((person) => [person.id, { paid: 0, drank: 0, balance: 0 }]));
  const of = (/** @type {number} */ id) => /** @type {{ paid: number, drank: number, balance: number }} */ (all.get(id));
  /** @type {(payer: number, total: number, parts: Map<number, number>, fromPot?: boolean) => void} */
  const charge = (payer, total, parts, fromPot) => {
    if (!fromPot) of(payer).paid += total;
    const counts = !(fromPot && held);
    if (counts) of(fromPot && pot ? pot.keeper : payer).balance += total;
    for (const [id, part] of parts) {
      of(id).drank += part;
      if (counts) of(id).balance -= part;
    }
  };
  for (const round of tab.rounds) {
    if (round.state !== "closed" || round.payer === null) continue;
    const { total, parts } = shares(tab, round);
    charge(round.payer, total, parts, round.pot);
  }
  for (const bill of tab.bills ?? []) {
    const { total, parts } = billOf(tab, bill);
    // Every one of its rounds may have been changed to nobody drinking: then it moves no money.
    if (parts.size > 0) charge(bill.payer, total, parts, bill.pot);
  }
  for (const { person, cents } of pot?.puts ?? []) {
    of(person).paid += cents;
    if (held || !pot) continue;
    of(person).balance += cents;
    of(pot.keeper).balance -= cents;
  }
  for (const { from, to, cents } of tab.payments) {
    of(from).balance += cents;
    of(to).balance -= cents;
  }
  return all;
}

/**
 * The fewest payments, near enough, that leave these balances even: whoever owes most pays
 * whoever is owed most, until nobody owes anything. At most one fewer than people.
 * @param {Map<number, number>} balances
 */
function plan(balances) {
  const left = [...balances].map(([id, balance]) => ({ id, balance }));
  const transfers = [];
  for (;;) {
    const from = left.reduce((a, b) => (b.balance < a.balance ? b : a), { id: 0, balance: 0 });
    const to = left.reduce((a, b) => (b.balance > a.balance ? b : a), { id: 0, balance: 0 });
    if (from.balance === 0 || to.balance === 0) return transfers;
    const cents = Math.min(-from.balance, to.balance);
    transfers.push({ from: from.id, to: to.id, cents });
    from.balance += cents;
    to.balance -= cents;
  }
}

/**
 * The payments still to be made to leave everybody even. One already made only takes its own
 * line away: worked out from the balances alone, it would change who the others have to pay.
 * Only a payment that was not in the plan, as when a round changes after it, makes a new one.
 * @param {Tab} tab
 */
export function settle(tab) {
  const balances = new Map([...accounts({ ...tab, payments: [] })].map(([id, { balance }]) => [id, balance]));
  let transfers = plan(balances);
  for (const { from, to, cents } of tab.payments) {
    balances.set(from, (balances.get(from) ?? 0) + cents);
    balances.set(to, (balances.get(to) ?? 0) - cents);
    const due = transfers.find((debt) => debt.from === from && debt.to === to && debt.cents >= cents);
    if (due) due.cents -= cents;
    else transfers = plan(balances);
    transfers = transfers.filter((debt) => debt.cents > 0);
  }
  return transfers;
}

/**
 * A person's latest real drink, however many rounds ago.
 * @param {Tab} tab
 * @param {number} person
 * @param {number} [before] only rounds under this number
 * @returns {Pick | null}
 */
export function usual(tab, person, before = Infinity) {
  for (let i = tab.rounds.length - 1; i >= 0; i--) {
    const { n, state, picks } = tab.rounds[i];
    const pick = picks[person];
    if (n < before && state !== "void" && pick && pick.d !== PASS) {
      return { d: pick.d, ...(pick.t ? { t: pick.t } : {}), ...(pick.as ? { as: pick.as } : {}) };
    }
  }
  return null;
}

/** What tells one order from another: the drink and, if it was asked for by a name, the name. */
export const keyOf = (/** @type {Pick} */ pick) => (pick.t ? `${pick.d}:${pick.t.toLocaleLowerCase("es")}` : pick.d);

/** The drink of the menu whose approximate price a pick takes. */
const weightOf = (/** @type {Pick} */ pick) => (pick.d === OTHER ? (pick.as ?? "refresco") : pick.d);

/**
 * The list to read at the bar: the drinks grouped, in the order of the menu, then the others.
 * @param {Round} round
 * @returns {{ key: string, d: string, name: string, count: number, people: number[], late: boolean }[]}
 */
export function order(round) {
  /** @type {Map<string, { key: string, d: string, name: string, count: number, people: number[], late: boolean }>} */
  const lines = new Map();
  for (const [person, pick] of Object.entries(round.picks)) {
    if (pick.d === PASS) continue;
    const key = keyOf(pick);
    const line = lines.get(key) ?? { key, d: pick.d, name: "", count: 0, people: [], late: false };
    line.count++;
    line.people.push(Number(person));
    line.late ||= pick.late === true;
    const drink = drinkOf(key);
    line.name ||= pick.t ?? "";
    if (drink) line.name = line.count === 1 ? drink.one : drink.many;
    lines.set(key, line);
  }
  const place = (/** @type {string} */ d) => (DRINK.has(d) ? DRINKS.findIndex((drink) => drink.id === d) : DRINKS.length);
  return [...lines.values()].sort((a, b) => place(a.d) - place(b.d) || a.name.localeCompare(b.name, "es"));
}

/** A line's name for how many there are, when it is a drink of the menu. */
export function lineName(/** @type {Line} */ { name, n, of }) {
  const drink = drinkOf(of);
  return drink && (name === drink.one || name === drink.many) ? (n === 1 ? drink.one : drink.many) : name;
}

/**
 * The latest price noted at the table for one of what was ordered as `of`; null if there is none.
 * A line that was shared, as a bucket, says nothing of what one costs, nor does one that was free.
 */
function lastPrice(/** @type {Tab} */ tab, /** @type {string} */ of) {
  const noted = [
    ...tab.rounds.map(({ n, lines }) => ({ n, lines })),
    ...(tab.bills ?? []).map(({ id, lines }) => ({ n: Math.max(0, ...tab.rounds.filter(({ bill }) => bill === id).map(({ n }) => n)), lines })),
  ].sort((a, b) => b.n - a.n);
  for (const { lines } of noted) {
    const line = lines?.find((one) => one.of === of && one.cents && sum(Object.values(one.who)) === one.n);
    if (line) return Math.round(Number(line.cents) / line.n);
  }
  return null;
}

/**
 * The lines of what was ordered in `rounds`, one per drink, each at the latest price this table
 * noted for it.
 * @param {Tab} tab
 * @param {Round[]} rounds
 * @returns {Line[]}
 */
export function linesOf(tab, rounds) {
  /** @type {Map<string, Line>} */
  const lines = new Map();
  for (const round of rounds) {
    for (const { key, name, count, people } of order(round)) {
      const line = lines.get(key) ?? { name, n: 0, cents: null, who: {}, of: key, d: weightOf(round.picks[people[0]]) };
      line.n += count;
      for (const id of people) line.who[id] = (line.who[id] ?? 0) + 1;
      lines.set(key, line);
    }
  }
  const menu = [...DRINKS.map(({ id }) => id), OTHER];
  const place = (/** @type {Line} */ { of = OTHER }) => menu.indexOf(of.split(":")[0]);
  return [...lines.values()]
    .sort((a, b) => place(a) - place(b) || a.name.localeCompare(b.name, "es"))
    .map((line) => {
      const price = lastPrice(tab, /** @type {string} */ (line.of));
      return { ...line, name: lineName(line), cents: price === null ? null : price * line.n };
    });
}

/**
 * Follows in `lines` an order that changed: one unit less of what it was and one more of what it
 * is, which has no price if nobody else had it. In a line that is shared, where the units are not
 * what was charged, only who shares it changes. Says whether anything did.
 * @param {Line[]} lines
 * @param {number} person
 * @param {Pick | undefined} before
 * @param {Pick | undefined} after
 */
export function moveOrder(lines, person, before, after) {
  const [was, is] = [before, after].map((pick) => (pick && pick.d !== PASS ? keyOf(pick) : null));
  if (was === is) return false;
  const old = lines.find(({ of, who }) => was !== null && of === was && who[person]);
  /** @type {(line: Line, by: 1 | -1) => void} */
  const change = (line, by) => {
    const each = sum(Object.values(line.who)) === line.n;
    line.who[person] = (line.who[person] ?? 0) + by;
    if (!line.who[person]) delete line.who[person];
    if (!each) return;
    if (line.cents !== null) line.cents = Math.round((line.cents * (line.n + by)) / line.n);
    line.n += by;
  };
  if (old) {
    change(old, -1);
    if (!Object.keys(old.who).length) lines.splice(lines.indexOf(old), 1);
  }
  if (!after || is === null) return old !== undefined;
  const same = lines.find(({ of }) => of === is);
  if (same) change(same, 1);
  else lines.push({ name: after.t ?? DRINK.get(after.d)?.one ?? "", n: 1, cents: null, who: { [person]: 1 }, of: is, d: weightOf(after) });
  return true;
}

function hashOf(/** @type {string} */ text) {
  let hash = 0x811c9dc5;
  for (let i = 0; i < text.length; i++) hash = Math.imul(hash ^ text.charCodeAt(i), 0x01000193) >>> 0;
  return hash.toString(36);
}

/**
 * A mark of who paid, how much and at what prices, for whoever changes it to say what they were
 * looking at. A name counts by its letters and digits: the server tidies the rest up.
 */
export function paidMark(/** @type {{ payer: number | null, pot?: boolean, cents: number | null, lines?: Line[] | null }} */ { payer, pot = false, cents, lines }) {
  const prices = lines?.map(({ name, n, cents, who, of }) => [name.replace(/[^\p{L}\p{N}]+/gu, ""), n, cents, Object.entries(who), of ?? null]);
  return JSON.stringify([payer, pot, cents, prices ? hashOf(JSON.stringify(prices)) : null]);
}

/** Whether two marks differ in nothing but the prices. */
export const samePayment = (/** @type {string} */ one, /** @type {string} */ other) => String(JSON.parse(one).slice(0, 3)) === String(JSON.parse(other).slice(0, 3));

/**
 * A short mark of who ordered what in `rounds`: prices are noted for what somebody was looking at,
 * and are refused if it has changed since.
 */
export function orderMark(/** @type {Round[]} */ rounds) {
  return hashOf(JSON.stringify(rounds.map(({ n, picks }) => [n, ...Object.entries(picks).flatMap(([id, pick]) => (pick.d === PASS ? [] : [id, keyOf(pick)]))])));
}
