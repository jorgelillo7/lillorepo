// The rules of a table: each action takes its state and changes it, or refuses with a reason.
// Pure, so two actions at once are settled by applying them one after the other.

import { COUNTS_AS, DRINK, OTHER, PASS } from "../web/drinks.js";
import { settle } from "../web/money.js";
import type { Person, Pick, Round, Tab } from "./types.ts";

export const LIMITS = { name: 20, drink: 32, people: 30, rounds: 60, payments: 200, cents: 200_000, seats: 6 };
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

function pickOf(body: Body): Pick {
  if (body.d === PASS) return { d: PASS };
  const text = clean(body.t, LIMITS.drink);
  const drink = typeof body.d === "string" ? DRINK.get(body.d) : undefined;
  if (drink) return { d: drink.id, ...(drink.kinds && text ? { t: text } : {}) };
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
    const who = person(tab, body.person);
    const pick = pickOf(body);
    const late = one.state === "closed" && one.payer === null && pick.d !== PASS;
    one.picks[who.id] = late ? { ...pick, late } : pick;
    if (one.state === "open") who.gone = false;
  },
  close(tab, body) {
    const one = round(tab, body.round);
    one.state = "closed";
  },
  void(tab, body) {
    round(tab, body.round).state = "void";
  },
  /** Also corrects a round paid before. No `cents` leaves it on the approximate prices. */
  pay(tab, body) {
    const one = round(tab, body.round);
    one.payer = person(tab, body.payer).id;
    one.cents = body.cents === null || body.cents === undefined ? null : amount(body.cents);
    one.state = "closed";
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
