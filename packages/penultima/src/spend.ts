// What the account has spent of Cloudflare's free plan, and a warning before it runs out. The
// limits are the account's, so the figures are too: every Worker, object and database in it.

import { DAY, telegram, weekday } from "./daily.ts";
import type { Env } from "./types.ts";

/** The part of a day's allowance at which the owner is warned. */
export const WARN_AT = 0.7;
/** How long Cloudflare has to answer, in ms: Telegram is waiting for the bot. */
const PATIENCE = 8000;

/** What the free plan gives each day, from 00:00 UTC. */
const LIMITS = {
  requests: { name: "Peticiones", most: 100_000 },
  live: { name: "Avisos en directo", most: 100_000 },
  awake: { name: "Conexión encendida", most: 13_000 },
  read: { name: "Lecturas", most: 5_000_000 },
  written: { name: "Escrituras", most: 100_000 },
};
type Measure = keyof typeof LIMITS;
/** A measure Cloudflare has nothing of that day is null, which is not the same as zero. */
type Spent = Record<Measure, number | null>;
const MEASURES = Object.keys(LIMITS) as Measure[];

const QUERY = `query Spend($account: string!, $from: Date!, $to: Date!) {
  viewer { accounts(filter: { accountTag: $account }) {
    workers: workersInvocationsAdaptive(limit: 1000, filter: { date_geq: $from, date_leq: $to }) { sum { requests } dimensions { date } }
    calls: durableObjectsInvocationsAdaptiveGroups(limit: 1000, filter: { date_geq: $from, date_leq: $to }) { sum { requests } dimensions { date } }
    time: durableObjectsPeriodicGroups(limit: 1000, filter: { date_geq: $from, date_leq: $to }) { sum { duration } dimensions { date } }
    rows: d1AnalyticsAdaptiveGroups(limit: 1000, filter: { date_geq: $from, date_leq: $to }) { sum { rowsRead rowsWritten } dimensions { date } }
  } }
}`;
/** Where each measure is in the answer. `awake` comes in GB-s, the unit of its limit. */
const FIELDS: Record<Measure, [group: string, field: string]> = {
  requests: ["workers", "requests"],
  live: ["calls", "requests"],
  awake: ["time", "duration"],
  read: ["rows", "rowsRead"],
  written: ["rows", "rowsWritten"],
};

type Groups = Record<string, { sum: Record<string, number>; dimensions: { date: string } }[]>;
const day = (time: number) => new Date(time * 1000).toISOString().slice(0, 10);

/** What was spent each day, in UTC: today last, after `before` more. */
async function spent(env: Env, now: number, before: number): Promise<[string, Spent][]> {
  const days = Array.from({ length: before + 1 }, (_, i) => day(now - (before - i) * DAY));
  const answer = await fetch("https://api.cloudflare.com/client/v4/graphql", {
    method: "POST",
    headers: { Authorization: `Bearer ${env.CF_ANALYTICS_TOKEN}`, "Content-Type": "application/json" },
    body: JSON.stringify({ query: QUERY, variables: { account: env.CF_ACCOUNT, from: days[0], to: days[before] } }),
    signal: AbortSignal.timeout(PATIENCE),
  });
  if (!answer.ok) throw new Error(`analytics refused ${answer.status}`);
  const { data, errors } = (await answer.json()) as { data?: { viewer?: { accounts?: Groups[] } }; errors?: { message: string }[] | null };
  const groups = data?.viewer?.accounts?.[0];
  if (errors?.length || !groups) throw new Error(`analytics: ${errors?.[0]?.message ?? "no account"}`);
  const total = (date: string, [group, field]: [string, string]) => {
    const found = groups[group].filter(({ dimensions }) => dimensions.date === date);
    return found.length ? found.reduce((sum, one) => sum + one.sum[field], 0) : null;
  };
  return days.map((date) => [date, Object.fromEntries(MEASURES.map((measure) => [measure, total(date, FIELDS[measure])])) as Spent]);
}

/** As the phone shows it: "–" for no data, "<1" for a little that would read as nothing. */
function number(n: number | null): string {
  if (n === null) return "–";
  return n > 0 && n < 1 ? "<1" : Math.floor(n).toLocaleString("es-ES", { useGrouping: "always" } as Intl.NumberFormatOptions);
}
const share = (measure: Measure, n: number) => `${number((100 * n) / LIMITS[measure].most)} %`;
const html = (text: string) => text.replaceAll("<", "&lt;");

/** Today against each limit and the week day by day, in Telegram's HTML. */
export async function spend(env: Env, now: number): Promise<string> {
  if (!env.CF_ANALYTICS_TOKEN || !env.CF_ACCOUNT) return "💶 Falta la clave de Cloudflare para mirar el gasto.";
  const days = await spent(env, now, 6);
  const today = days[days.length - 1][1];
  const from = new Date(new Date(now * 1000).setUTCHours(0, 0)).toLocaleTimeString("es-ES", { hour: "numeric", minute: "2-digit", timeZone: "Europe/Madrid" });
  const lines = MEASURES.map((measure) => {
    const { name, most } = LIMITS[measure];
    const n = today[measure];
    if (n === null) return `⚪ ${name}: –`;
    return `${n >= WARN_AT * most ? "⚠️" : "🟢"} ${name}: <b>${html(number(n))}</b> · ${html(share(measure, n))}`;
  });
  const row = (name: string, requests: string, awake: string) => name.padEnd(6) + requests.padStart(12) + awake.padStart(10);
  const week = [row("", "peticiones", "conexión"), ...days.map(([date, one]) => row(weekday(date), number(one.requests), number(one.awake)))];
  return `💶 <b>Gasto gratis de hoy</b> · desde ${from.startsWith("1:") ? "la" : "las"} ${from}\n\n${lines.join("\n")}\n\n<pre>${html(week.join("\n"))}</pre>\n<i>Es de toda la cuenta; «–» es que no hay dato. Cloudflare tarda unos minutos en contarlo, y si se acaba, se para: no cobra.</i>`;
}

/** Warns the owner when today's spending passes `WARN_AT` of a limit, once a day for each. */
export async function watch(env: Env, now: number): Promise<void> {
  if (!env.CF_ANALYTICS_TOKEN || !env.CF_ACCOUNT) return;
  try {
    const [[date, today]] = await spent(env, now, 0);
    for (const measure of MEASURES) {
      const n = today[measure];
      if (n === null || n < WARN_AT * LIMITS[measure].most) continue;
      const { meta } = await env.DB.prepare("INSERT OR IGNORE INTO warned (day, measure) VALUES (?, ?)").bind(date, measure).run();
      if (!meta.changes) continue;
      await telegram(env, `⚠️ <b>Cloudflare, al ${share(measure, n)}</b>\n\n${LIMITS[measure].name}: ${number(n)} de ${number(LIMITS[measure].most)} hoy. Si se acaba, parte de La penúltima se para hasta mañana, pero no cobra. Mira /gasto`);
    }
  } catch (error) {
    console.warn("spend not read", error instanceof Error ? error.message : "");
  }
}
