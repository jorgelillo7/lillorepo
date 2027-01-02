// The owner asks the bot and it answers with counts. Telegram calls the Worker for each message;
// whoever else writes to the bot gets no answer.

import { DAY, count, figures, report, room, tables, weekday, type Figures } from "./daily.ts";
import { spend } from "./spend.ts";
import type { Env } from "./types.ts";

const HOUR = 60 * 60;
/** When the bot is connected, as written in `wrangler.toml`. */
export const HOURLY = "30 * * * *";
const COMMANDS = [
  { command: "ahora", description: "Mesas en uso en la última hora" },
  { command: "hoy", description: "Las últimas 24 horas" },
  { command: "semana", description: "Los últimos 7 días, uno a uno" },
  { command: "gasto", description: "Lo gastado hoy del plan gratis de Cloudflare" },
  { command: "help", description: "Qué sé hacer" },
];
/** The buttons that stay under the text box; a tap arrives as a message with the label. */
const BUTTONS: Record<string, string> = { "⚡ Ahora": "/ahora", "📅 Hoy": "/hoy", "🗓️ Semana": "/semana", "💶 Gasto": "/gasto" };
const KEYS = Object.keys(BUTTONS).map((text) => ({ text, style: "primary" }));
const KEYBOARD = {
  keyboard: [KEYS.slice(0, 2), KEYS.slice(2)],
  is_persistent: true,
  resize_keyboard: true,
  input_field_placeholder: "¿Qué miramos?",
};

/** What Telegram sends back with every message, so nobody else can speak for it. */
async function password(token: string): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(`webhook ${token}`));
  return [...new Uint8Array(digest)].map((byte) => byte.toString(16).padStart(2, "0")).join("");
}

/** Compared to the end whatever it finds, so the time it takes says nothing. */
function same(given: string, right: string): boolean {
  let different = given.length ^ right.length;
  for (let i = 0; i < right.length; i++) different |= right.charCodeAt(i) ^ given.charCodeAt(i);
  return different === 0;
}

/** One line per day, in columns that fit a phone. */
function table(days: [string, Figures][]): string {
  const lines = [["", "nuevas", "en uso", "rondas"], ...days.map(([name, { opened, used, rounds }]) => [name, opened, used, rounds].map(String))];
  return lines.map(([name, ...cells]) => name.padEnd(6) + cells.map((cell) => cell.padStart(8)).join("")).join("\n");
}

async function reply(env: Env, command: string, now: number, cap: number): Promise<string> {
  if (command === "/ahora") {
    const all = await tables(env);
    const busy = all.filter((row) => row.touched_at > now - HOUR);
    const today = `\n\n🆕 Hoy: ${room(all.filter((row) => row.created_at > now - DAY).length, cap)}`;
    if (!busy.length) return `⚡ <b>Ahora mismo</b>\n\nNadie en la última hora. 😴${today}`;
    const { used, phones } = figures(busy, now);
    const open = busy.filter((row) => row.open).length;
    return `⚡ <b>Ahora mismo</b> · última hora\n\n🪑 ${count(used, "mesa en uso", "mesas en uso")}\n📱 ${count(phones, "móvil", "móviles")}\n🍻 ${count(open, "ronda abierta", "rondas abiertas")}${today}`;
  }
  if (command === "/hoy") return report(await tables(env), now, cap);
  if (command === "/gasto") return spend(env, now);
  if (command === "/semana") {
    const { results } = await env.DB.prepare("SELECT * FROM days ORDER BY day DESC LIMIT 7").all<Figures & { day: string }>();
    const days = results.reverse().map((one): [string, Figures] => [weekday(one.day), one]);
    const rows = table([...days, ["hoy", figures(await tables(env), now)]]);
    const hour = new Date(new Date(now * 1000).setUTCHours(9, 0)).toLocaleTimeString("es-ES", { hour: "numeric", minute: "2-digit", timeZone: "Europe/Madrid" });
    // The short first line leaves room for the icon Telegram draws in the corner.
    return `🗓️ <b>Día a día</b>\n\n<pre>Cada día, de ${hour} a ${hour}\n${rows}</pre>\n<i>«hoy» son las últimas 24 horas.</i>`;
  }
  return `🍻 <b>La penúltima</b>\n\n${COMMANDS.map(({ command, description }) => `/${command} · ${description}`).join("\n")}\n\n<i>Cada mañana te mando el resumen, y te aviso si el día se llena o si el plan gratis va por el 70 %.</i>`;
}

/** Answers a message from Telegram, or null when it is not Telegram who asks. */
export async function talk(request: Request, env: Env, now: number, cap: number): Promise<Response | null> {
  if (!env.TELEGRAM_TOKEN || !env.TELEGRAM_CHAT) return null;
  if (!same(request.headers.get("X-Telegram-Bot-Api-Secret-Token") ?? "", await password(env.TELEGRAM_TOKEN))) return null;
  const update = (await request.json().catch(() => null)) as { message?: { text?: string; chat?: { id?: number } } } | null;
  const { chat, text } = update?.message ?? {};
  // Anything but a 200 would make Telegram send the same message again.
  if (String(chat?.id) !== env.TELEGRAM_CHAT || typeof text !== "string") return new Response(null);
  const command = BUTTONS[text.trim()] ?? text.trim().split(/[\s@]/)[0].toLowerCase();
  const answer = await reply(env, command, now, cap).catch((error) => {
    console.warn("bot not answered", error instanceof Error ? error.message : "");
    return "No he podido mirarlo. Prueba otra vez en un rato.";
  });
  // Telegram takes the answer to its call as the message to send.
  return Response.json({ method: "sendMessage", chat_id: env.TELEGRAM_CHAT, text: answer, parse_mode: "HTML", reply_markup: KEYBOARD });
}

/** Tells Telegram where to call and which commands to offer the owner. Doing it again changes nothing. */
export async function connect(env: Env): Promise<void> {
  if (!env.TELEGRAM_TOKEN || !env.TELEGRAM_CHAT || !env.SITE) return;
  const calls = {
    setWebhook: { url: `${env.SITE}/api/bot`, secret_token: await password(env.TELEGRAM_TOKEN), allowed_updates: ["message"], max_connections: 1 },
    setMyCommands: { commands: COMMANDS, scope: { type: "chat", chat_id: env.TELEGRAM_CHAT } },
  };
  for (const [method, body] of Object.entries(calls)) {
    try {
      const answer = await fetch(`https://api.telegram.org/bot${env.TELEGRAM_TOKEN}/${method}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (!answer.ok) console.warn("telegram refused", method, answer.status);
    } catch {
      // The error would carry the address, and the address carries the token.
      console.warn("telegram not reached", method);
    }
  }
}
