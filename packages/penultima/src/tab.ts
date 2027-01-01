// The rules of a table: each action takes its state and changes it, or refuses with a reason.
// Pure, so two actions at once are settled by applying them one after the other.

import { COUNTS_AS, DRINK, OTHER, PASS } from "../web/drinks.js";
import { MOST } from "../web/euros.js";
import { accounts, lineShares, linesOf, moveOrder, orderMark, owing, paidMark, roundsOf, settle, usual } from "../web/money.js";
import type { Bill, Line, Person, Pick, Round, Tab } from "./types.ts";

export const LIMITS = {
  name: 20,
  tab: 30,
  drink: 32,
  people: 30,
  rounds: 60,
  payments: 200,
  bills: 20,
  puts: 120,
  cents: MOST,
  seats: 6,
  /** The bar's prices: the characters of a line's name, the units in one, the lines of a round or a bill and of a table. */
  line: 40,
  units: 999,
  lines: 40,
  allLines: 400,
  /** What a page says it was looking at, by `paidMark`. */
  mark: 64,
};
const REMEMBERED = 60;

export class Refused extends Error {}

type Body = Record<string, unknown>;

/** Everything invisible but the joiner (U+200D) that holds an emoji of several together. */
const INVISIBLE = /[\s\p{Cc}\p{Cn}\p{Co}\p{Cs}\u00ad\u061c\u200b\u200c\u200e\u200f\u202a-\u202e\u2060-\u206f\ufeff]+/gu;
const letters = new Intl.Segmenter("es");

/** Spaces collapsed and cut to `limit` characters, never through the middle of an emoji. */
export function clean(value: unknown, limit: number): string {
  if (typeof value !== "string") return "";
  let kept = "";
  for (const { segment } of letters.segment(value.slice(0, 500).replace(INVISIBLE, " ").replace(/^[\s\u200d]+|[\s\u200d]+$/g, ""))) {
    if ([...kept, ...segment].length > limit) break;
    kept += segment;
  }
  return kept.trim();
}

/** Days without a change before a table is deleted: with everybody even, and with money pending. */
export const KEPT_DAYS = { even: 14, pending: 90 };

const potOpen = (tab: Tab) => tab.pot !== undefined && !tab.pot.closed;

/** Whether somebody still owes, a round has nobody to say who paid it or a pot is not shared out. */
export const unsettled = (tab: Tab) => potOpen(tab) || tab.rounds.some(owing) || [...accounts(tab).values()].some(({ balance }) => balance !== 0);

export const newTab = (): Tab => ({ people: [], rounds: [], payments: [], prices: {}, done: [], next: 1 });

const same = (a: string, b: string) => a.localeCompare(b, "es", { sensitivity: "base" }) === 0;

export function addPerson(tab: Tab, name: unknown): Person {
  const given = clean(name, LIMITS.name);
  if (!given) throw new Refused("name");
  if (tab.people.some((person) => same(person.name, given))) throw new Refused("name-taken");
  if (tab.people.length >= LIMITS.people) throw new Refused("full");
  const person: Person = { id: tab.next++, name: given, gone: false, seats: [] };
  tab.people.push(person);
  return person;
}

/** This browser answers as `person` from now on, and as nobody else at the table. */
export function sit(tab: Tab, person: Person, seat: string): void {
  for (const other of tab.people) other.seats = other.seats.filter((hash) => hash !== seat);
  person.seats = [...person.seats, seat].slice(-LIMITS.seats);
  person.gone = false;
}

export const seated = (tab: Tab, seat: string | null) =>
  seat === null ? undefined : tab.people.find((person) => person.seats.includes(seat));

function person(tab: Tab, id: unknown): Person {
  const found = tab.people.find((one) => one.id === id);
  if (!found) throw new Refused("person");
  return found;
}

function round(tab: Tab, n: unknown): Round {
  const found = tab.rounds.find((one) => one.n === n);
  if (!found || found.state === "void") throw new Refused("round");
  return found;
}

function amount(value: unknown): number {
  if (!Number.isSafeInteger(value) || (value as number) < 1 || (value as number) > LIMITS.cents) throw new Refused("cents");
  return value as number;
}

/** Who pays: a person or, with `pot`, the open pot, noted under whoever keeps it. */
function payerOf(tab: Tab, body: Body): { payer: number; pot?: true } {
  if (body.pot !== true) return { payer: person(tab, body.payer).id };
  if (!tab.pot || !potOpen(tab)) throw new Refused("pot-closed");
  return { payer: tab.pot.keeper, pot: true };
}

/** Closing the pot settles it: what it paid and what was put in stay as they are after that. */
function potStays(tab: Tab, touched?: { pot?: boolean; bill?: number }): void {
  if (!touched || potOpen(tab)) return;
  if (touched.pot || tab.bills?.find(({ id }) => id === touched.bill)?.pot) throw new Refused("pot-closed");
}

/** Two phones noting the same round or bill at once: the first stays, unless both say the same. `was` is what the second saw. */
function firstStays(tab: Tab, one: { payer: number | null; pot?: boolean; cents: number | null; lines?: Line[] }, body: Body, said: { payer: number; pot?: true }, rounds: Round[]): void {
  if (body.was === undefined) return;
  if (typeof body.was !== "string" || body.was.length > LIMITS.mark) throw new Refused("was");
  const now = paidMark(one);
  if (body.was === now) return;
  const next = { cents: one.cents, lines: one.lines };
  try {
    charge(tab, next, body, rounds);
  } catch (error) {
    // An order that moved took its price with it: nobody has paid again.
    if (error instanceof Refused && error.message === "order-changed") throw error;
    throw new Refused("paid-already");
  }
  if (paidMark({ ...next, ...said }) !== now) throw new Refused("paid-already");
}

const whole = (value: unknown, least: number, most: number) => Number.isSafeInteger(value) && (value as number) >= least && (value as number) <= most;

/** One line of the bar's prices. What it was ordered as, if anything, has to be among `ordered`. */
function lineOf(tab: Tab, given: unknown, ordered: Map<unknown, string | undefined>): Line {
  const { name, n, cents, who, of } = (given ?? {}) as Record<string, unknown>;
  const text = clean(name, LIMITS.line);
  if (!text || !whole(n, 1, LIMITS.units) || (cents !== null && !whole(cents, 0, LIMITS.cents))) throw new Refused("lines");
  if (!who || typeof who !== "object" || (of !== undefined && !ordered.has(of))) throw new Refused("lines");
  const had = tab.people.filter(({ id }) => Object.hasOwn(who, id)).map(({ id }) => [id, (who as Record<string, unknown>)[id]] as const);
  if (!had.length || had.length !== Object.keys(who).length || had.some(([, units]) => !whole(units, 1, LIMITS.units))) throw new Refused("lines");
  const drink = ordered.get(of);
  return { name: text, n: n as number, cents: cents as number | null, who: Object.fromEntries(had) as Record<string, number>, ...(drink ? { of: of as string, d: drink } : {}) };
}

/**
 * What the bar charged for `rounds`, noted in `held`: a total, the price of each thing or both. A
 * body that says nothing of `lines` leaves them, and `null` takes them away. `seen` marks the orders
 * they were noted for, and a total they do not add up to is shared out only with `spread`.
 */
function charge(tab: Tab, held: { cents: number | null; lines?: Line[]; moved?: boolean }, body: Body, rounds: Round[]): void {
  const cents = body.cents === null || body.cents === undefined ? null : amount(body.cents);
  let lines = held.lines;
  if (body.lines === null) lines = undefined;
  else if (body.lines !== undefined) {
    if (!Array.isArray(body.lines) || !body.lines.length || body.lines.length > LIMITS.lines) throw new Refused("lines");
    const others = [...tab.rounds, ...(tab.bills ?? [])].reduce((sum, one) => sum + (one.lines?.length ?? 0), 0) - (held.lines?.length ?? 0);
    if (others + body.lines.length > LIMITS.allLines) throw new Refused("too-many-lines");
    if (body.seen !== orderMark(rounds)) throw new Refused("order-changed");
    const ordered = new Map(linesOf(tab, rounds).map(({ of, d }) => [of, d]));
    lines = body.lines.map((line) => lineOf(tab, line, ordered));
  }
  if (lines) {
    const { off, total } = lineShares(tab, lines, cents);
    const asItWas = body.lines === undefined && cents === held.cents;
    if (off !== 0 && body.spread !== true && !asItWas) throw new Refused("lines-total");
    if (total > LIMITS.cents) throw new Refused("cents");
  }
  held.cents = cents;
  if (body.lines === undefined) return;
  delete held.moved;
  if (lines) held.lines = lines;
  else delete held.lines;
}

/** Keeps the bar's prices in step with an order that changes after they were noted, and marks them to be looked at. */
function follow(tab: Tab, one: Round, id: number, before: Pick | undefined, after: Pick | undefined): void {
  const held = one.bill === undefined ? one : tab.bills?.find((bill) => bill.id === one.bill);
  if (!held?.lines || !moveOrder(held.lines, id, before, after)) return;
  if (held.lines.length) held.moved = true;
  else {
    delete held.lines;
    delete held.moved;
  }
}

function pickOf(body: Body): Pick {
  if (body.d === PASS) return { d: PASS };
  const text = clean(body.t, LIMITS.drink);
  const drink = typeof body.d === "string" ? DRINK.get(body.d) : undefined;
  if (drink) return { d: drink.id, ...(drink.told ? { t: drink.one } : drink.kinds && text ? { t: text } : {}) };
  if (body.d !== OTHER) throw new Refused("drink");
  if (!text) throw new Refused("drink");
  return { d: OTHER, t: text, as: COUNTS_AS.includes(body.as as string) ? (body.as as string) : COUNTS_AS[0] };
}

const ACTIONS: Record<string, (tab: Tab, body: Body, me: Person) => void> = {
  /** `after` is the last round the phone knew: two people calling at once open one round. */
  call(tab, body, me) {
    const last = tab.rounds.at(-1);
    if ((last?.n ?? 0) !== body.after || last?.state === "open") return;
    if (tab.rounds.length >= LIMITS.rounds) throw new Refused("rounds");
    tab.rounds.push({ n: (last?.n ?? 0) + 1, by: me.id, state: "open", payer: null, cents: null, picks: {} });
  },
  /** A pick for a round already closed is taken and marked late, never lost. */
  pick(tab, body) {
    const one = round(tab, body.round);
    potStays(tab, one);
    const who = person(tab, body.person);
    const pick = pickOf(body);
    const late = one.state === "closed" && one.payer === null && !one.served && one.bill === undefined && pick.d !== PASS;
    follow(tab, one, who.id, one.picks[who.id], pick);
    one.picks[who.id] = late ? { ...pick, late } : pick;
    if (one.state === "open") who.gone = false;
  },
  /** The usual for everybody still to answer, in one go. Whoever has answered keeps what they said. */
  same(tab, body) {
    const one = round(tab, body.round);
    if (one.state !== "open") return;
    for (const { id, gone } of tab.people) {
      const pick = gone || one.picks[id] ? null : usual(tab, id, one.n);
      if (pick) one.picks[id] = pick;
    }
  },
  /** The first to close it is the one at the bar. */
  close(tab, body, me) {
    const one = round(tab, body.round);
    if (one.state === "closed") return;
    one.state = "closed";
    one.closer = me.id;
  },
  /** The round is on the table and its bill comes at the end, like the ones after it. */
  serve(tab, body) {
    const one = round(tab, body.round);
    // Somebody noted who paid it, or a bill, a moment before.
    if (one.payer !== null || one.bill !== undefined) return;
    one.state = "closed";
    one.served = true;
    tab.atEnd = true;
  },
  void(tab, body) {
    const one = round(tab, body.round);
    potStays(tab, one);
    if (one.bill !== undefined) for (const [id, pick] of Object.entries(one.picks)) follow(tab, one, Number(id), pick, undefined);
    one.state = "void";
  },
  /** Also corrects a round paid before. With no `cents` and no `lines` it stays on the approximate prices. */
  pay(tab, body) {
    const one = round(tab, body.round);
    if (one.bill !== undefined) throw new Refused("billed");
    potStays(tab, one);
    const { payer, pot } = payerOf(tab, body);
    firstStays(tab, one, body, { payer, pot }, [one]);
    charge(tab, one, body, [one]);
    // Paying the round just served, and not an old one put right, is paying as they go.
    if (one.payer === null && one === tab.rounds.at(-1)) tab.atEnd = false;
    one.payer = payer;
    if (pot) one.pot = true;
    else delete one.pot;
    one.state = "closed";
  },
  /**
   * One bill for the unpaid rounds numbered in `rounds` or, without it, for all of them; the ones
   * after it wait for the next. With `bill` it corrects that one, whose rounds stay the same.
   */
  bill(tab, body) {
    const old = body.bill === undefined ? undefined : tab.bills?.find(({ id }) => id === body.bill);
    if (body.bill !== undefined && !old) throw new Refused("no-bill");
    potStays(tab, old);
    const { payer, pot } = payerOf(tab, body);
    if (old) firstStays(tab, old, body, { payer, pot }, roundsOf(tab, old));
    const bill: Bill = { id: old?.id ?? tab.next, payer, cents: old?.cents ?? null, ...(pot ? { pot } : {}), ...(old?.lines ? { lines: old.lines } : {}), ...(old?.moved ? { moved: true } : {}) };
    const rounds = old ? roundsOf(tab, old) : tab.rounds.filter((one) => owing(one) && (body.rounds === undefined || (Array.isArray(body.rounds) && body.rounds.includes(one.n))));
    if (!old && !rounds.length) throw new Refused("no-rounds");
    // One of them was paid, or put in another bill, a moment before.
    if (!old && body.rounds !== undefined && new Set(body.rounds as unknown[]).size !== rounds.length) throw new Refused("order-changed");
    if (!old && (tab.bills?.length ?? 0) >= LIMITS.bills) throw new Refused("bills");
    charge(tab, bill, body, rounds);
    if (bill.cents === null && !bill.lines) throw new Refused("cents");
    if (old) tab.bills = tab.bills?.map((one) => (one === old ? bill : one));
    else {
      tab.bills = [...(tab.bills ?? []), bill];
      tab.next++;
      for (const one of rounds) one.bill = bill.id;
    }
  },
  unbill(tab, body) {
    potStays(tab, tab.bills?.find((bill) => bill.id === body.bill));
    tab.bills = tab.bills?.filter((bill) => bill.id !== body.bill);
    for (const one of tab.rounds) if (one.bill === body.bill) delete one.bill;
  },
  /** Each of `people` puts `cents` in, and whoever notes the first keeps it all. `after` is how many had been noted: two phones noting the same note it once. */
  put(tab, body, me) {
    if (tab.pot && !potOpen(tab)) throw new Refused("pot-closed");
    if ((tab.pot?.puts.length ?? 0) !== body.after) throw new Refused("pot-changed");
    const cents = amount(body.cents);
    if (!Array.isArray(body.people) || !body.people.length || body.people.length > LIMITS.people) throw new Refused("people");
    const people = [...new Set(body.people)].map((id) => person(tab, id).id);
    const pot = tab.pot ?? { keeper: me.id, puts: [] };
    if (pot.puts.length + people.length > LIMITS.puts) throw new Refused("puts");
    pot.puts.push(...people.map((id) => ({ id: tab.next++, person: id, cents })));
    tab.pot = pot;
  },
  /** Taking back the last one of a pot that has paid nothing leaves the table without a pot. */
  unput(tab, body) {
    if (!tab.pot || !tab.pot.puts.some(({ id }) => id === body.put)) return;
    potStays(tab, { pot: true });
    tab.pot.puts = tab.pot.puts.filter(({ id }) => id !== body.put);
    if (!tab.pot.puts.length && !tab.rounds.some((one) => one.pot) && !tab.bills?.some((bill) => bill.pot)) delete tab.pot;
  },
  /** What is left becomes ordinary debts, for good. */
  share(tab) {
    if (tab.pot) tab.pot.closed = true;
  },
  add(tab, body) {
    addPerson(tab, body.name);
  },
  gone(tab, body) {
    person(tab, body.person).gone = body.gone === true;
  },
  /** Only a debt that is still there is paid, so two people noting the same payment note it once. */
  settle(tab, body) {
    const from = person(tab, body.from).id;
    const to = person(tab, body.to).id;
    const cents = amount(body.cents);
    if (!settle(tab).some((debt) => debt.from === from && debt.to === to && debt.cents === cents)) return;
    if (tab.payments.length >= LIMITS.payments) throw new Refused("payments");
    tab.payments.push({ id: tab.next++, from, to, cents });
  },
  unsettle(tab, body) {
    tab.payments = tab.payments.filter((payment) => payment.id !== body.payment);
  },
  /** An empty name goes back to "La mesa de…". */
  name(tab, body) {
    const name = clean(body.name, LIMITS.tab);
    if (name) tab.name = name;
    else delete tab.name;
  },
  /** Holds for every round of the table, those already paid included. */
  split(tab, body) {
    if (typeof body.byDrink !== "boolean") throw new Refused("split");
    tab.byDrink = body.byDrink;
  },
  prices(tab, body) {
    const given = body.prices;
    if (!given || typeof given !== "object") throw new Refused("prices");
    for (const [id, cents] of Object.entries(given)) {
      if (!DRINK.has(id)) throw new Refused("prices");
      tab.prices[id] = amount(cents);
    }
  },
};

/** Applies one action to the state. An action id seen before changes nothing. */
export function act(tab: Tab, body: Body, me: Person): void {
  const { id, type } = body;
  if (typeof id !== "string" || !/^[\w-]{8,40}$/.test(id)) throw new Refused("id");
  if (typeof type !== "string" || !Object.hasOwn(ACTIONS, type)) throw new Refused("type");
  if (tab.done.includes(id)) return;
  ACTIONS[type](tab, body, me);
  tab.done = [...tab.done, id].slice(-REMEMBERED);
}
