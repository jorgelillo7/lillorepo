// The tables this browser has sat at, for the start page. The link is all it takes to come back.

import { accounts, owing } from "./money.js";

const DAY = 24 * 60 * 60 * 1000;
/** The longest a table is kept after its last change, so one not seen for longer is left out. */
const KEPT = 90 * DAY;
/** Of the settled ones, how many are remembered. One with money pending is never pushed out. */
const MOST = 20;
/** Sat at this lately it is the table of tonight, whatever the calendar says. */
const TONIGHT = 12 * 60 * 60 * 1000;

/**
 * @typedef {{ token: string, host: string, name?: string, since?: number, seen?: number, sat?: number, people?: number,
 *   balance?: number, open?: boolean, owing?: boolean }} Kept
 */

/**
 * What the start page says of a table.
 * @param {string} token
 * @param {any} state the table as the server gives it
 * @param {number} now
 * @param {Kept} [before]
 * @returns {Kept}
 */
export function summary(token, state, now, before) {
  return {
    token,
    host: state.people[0]?.name ?? "",
    ...(state.name ? { name: state.name } : {}),
    since: before?.since ?? now,
    seen: now,
    ...(before?.sat ? { sat: before.sat } : {}),
    people: state.people.filter((/** @type {{ gone: boolean }} */ person) => !person.gone).length,
    balance: accounts(state).get(state.me)?.balance ?? 0,
    open: state.rounds.at(-1)?.state === "open",
    owing: state.rounds.some(owing) || (Boolean(state.pot) && !state.pot.closed),
  };
}

/** The list with this table first, without the ones long gone. */
export function keep(/** @type {Kept[]} */ list, /** @type {Kept} */ table) {
  const others = list.filter(({ token, seen }) => token !== table.token && (seen === undefined || (table.seen ?? 0) - seen < KEPT));
  let settled = 0;
  return [table, ...others].filter((one) => pending(one) || ++settled <= MOST);
}

/** Something is left to do at a table: a round open or to be paid, a pot to share out or money to give or get. */
export const pending = (/** @type {Kept} */ { open, owing, balance = 0 }) => open === true || owing === true || balance !== 0;

/** The ones to show at once, with something pending, of today or of tonight, and the settled ones of other days. */
export function sorted(/** @type {Kept[]} */ list, /** @type {number} */ now) {
  const first = (/** @type {Kept} */ one) => pending(one) || one.since === undefined || dayOf(one.since, now) === "Hoy" || now - (one.sat ?? 0) < TONIGHT;
  return { current: list.filter(first), settled: list.filter((one) => !first(one)) };
}

/** A name's letters as they are seen: an accent or a whole emoji is one. */
const letters = (/** @type {string} */ name) => ("Segmenter" in Intl ? [...new Intl.Segmenter("es").segment(name)].map(({ segment }) => segment) : [...name]);

/**
 * What stands for somebody in a circle, never the same for two people: the first letter, and
 * when others share it, the next one of the name that nobody before them on the list has taken.
 * @param {string} name
 * @param {string[]} names everybody's, this one included
 */
export function initials(name, names) {
  const plain = (/** @type {string} */ letter) => letter.toLocaleUpperCase("es");
  const [first] = letters(name);
  const same = names.filter((other) => plain(letters(other)[0]) === plain(first));
  if (same.length < 2) return plain(first);
  /** @type {string[]} */
  const taken = [];
  for (const other of same) {
    const rest = letters(other).slice(1);
    const free = ["", ...rest].map(plain).find((letter) => (letter.trim() || !rest.length) && !taken.includes(letter));
    const second = free ?? String(taken.length + 1);
    if (other === name) return plain(first) + second.toLocaleLowerCase("es");
    taken.push(second);
  }
  return plain(first);
}

/** What a table is called. */
export const titleOf = (/** @type {string | null | undefined} */ name, /** @type {string} */ host) => name || `La mesa de ${host}`;

/** "Hoy", "Ayer" or the date, by the calendar and not by hours. */
export function dayOf(/** @type {number} */ since, /** @type {number} */ now) {
  const midnight = (/** @type {number} */ time) => new Date(time).setHours(0, 0, 0, 0);
  const days = Math.round((midnight(now) - midnight(since)) / DAY);
  if (days <= 0) return "Hoy";
  if (days === 1) return "Ayer";
  return new Intl.DateTimeFormat("es-ES", { weekday: "short", day: "numeric", month: "short" }).format(since);
}
