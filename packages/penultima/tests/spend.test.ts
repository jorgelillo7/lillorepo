import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { HOURLY } from "../src/bot.ts";
import { spend } from "../src/spend.ts";
import worker from "../src/worker.ts";
import { environment } from "./support.ts";

const NOW = Date.UTC(2027, 0, 2, 15) / 1000;
const one = (date: string, sum: Record<string, number>) => ({ dimensions: { date }, sum });
let account: Record<string, unknown[]>;
let analytics: () => Response;
let world: ReturnType<typeof environment>;
const sent = vi.fn(async (address: string, _init: RequestInit) => (address.includes("cloudflare") ? analytics() : new Response("{}")));

beforeEach(() => {
  vi.stubGlobal("fetch", sent);
  world = environment();
  Object.assign(world.env, { TELEGRAM_TOKEN: "123:secret", TELEGRAM_CHAT: "42", SITE: "https://penultima.test", CF_ACCOUNT: "acc", CF_ANALYTICS_TOKEN: "key" });
  account = {
    workers: [one("2026-12-31", { requests: 2000 }), one("2027-01-02", { requests: 1000 }), one("2027-01-02", { requests: 234 })],
    calls: [one("2027-01-02", { requests: 50 })],
    time: [one("2026-12-31", { duration: 550.4 }), one("2027-01-02", { duration: 9100 })],
    rows: [one("2027-01-02", { rowsRead: 471, rowsWritten: 0 })],
  };
  analytics = () => Response.json({ data: { viewer: { accounts: [account] } }, errors: null });
});
afterEach(() => {
  vi.unstubAllGlobals();
  sent.mockClear();
});

const hour = (now: number) => worker.scheduled({ scheduledTime: now * 1000, cron: HOURLY }, world.env);
const warnings = () => sent.mock.calls.filter(([address]) => address.endsWith("/sendMessage")).map(([, init]) => JSON.parse(init.body as string).text as string);

test("today is told against each limit, and the week day by day", async () => {
  const text = await spend(world.env, NOW);
  expect(text).toContain("desde la 1:00");
  expect(text.match(/^(🟢|⚠️).*/gmu)).toEqual([
    "🟢 Peticiones: <b>1 %</b> · 1.234 de 100.000",
    "🟢 Avisos en directo: <b>menos del 1 %</b> · 50 de 100.000",
    "⚠️ Conexión encendida: <b>70 %</b> · 9.100 de 13.000",
    "🟢 Lecturas: <b>menos del 1 %</b> · 471 de 5.000.000",
    "🟢 Escrituras: <b>0 %</b> · 0 de 100.000",
  ]);
  const lines = text.match(/<pre>(.*)<\/pre>/s)![1].split("\n");
  expect(lines.map((line) => line.trim().split(/ {2,}/))).toEqual([
    ["peticiones", "conexión"],
    ["dom 27", "0", "0"],
    ["lun 28", "0", "0"],
    ["mar 29", "0", "0"],
    ["mié 30", "0", "0"],
    ["jue 31", "2.000", "550"],
    ["vie 1", "0", "0"],
    ["sáb 2", "1.234", "9.100"],
  ]);
  expect(new Set(lines.map((line) => line.length))).toEqual(new Set([28]));
  const [, init] = sent.mock.calls[0];
  expect(init.headers).toMatchObject({ Authorization: "Bearer key" });
  expect(JSON.parse(init.body as string).variables).toEqual({ account: "acc", from: "2026-12-27", to: "2027-01-02" });
});

test("in summer the day starts at two", async () => {
  expect(await spend(world.env, Date.UTC(2027, 6, 2, 15) / 1000)).toContain("desde las 2:00");
});

test("the owner is warned once a day for each limit that is nearly spent", async () => {
  await hour(NOW);
  await hour(NOW + 3600);
  expect(warnings()).toEqual([expect.stringContaining("Conexión encendida: 9.100 de 13.000")]);
  account.workers = [one("2027-01-02", { requests: 70_000 })];
  await hour(NOW + 7200);
  expect(warnings().slice(1)).toEqual([expect.stringContaining("Peticiones: 70.000 de 100.000")]);
  account.time = [one("2027-01-03", { duration: 9099 })];
  account.workers = [one("2027-01-03", { requests: 99_000 })];
  await hour(NOW + 86400);
  expect(warnings().slice(2)).toEqual([expect.stringContaining("al 99 %")]);
});

test("figures that cannot be read are never told as zero, and the key stays out of the log", async () => {
  const log = vi.spyOn(console, "warn").mockImplementation(() => {});
  for (const broken of [
    () => new Response("", { status: 403 }),
    () => Response.json({ data: null, errors: [{ message: "not authorized" }] }),
    () => Response.json({ data: { viewer: { accounts: [] } } }),
  ]) {
    analytics = broken;
    await expect(spend(world.env, NOW)).rejects.toThrow(/^analytics/);
    await hour(NOW);
  }
  expect(warnings()).toEqual([]);
  expect(log).toHaveBeenCalledTimes(3);
  expect(JSON.stringify(log.mock.calls)).not.toMatch(/key|acc"/);
  log.mockRestore();
});

test("without the key Cloudflare is not asked, and the owner is told what is missing", async () => {
  delete world.env.CF_ANALYTICS_TOKEN;
  expect(await spend(world.env, NOW)).toContain("Falta la clave");
  await hour(NOW);
  expect(sent.mock.calls.filter(([address]) => address.includes("cloudflare"))).toEqual([]);
});
