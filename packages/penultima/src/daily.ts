// Once a day: tables past their time are deleted, and the owner gets the day's figures on
// Telegram. Only counts are kept and leave the site: no names, no drinks, no amounts.

import type { Env } from "./types.ts";

export const DAY = 24 * 60 * 60;
/** The latest so many tables are counted: reading more would not fit in the free plan's 10 ms. */
const MOST = 500;
/** A phone at more tables than this is somebody playing with the page, not a group of friends. */
const ODD = 10;

/** What the count needs of a table: its times, its rounds and the hashes of its browsers. */
export interface Row {
  created_at: number;
  touched_at: number;
  rounds: number;
  /** Whether its last round still takes orders: 1 or 0. */
  open: number;
  seats: string;
}

export interface Figures {
  opened: number;
  used: number;
  phones: number;
  /** All the rounds of the tables in use, whatever day they were called: a round keeps no time. */
  rounds: number;
}

const WEEK = ["dom", "lun", "mar", "mié", "jue", "vie", "sáb"];
/** "jue 31", from a date in UTC. */
export const weekday = (day: string) => `${WEEK[new Date(day).getUTCDay()]} ${Number(day.slice(8))}`;
export const count = (n: number, one: string, many: string) => `<b>${n}</b> ${n === 1 ? one : many}`;

/** How many tables each phone has. */
function phones(rows: Row[]): Map<string, number> {
  const tables = new Map<string, number>();
  for (const { seats } of rows) for (const seat of JSON.parse(seats) as string[]) tables.set(seat, (tables.get(seat) ?? 0) + 1);
  return tables;
}

/** The 24 hours before `now`. */
export function figures(rows: Row[], now: number): Figures {
  const used = rows.filter((row) => row.touched_at > now - DAY);
  return {
    opened: rows.filter((row) => row.created_at > now - DAY).length,
    used: used.length,
    phones: phones(used).size,
    rounds: used.reduce((sum, { rounds }) => sum + rounds, 0),
  };
}

/** How many tables were opened in 24 hours and how many more fit. */
export function room(opened: number, cap: number): string {
  const left = cap - opened;
  return `${count(opened, "mesa nueva", "mesas nuevas")} · ${left > 0 ? `${left === 1 ? "cabe" : "caben"} <b>${left}</b> más` : "no caben más"}`;
}

/** The last 24 hours, in Telegram's HTML: only our own words and numbers go in it. `cap` is how many new tables fit in them. */
export function report(rows: Row[], now: number, cap: number): string {
  const day = figures(rows, now);
  const each = [...phones(rows).values()];
  const most = Math.max(0, ...each);
  const kept = `Guardadas: ${rows.length}${rows.length === MOST ? " o más" : ""}`;
  return [
    "📅 <b>La penúltima</b> · últimas 24 horas",
    "",
    `🆕 ${room(day.opened, cap)}`,
    `🪑 ${count(day.used, "mesa en uso", "mesas en uso")}`,
    `📱 ${count(day.phones, "móvil", "móviles")}`,
    `🍻 ${count(day.rounds, "ronda", "rondas")}`,
    "",
    most > ODD ? `⚠️ <i>${kept}. Un móvil está en <b>${most}</b> mesas: no es normal.</i>` : `<i>${kept}</i>`,
  ].join("\n");
}

/** The latest tables, as counts. */
export async function tables(env: Env): Promise<Row[]> {
  const { results } = await env.DB.prepare(
    "SELECT created_at, touched_at, json_array_length(doc, '$.rounds') AS rounds, " +
      "COALESCE(json_extract(doc, '$.rounds[#-1].state') = 'open', 0) AS open, " +
      "(SELECT json_group_array(seat.value) FROM json_each(doc, '$.people') AS person, json_each(person.value, '$.seats') AS seat) AS seats " +
      "FROM tabs ORDER BY created_at DESC LIMIT ?",
  )
    .bind(MOST)
    .all<Row>();
  return results;
}

/** Sends the owner a message; without a bot set up it does nothing. */
export async function telegram(env: Env, text: string): Promise<void> {
  if (!env.TELEGRAM_TOKEN || !env.TELEGRAM_CHAT) return;
  try {
    const answer = await fetch(`https://api.telegram.org/bot${env.TELEGRAM_TOKEN}/sendMessage`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ chat_id: env.TELEGRAM_CHAT, text, parse_mode: "HTML" }),
    });
    if (!answer.ok) console.warn("telegram refused", answer.status);
  } catch {
    // The error would carry the address, and the address carries the token.
    console.warn("telegram not reached");
  }
}

/** Deletes what is past its time, keeps the day's figures and sends them, unless nobody used the page and it is no Monday. */
export async function daily(env: Env, now: number, cap: number): Promise<void> {
  await env.DB.prepare("DELETE FROM tabs WHERE expires_at <= ?").bind(now).run();
  const rows = await tables(env);
  const { opened, used, phones, rounds } = figures(rows, now);
  const began = new Date((now - DAY) * 1000).toISOString().slice(0, 10);
  try {
    await env.DB.prepare("INSERT OR REPLACE INTO days (day, opened, used, phones, rounds) VALUES (?, ?, ?, ?, ?)").bind(began, opened, used, phones, rounds).run();
  } catch (error) {
    // The message still goes out: only this day's line in the week is lost.
    console.warn("day not kept", error instanceof Error ? error.message : "");
  }
  if (used || new Date(now * 1000).getUTCDay() === 1) await telegram(env, report(rows, now, cap));
}
