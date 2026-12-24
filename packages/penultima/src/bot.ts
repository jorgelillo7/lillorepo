// The owner asks the bot and it answers with counts. Telegram calls the Worker for each message;
// whoever else writes to the bot gets no answer.

import { figures, line, report, tables, type Figures } from "./daily.ts";
import type { Env } from "./types.ts";

const HOUR = 60 * 60;
/** When the bot is connected, as written in `wrangler.toml`. */
export const HOURLY = "30 * * * *";
const COMMANDS = [
  { command: "ahora", description: "Mesas en uso en la última hora" },
  { command: "hoy", description: "Las últimas 24 horas" },
  { command: "semana", description: "Los últimos 7 días, uno a uno" },
];

/** What Telegram sends back with every message, so nobody else can speak for it. */
async function password(token: string): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(`webhook ${token}`));
  return [...new Uint8Array(digest)].map((byte) => byte.toString(16).padStart(2, "0")).join("");
}

const WEEK = ["dom", "lun", "mar", "mié", "jue", "vie", "sáb"];
const weekday = (day: string) => `${WEEK[new Date(day).getUTCDay()]} ${Number(day.slice(8))}`;

async function reply(env: Env, command: string, now: number, cap: number): Promise<string> {
  if (command === "/ahora") {
    const busy = (await tables(env)).filter((row) => row.touched_at > now - HOUR);
    const { used, phones } = figures(busy, now);
    const open = busy.filter((row) => row.open).length;
    return `🍻 La penúltima, última hora\n${used} en uso, ${phones} ${phones === 1 ? "móvil" : "móviles"}, ${open} con una ronda abierta`;
  }
  if (command === "/hoy") return report(await tables(env), now, cap);
  if (command === "/semana") {
    const { results } = await env.DB.prepare("SELECT * FROM days ORDER BY day DESC LIMIT 7").all<Figures & { day: string }>();
    const today = `Últimas 24 horas: ${line(figures(await tables(env), now))}`;
    return ["🍻 La penúltima, día a día (de 9:00 a 9:00 UTC)", ...results.reverse().map((one) => `${weekday(one.day)}: ${line(one)}`), today].join("\n");
  }
  return COMMANDS.map(({ command, description }) => `/${command}: ${description}`).join("\n");
}

/** Answers a message from Telegram, or null when it is not Telegram who asks. */
export async function talk(request: Request, env: Env, now: number, cap: number): Promise<Response | null> {
  if (!env.TELEGRAM_TOKEN || !env.TELEGRAM_CHAT) return null;
  if (request.headers.get("X-Telegram-Bot-Api-Secret-Token") !== (await password(env.TELEGRAM_TOKEN))) return null;
  const update = (await request.json().catch(() => null)) as { message?: { text?: string; chat?: { id?: number } } } | null;
  const { chat, text } = update?.message ?? {};
  // Anything but a 200 would make Telegram send the same message again.
  if (String(chat?.id) !== env.TELEGRAM_CHAT || typeof text !== "string") return new Response(null);
  const command = text.trim().split(/[\s@]/)[0].toLowerCase();
  const answer = await reply(env, command, now, cap).catch((error) => {
    console.warn("bot not answered", error instanceof Error ? error.message : "");
    return "No he podido mirarlo. Prueba otra vez en un rato.";
  });
  // Telegram takes the answer to its call as the message to send.
  return Response.json({ method: "sendMessage", chat_id: env.TELEGRAM_CHAT, text: answer });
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
