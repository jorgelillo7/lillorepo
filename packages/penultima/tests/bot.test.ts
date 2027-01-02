import { readFileSync } from "node:fs";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { HOURLY } from "../src/bot.ts";
import * as entry from "../src/worker.ts";
import { ORIGIN, environment, phone } from "./support.ts";

const worker = entry.default;
const DAY = 24 * 60 * 60;
const sent = vi.fn(async (_address: string, _init: RequestInit) => new Response("{}"));
let world: ReturnType<typeof environment>;
let password: string;

beforeEach(async () => {
  vi.stubGlobal("fetch", sent);
  world = environment();
  Object.assign(world.env, { TELEGRAM_TOKEN: "123:secret", TELEGRAM_CHAT: "42", SITE: ORIGIN });
  await worker.scheduled({ scheduledTime: Date.now(), cron: HOURLY }, world.env);
  password = JSON.parse(sent.mock.calls[0][1].body as string).secret_token;
});
afterEach(() => {
  vi.unstubAllGlobals();
  sent.mockClear();
});

const write = (text: string | undefined, chat = 42, secret = password) =>
  worker.fetch(
    new Request(`${ORIGIN}/api/bot`, { method: "POST", headers: { "X-Telegram-Bot-Api-Secret-Token": secret }, body: JSON.stringify({ message: { text, chat: { id: chat } } }) }),
    world.env,
    { waitUntil: () => {} },
  );
const ask = async (text: string) => (await (await write(text)).json()) as { method: string; chat_id: string; text: string; reply_markup: { keyboard: { text: string }[][] } };

test("every hour Telegram is told where to call and what the owner can ask, and the token is not the password", () => {
  const [hook, commands] = sent.mock.calls.map(([address, init]) => ({ address, body: JSON.parse(init.body as string) }));
  expect(hook.address).toMatch(/\/setWebhook$/);
  expect(hook.body.url).toBe(`${ORIGIN}/api/bot`);
  expect(password).toMatch(/^[0-9a-f]{64}$/);
  expect(commands.body.scope).toEqual({ type: "chat", chat_id: "42" });
  expect(commands.body.commands.map(({ command }: { command: string }) => command)).toEqual(["ahora", "hoy", "semana", "gasto", "help"]);
  expect(readFileSync(new URL("../wrangler.toml", import.meta.url), "utf8")).toContain(`"${HOURLY}"`);
});

test("the owner asks and is answered with counts, without a name", async () => {
  const ana = phone(world.env);
  const { token } = await (await ana.send("/api/m", { name: "Ana" })).json();
  await ana.act(token, "call", { after: 0 });
  await phone(world.env).send("/api/m", { name: "Luis" });
  world.sqlite.exec("UPDATE tabs SET touched_at = touched_at - 7200 WHERE doc LIKE '%Luis%'");
  expect(await ask("/ahora")).toMatchObject({
    method: "sendMessage",
    chat_id: "42",
    parse_mode: "HTML",
    text: "⚡ <b>Ahora mismo</b> · última hora\n\n🪑 <b>1</b> mesa en uso\n📱 <b>1</b> móvil\n🍻 <b>1</b> ronda abierta\n\n🆕 Hoy: <b>2</b> mesas nuevas · caben <b>98</b> más",
  });
  const today = (await ask("/hoy@la_bot")).text;
  expect(today).toContain("🆕 <b>2</b> mesas nuevas · caben <b>98</b> más\n🪑 <b>2</b> mesas en uso\n📱 <b>2</b> móviles\n🍻 <b>1</b> ronda\n");
  expect(today).not.toMatch(/Ana|Luis/);
});

test("the week is told day by day, the last seven that ended and the hours since", async () => {
  await phone(world.env).send("/api/m", { name: "Ana" });
  const nine = Date.UTC(2026, 11, 29, 9) / 1000;
  world.sqlite.exec(`UPDATE tabs SET created_at = ${nine - 3600}, touched_at = ${nine - 3600}`);
  for (let day = 0; day < 9; day++) await worker.scheduled({ scheduledTime: (nine + day * DAY) * 1000 }, world.env);
  const [, table] = (await ask("/semana")).text.match(/<pre>(.*)<\/pre>/s)!;
  const lines = table.split("\n");
  // 9:00 UTC in Spain: an hour more in winter, two in summer.
  expect(lines.shift()).toMatch(/^Cada día, de (1[01]):00 a \1:00$/);
  expect(lines.slice(1).map((line) => line.slice(0, 6).trim())).toEqual(["mié 30", "jue 31", "vie 1", "sáb 2", "dom 3", "lun 4", "mar 5", "hoy"]);
  expect(new Set(lines.map((line) => line.length))).toEqual(new Set([30]));
  expect(world.sqlite.prepare("SELECT * FROM days ORDER BY day LIMIT 1").get()).toEqual({ day: "2026-12-28", opened: 1, used: 1, phones: 1, rounds: 0 });
});

test("the Worker's file exports only what Cloudflare can run: its handlers and the object's class", () => {
  expect(Object.entries(entry).filter(([name, value]) => name !== "default" && typeof value !== "function")).toEqual([]);
});

test("with nobody around, now still says how many tables fit", async () => {
  expect((await ask("/ahora")).text).toBe("⚡ <b>Ahora mismo</b>\n\nNadie en la última hora. 😴\n\n🆕 Hoy: <b>0</b> mesas nuevas · caben <b>100</b> más");
});

test("anything else gets the list of what can be asked", async () => {
  for (const text of ["hola", "/start", "/help"]) expect((await ask(text)).text.match(/^\/\w+/gm)).toEqual(["/ahora", "/hoy", "/semana", "/gasto", "/help"]);
});

test("every answer leaves the buttons in place, and each one asks what its command asks", async () => {
  const { reply_markup } = await ask("/start");
  const labels = reply_markup.keyboard.flat().map(({ text }) => text);
  expect(labels).toHaveLength(4);
  expect(await Promise.all(labels.map(async (label) => (await ask(label)).text))).toEqual(
    await Promise.all(["/ahora", "/hoy", "/semana", "/gasto"].map(async (command) => (await ask(command)).text)),
  );
});

test("nobody else is answered: another chat gets silence, and whoever is not Telegram finds nothing there", async () => {
  for (const response of [await write("/hoy", 43), await write(undefined)]) {
    expect([response.status, await response.text()]).toEqual([200, ""]);
  }
  expect((await write("/hoy", 42, "guess")).status).toBe(404);
  delete world.env.TELEGRAM_TOKEN;
  expect((await write("/hoy")).status).toBe(404);
});

test("when the figures cannot be read the owner is told, and Telegram is not made to send the message again", async () => {
  const log = vi.spyOn(console, "warn").mockImplementation(() => {});
  world.sqlite.exec("DROP TABLE days");
  const response = await write("/semana");
  expect([response.status, (await response.json()).text]).toEqual([200, expect.stringContaining("No he podido")]);
  await phone(world.env).send("/api/m", { name: "Ana" });
  sent.mockClear();
  await worker.scheduled({ scheduledTime: Date.now() + 1000 }, world.env);
  expect(sent).toHaveBeenCalledOnce();
  expect(log).toHaveBeenCalledTimes(2);
  log.mockRestore();
});

test("a bot that cannot be reached is logged without its token", async () => {
  const log = vi.spyOn(console, "warn").mockImplementation(() => {});
  sent.mockRejectedValueOnce(new Error("https://api.telegram.org/bot123:secret/setWebhook"));
  await worker.scheduled({ scheduledTime: Date.now(), cron: HOURLY }, world.env);
  expect(log).toHaveBeenCalledOnce();
  expect(JSON.stringify(log.mock.calls)).not.toContain("secret");
  log.mockRestore();
});
