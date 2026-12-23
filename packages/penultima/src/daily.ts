// Once a day: tables past their time are deleted, and the owner gets the day's figures on
// Telegram. Only counts leave the site: no names, no drinks, no amounts.

import type { Env } from "./types.ts";

const DAY = 24 * 60 * 60;
/** The latest so many tables are counted: reading more would not fit in the free plan's 10 ms. */
const MOST = 500;

/** What the count needs of a table: its times, its rounds and the hashes of its browsers. */
export interface Row {
  created_at: number;
  touched_at: number;
  rounds: number;
  seats: string;
}

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;
const decimal = (n: number) => n.toLocaleString("es-ES", { maximumFractionDigits: 1 });

/** The day's message, or null when nobody used the page and it is no day to say so. */
export function report(rows: Row[], now: number): string | null {
  const phones = (list: Row[]) => {
    const tables = new Map<string, number>();
    for (const { seats } of list) for (const seat of JSON.parse(seats) as string[]) tables.set(seat, (tables.get(seat) ?? 0) + 1);
    return tables;
  };
  const used = rows.filter((row) => row.touched_at > now - DAY);
  const monday = new Date(now * 1000).getUTCDay() === 1;
  if (!used.length && !monday) return null;
  const opened = rows.filter((row) => row.created_at > now - DAY).length;
  const each = [...phones(rows).values()];
  const average = each.length ? each.reduce((a, b) => a + b, 0) / each.length : 0;
  return [
    "🍻 La penúltima, últimas 24 horas",
    `${plural(opened, "mesa nueva", "mesas nuevas")}, ${plural(used.length, "en uso", "en uso")}`,
    `${plural(phones(used).size, "móvil", "móviles")}, ${plural(used.reduce((sum, { rounds }) => sum + rounds, 0), "ronda", "rondas")}`,
    `Mesas por móvil: ${decimal(average)} de media, ${each.length ? Math.max(...each) : 0} el que más`,
    `Guardadas: ${rows.length}${rows.length === MOST ? " o más" : ""}`,
  ].join("\n");
}

/** Sends the owner a message; without a bot set up it does nothing. */
export async function telegram(env: Env, text: string): Promise<void> {
  if (!env.TELEGRAM_TOKEN || !env.TELEGRAM_CHAT) return;
  try {
    const answer = await fetch(`https://api.telegram.org/bot${env.TELEGRAM_TOKEN}/sendMessage`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ chat_id: env.TELEGRAM_CHAT, text }),
    });
    if (!answer.ok) console.warn("telegram refused", answer.status);
  } catch {
    // The error would carry the address, and the address carries the token.
    console.warn("telegram not reached");
  }
}

export async function daily(env: Env, now: number): Promise<void> {
  await env.DB.prepare("DELETE FROM tabs WHERE expires_at <= ?").bind(now).run();
  const { results } = await env.DB.prepare(
    "SELECT created_at, touched_at, json_array_length(doc, '$.rounds') AS rounds, " +
      "(SELECT json_group_array(seat.value) FROM json_each(doc, '$.people') AS person, json_each(person.value, '$.seats') AS seat) AS seats " +
      "FROM tabs ORDER BY created_at DESC LIMIT ?",
  )
    .bind(MOST)
    .all<Row>();
  const text = report(results, now);
  if (text) await telegram(env, text);
}
