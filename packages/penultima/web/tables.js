// The tables this browser has sat at, for the start page. The link is all it takes to come back.

import { accounts } from "./money.js";

const DAY = 24 * 60 * 60 * 1000;
/** A table is deleted 30 days after its last change, so one not seen for longer is left out. */
const KEPT = 30 * DAY;
const MOST = 12;

/**
 * @typedef {{ token: string, host: string, since?: number, seen?: number, people?: number,
 *   balance?: number, open?: boolean }} Kept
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
    since: before?.since ?? now,
    seen: now,
    people: state.people.filter((/** @type {{ gone: boolean }} */ person) => !person.gone).length,
    balance: accounts(state).get(state.me)?.balance ?? 0,
    open: state.rounds.at(-1)?.state === "open",
  };
}

/** The list with this table first, without the ones long gone. */
export function keep(/** @type {Kept[]} */ list, /** @type {Kept} */ table) {
  const others = list.filter(({ token, seen }) => token !== table.token && (seen === undefined || (table.seen ?? 0) - seen < KEPT));
  return [table, ...others].slice(0, MOST);
}

/** "Hoy", "Ayer" or the date, by the calendar and not by hours. */
export function dayOf(/** @type {number} */ since, /** @type {number} */ now) {
  const midnight = (/** @type {number} */ time) => new Date(time).setHours(0, 0, 0, 0);
  const days = Math.round((midnight(now) - midnight(since)) / DAY);
  if (days <= 0) return "Hoy";
  if (days === 1) return "Ayer";
  return new Intl.DateTimeFormat("es-ES", { weekday: "short", day: "numeric", month: "short" }).format(since);
}
