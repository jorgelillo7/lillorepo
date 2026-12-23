// Who owes what. A round is shared in equal parts by whoever drinks in it or, if the table says
// so, by the approximate price of what each one drinks. Amounts are whole cents, and nothing here is stored: it is worked out again
// from the rounds and the payments every time.

import { DRINK, DRINKS, OTHER, PASS } from "./drinks.js";

/**
 * @typedef {{ d: string, t?: string, as?: string, late?: boolean }} Pick
 * @typedef {{ n: number, by: number, state: "open" | "closed" | "void", payer: number | null,
 *   cents: number | null, picks: Record<string, Pick>, closer?: number, served?: boolean, bill?: number }} Round
 * @typedef {{ id: number, payer: number, cents: number }} Bill
 * @typedef {{ id: number, from: number, to: number, cents: number }} Payment
 * @typedef {{ people: { id: number }[], rounds: Round[], payments: Payment[],
 *   prices: Record<string, number>, byDrink?: boolean, bills?: Bill[] }} Tab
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

/**
 * Per person: what they paid at the bar, what they drank and their balance, payments between
 * them included. The balances always add up to zero.
 * @param {Tab} tab
 */
export function accounts(tab) {
  /** @type {Map<number, { paid: number, drank: number, balance: number }>} */
  const all = new Map(tab.people.map((person) => [person.id, { paid: 0, drank: 0, balance: 0 }]));
  const of = (/** @type {number} */ id) => /** @type {{ paid: number, drank: number, balance: number }} */ (all.get(id));
  for (const round of tab.rounds) {
    if (round.state !== "closed" || round.payer === null) continue;
    const { total, parts } = shares(tab, round);
    of(round.payer).paid += total;
    of(round.payer).balance += total;
    for (const [id, part] of parts) {
      of(id).drank += part;
      of(id).balance -= part;
    }
  }
  for (const bill of tab.bills ?? []) {
    const parts = billShares(tab, tab.rounds.filter((round) => round.bill === bill.id && round.state === "closed"), bill.cents);
    // Every one of its rounds may have been changed to nobody drinking: then it moves no money.
    if (parts.size === 0) continue;
    of(bill.payer).paid += bill.cents;
    of(bill.payer).balance += bill.cents;
    for (const [id, part] of parts) {
      of(id).drank += part;
      of(id).balance -= part;
    }
  }
  for (const { from, to, cents } of tab.payments) {
    of(from).balance += cents;
    of(to).balance -= cents;
  }
  return all;
}

/**
 * The payments that leave everybody even: whoever owes most pays whoever is owed most, until
 * nobody owes anything. At most one payment fewer than people.
 * @param {Tab} tab
 */
export function settle(tab) {
  const left = [...accounts(tab)].map(([id, { balance }]) => ({ id, balance }));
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
