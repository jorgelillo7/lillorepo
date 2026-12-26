// Who owes what. A round is shared in equal parts by whoever drinks in it or, if the table says
// so, by the approximate price of what each one drinks. Amounts are whole cents, and nothing here is stored: it is worked out again
// from the rounds and the payments every time.

import { DRINK, DRINKS, OTHER, PASS } from "./drinks.js";

/**
 * @typedef {{ d: string, t?: string, as?: string, late?: boolean }} Pick
 * @typedef {{ n: number, by: number, state: "open" | "closed" | "void", payer: number | null,
 *   cents: number | null, picks: Record<string, Pick>, closer?: number, served?: boolean, bill?: number, pot?: boolean }} Round
 * @typedef {{ id: number, payer: number, cents: number, pot?: boolean }} Bill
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
  const id = pick.d === OTHER ? (pick.as ?? "refresco") : pick.d;
  return tab.prices[id] ?? DRINK.get(id)?.cents ?? DRINKS[0].cents;
}

/**
 * What a round cost and each person's part of it. `estimated` when nobody typed the bill.
 * @param {Tab} tab
 * @param {Round} round
 */
export function shares(tab, round) {
  const drinkers = tab.people.filter((person) => round.picks[person.id] && round.picks[person.id].d !== PASS);
  const prices = drinkers.map((person) => priceOf(tab, round.picks[person.id]));
  const estimate = prices.reduce((a, b) => a + b, 0);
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
const roundsOf = (/** @type {Tab} */ tab, /** @type {Bill} */ bill) => tab.rounds.filter((round) => round.bill === bill.id && round.state === "closed");

/**
 * What was put in the pot, what it has paid and what is left, below zero when whoever keeps it
 * has had to add their own. `estimated` when some round it paid has no bill typed.
 * @param {Tab} tab
 */
export function potOf(tab) {
  const put = (tab.pot?.puts ?? []).reduce((sum, { cents }) => sum + cents, 0);
  const rounds = tab.rounds.filter((round) => round.pot && round.state === "closed");
  const bills = (tab.bills ?? []).filter((bill) => bill.pot && billShares(tab, roundsOf(tab, bill), bill.cents).size > 0);
  const spent = rounds.reduce((sum, round) => sum + shares(tab, round).total, 0) + bills.reduce((sum, { cents }) => sum + cents, 0);
  return { put, spent, left: put - spent, estimated: rounds.some((round) => round.cents === null) };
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
    const parts = billShares(tab, roundsOf(tab, bill), bill.cents);
    // Every one of its rounds may have been changed to nobody drinking: then it moves no money.
    if (parts.size > 0) charge(bill.payer, bill.cents, parts, bill.pot);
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
    const key = pick.t ? `${pick.d}:${pick.t.toLocaleLowerCase("es")}` : pick.d;
    const line = lines.get(key) ?? { key, d: pick.d, name: "", count: 0, people: [], late: false };
    line.count++;
    line.people.push(Number(person));
    line.late ||= pick.late === true;
    const drink = DRINK.get(pick.d);
    line.name ||= pick.t ?? "";
    if (drink && !pick.t) line.name = line.count === 1 ? drink.one : drink.many;
    lines.set(key, line);
  }
  const place = (/** @type {string} */ d) => (DRINK.has(d) ? DRINKS.findIndex((drink) => drink.id === d) : DRINKS.length);
  return [...lines.values()].sort((a, b) => place(a.d) - place(b.d) || a.name.localeCompare(b.name, "es"));
}
