import { beforeEach, expect, test, vi } from "vitest";
import { Live, SOCKETS } from "../src/live.ts";
import { ORIGIN, environment, phone, tokenHash } from "./support.ts";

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

test("a ping is answered with the table's version, which an object that wakes keeps and an older change does not lower", async () => {
  const { v } = await ana.act(token, "call", { after: 0 });
  expect(await world.pong(token)).toBe(String(v));
  const id = world.env.LIVE.idFromName(await tokenHash(token));
  await world.env.LIVE.get(id).fetch(new Request(`https://live/?v=${v - 1}`, { method: "POST", body: "{}" }));
  expect(await world.pong(token)).toBe(String(v));
});

test("a table that has told nothing yet answers a bare pong", async () => {
  const stranger = "B".repeat(22);
  world.env.LIVE.get(await tokenHash(stranger));
  expect(await world.pong(stranger)).toBe("pong");
});

test("a page that comes to listen brings the version of a change its object never got", async () => {
  const log = vi.spyOn(console, "warn").mockImplementation(() => {});
  const up = world.env.LIVE.get;
  world.env.LIVE.get = () => ({ fetch: async () => Promise.reject(new Error("down")) });
  const { v } = await ana.act(token, "call", { after: 0 });
  world.env.LIVE.get = up;
  expect(await world.pong(token)).not.toBe(String(v));
  // Node cannot answer 101: the socket is taken in, and then the answer fails.
  await ana.send(`/api/m/${token}/live`, undefined, { Upgrade: "websocket", Origin: ORIGIN }).catch(() => {});
  expect(await world.pong(token)).toBe(String(v));
  log.mockRestore();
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
});

test("a full table lets go of the pages that went without a word, and of nobody else", async () => {
  const closed: number[] = [];
  const table = (ages: number[]) => {
    const sockets = ages.map((_, i) => ({ send: () => {}, close: () => void closed.push(i) }));
    return new Live({
      getWebSockets: () => sockets,
      acceptWebSocket: () => {},
      setWebSocketAutoResponse: () => {},
      getWebSocketAutoResponse: () => null,
      getWebSocketAutoResponseTimestamp: (socket) => new Date(Date.now() - ages[sockets.indexOf(socket as (typeof sockets)[0])]),
    });
  };
  const present = Array.from({ length: SOCKETS }, () => 20_000);
  expect((await table(present).fetch(new Request("https://live/"))).status).toBe(503);
  expect(closed).toEqual([]);
  // Node cannot answer 101, so taking the page in shows as its complaint.
  await table([600_000, ...present.slice(1)]).fetch(new Request("https://live/")).catch(() => {});
  expect(closed).toEqual([0]);
});

test("nobody but the Worker makes the pages hear something", async () => {
  const heard = await world.page(token);
  const forged = JSON.stringify({ v: 1e9, rounds: [] });
  for (const headers of [{}, { Upgrade: "websocket" }] as Record<string, string>[]) {
    const response = await ana.send(`/api/m/${token}/live`, { v: 1e9, rounds: [], forged }, headers);
    expect(response.status).toBe(404);
  }
  expect(heard).toEqual([]);
});

test("switched off, no page listens and a tap still counts", async () => {
  const heard = await world.page(token);
  world.env.LIVE_SWITCH = "off";
  expect((await ana.send(`/api/m/${token}/live`, undefined, { Upgrade: "websocket", Origin: ORIGIN })).status).toBe(503);
  expect((await ana.act(token, "call", { after: 0 })).rounds).toHaveLength(1);
  expect(heard).toEqual([]);
});
