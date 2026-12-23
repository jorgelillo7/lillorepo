import { beforeEach, expect, test, vi } from "vitest";
import { Live, SOCKETS } from "../src/live.ts";
import { ORIGIN, environment, phone } from "./support.ts";

let world: ReturnType<typeof environment>;
let ana: ReturnType<typeof phone>;
let token: string;

beforeEach(async () => {
  world = environment();
  ana = phone(world.env);
  token = (await (await ana.send("/api/m", { name: "Ana" })).json()).token;
});

test("a change reaches every open page of its table, and no other table's", async () => {
  const [one, two] = [await world.page(token), await world.page(token)];
  const elsewhere = await world.page("B".repeat(22));
  const { v } = await ana.act(token, "call", { after: 0 });
  expect([one.length, two.length, elsewhere.length]).toEqual([1, 1, 0]);
  expect(one[0]).toMatchObject({ v, rounds: [{ n: 1, state: "open" }] });
});

test("what goes to every page says nothing of any browser", async () => {
  const heard = await world.page(token);
  await ana.act(token, "bell", { address: "https://web.push.apple.com/secret" });
  const text = JSON.stringify(heard);
  expect(heard).toHaveLength(1);
  for (const word of ["seats", "secret", '"me"', '"bell"', "bells"]) expect(text).not.toContain(word);
  expect(text).not.toMatch(/[0-9a-f]{64}/);
});

test("a tap that changes nothing is not told", async () => {
  await ana.act(token, "call", { after: 0 }, "same-action");
  const heard = await world.page(token);
  await ana.act(token, "call", { after: 0 }, "same-action");
  expect(heard).toEqual([]);
});

test("a page that has gone does not keep the others from hearing", async () => {
  await world.page(token, true);
  const heard = await world.page(token);
  await ana.act(token, "call", { after: 0 });
  expect(heard).toHaveLength(1);
});

test("with the sockets down the tap still counts", async () => {
  const log = vi.spyOn(console, "warn").mockImplementation(() => {});
  world.env.LIVE.get = () => ({ fetch: async () => Promise.reject(new Error("down")) });
  expect((await ana.act(token, "call", { after: 0 })).rounds).toHaveLength(1);
  log.mockRestore();
});

test("only a page of this site listens, only to a table that exists, and not without end", async () => {
  const listen = async (where: string, origin: string) =>
    (await ana.send(`/api/m/${where}/live`, undefined, { Upgrade: "websocket", Origin: origin })).status;
  expect(await listen(token, "https://evil.test")).toBe(403);
  expect(await listen("B".repeat(22), ORIGIN)).toBe(404);
  expect((await ana.send(`/api/m/${token}/live`)).status).toBe(404);
  const full = new Live({
    getWebSockets: () => Array.from({ length: SOCKETS }, () => ({ send: () => {}, close: () => {} })),
    acceptWebSocket: () => {},
    setWebSocketAutoResponse: () => {},
  });
  expect((await full.fetch(new Request("https://live/"))).status).toBe(503);
});
