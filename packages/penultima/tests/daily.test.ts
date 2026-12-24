import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { MANY_TABS, TABS_PER_DAY } from "../src/app.ts";
import { report, room, type Row } from "../src/daily.ts";
import worker from "../src/worker.ts";
import { environment, phone } from "./support.ts";

const DAY = 24 * 60 * 60;
const TUESDAY = Date.UTC(2026, 11, 29, 9) / 1000;
const sent = vi.fn(async (_address: string, _init: RequestInit) => new Response("{}"));

beforeEach(() => void vi.stubGlobal("fetch", sent));
afterEach(() => {
  vi.unstubAllGlobals();
  sent.mockClear();
});

const row = (more: Partial<Row>): Row => ({ created_at: 0, touched_at: 0, rounds: 0, open: 0, seats: "[]", ...more });
const messages = () => sent.mock.calls.map(([, init]) => JSON.parse(init.body as string).text as string);
function bot(env: ReturnType<typeof environment>["env"]) {
  env.TELEGRAM_TOKEN = "123:secret";
  env.TELEGRAM_CHAT = "42";
}

test("the day's figures count tables, phones and rounds, and nothing odd", () => {
  const recent = TUESDAY - 3600;
  const text = report(
    [
      row({ created_at: recent, touched_at: recent, rounds: 4, seats: '["a","b","c"]' }),
      row({ created_at: 1, touched_at: recent, rounds: 1, seats: '["a"]' }),
      row({ created_at: 1, touched_at: 1, rounds: 9, seats: '["a","d"]' }),
    ],
    TUESDAY,
    100,
  );
  expect(text).toBe(
    [
      "📅 <b>La penúltima</b> · últimas 24 horas",
      "",
      "🆕 <b>1</b> mesa nueva · caben <b>99</b> más",
      "🪑 <b>2</b> mesas en uso",
      "📱 <b>3</b> móviles",
      "🍻 <b>5</b> rondas",
      "",
      "<i>Guardadas: 3</i>",
    ].join("\n"),
  );
});

test("a phone at more tables than anybody has friends for is pointed out", () => {
  const rows = (n: number) => Array.from({ length: n }, () => row({ seats: '["a"]' }));
  expect(report(rows(10), TUESDAY, 100)).not.toContain("no es normal");
  expect(report(rows(11), TUESDAY, 100)).toContain("⚠️ <i>Guardadas: 11. Un móvil está en <b>11</b> mesas: no es normal.</i>");
});

test("the last place is said in singular, and past the last there is none", () => {
  expect(room(99, 100)).toBe("<b>99</b> mesas nuevas · cabe <b>1</b> más");
  expect(room(100, 100)).toBe("<b>100</b> mesas nuevas · no caben más");
});

test("a day without anybody says nothing, but a Monday does, so silence is never a doubt", async () => {
  const { env } = environment();
  bot(env);
  await worker.scheduled({ scheduledTime: TUESDAY * 1000 }, env);
  expect(messages()).toEqual([]);
  await worker.scheduled({ scheduledTime: (TUESDAY - DAY) * 1000 }, env);
  expect(messages()).toHaveLength(1);
  expect(messages()[0]).toContain("<b>0</b> mesas nuevas");
  expect(messages()[0]).toContain("Guardadas: 0");
});

test("every day the tables past their time go and the figures are sent, without a name", async () => {
  const { env, sqlite } = environment();
  bot(env);
  const ana = phone(env);
  const old = (await (await ana.send("/api/m", { name: "Ana" })).json()).token;
  sqlite.exec("UPDATE tabs SET expires_at = 1");
  await ana.send("/api/m", { name: "Ana" });
  await worker.scheduled({ scheduledTime: Date.now() + 1000 }, env);
  expect(sqlite.prepare("SELECT COUNT(*) AS n FROM tabs").get()).toEqual({ n: 1 });
  expect((await ana.send(`/api/m/${old}`)).status).toBe(404);
  expect(messages()).toHaveLength(1);
  expect(messages()[0]).toContain("Guardadas: 1");
  expect(messages()[0]).not.toContain("Ana");
});

test("the owner is told when the day fills up, once at each mark", async () => {
  const { env } = environment();
  bot(env);
  for (let i = 0; i <= TABS_PER_DAY; i++) await phone(env).send("/api/m", { name: "Ana" });
  expect(messages().map((text) => text.slice(0, 2))).toEqual(["🍻", "⚠️", "🚨"]);
  expect(messages()[0]).toContain(`<b>${MANY_TABS}</b> mesas nuevas · caben <b>${TABS_PER_DAY - MANY_TABS}</b> más`);
  expect(messages()[2]).toContain("no caben más");
});

test("without a bot nothing is sent, and a bot that fails says so without its token", async () => {
  const { env } = environment();
  await worker.scheduled({ scheduledTime: (TUESDAY - DAY) * 1000 }, env);
  expect(sent).not.toHaveBeenCalled();
  bot(env);
  const log = vi.spyOn(console, "warn").mockImplementation(() => {});
  sent.mockRejectedValueOnce(new Error("https://api.telegram.org/bot123:secret/sendMessage"));
  await worker.scheduled({ scheduledTime: (TUESDAY - DAY) * 1000 }, env);
  expect(JSON.stringify(log.mock.calls)).not.toContain("secret");
  expect(log).toHaveBeenCalledOnce();
  log.mockRestore();
});
