import { afterEach, beforeEach, expect, test, vi } from "vitest";

const SECOND = 1000;

/** A page's sockets, in the order it opened them; `hear` brings one something. */
class Socket {
  static all: Socket[] = [];
  onopen?: () => void;
  onmessage?: (event: { data: string }) => void;
  constructor() {
    Socket.all.push(this);
  }
  send() {}
  close() {}
  hear(data: string) {
    this.onmessage!({ data });
  }
}

let asks = 0;
let version = 1;
let failing: Error | Response | null = null;
let listeners: Record<string, ((event: object) => void)[]>;
let page: { hidden: boolean };
let state: { v: number };

const fire = (type: string, event: object = {}) => listeners[type].forEach((listener) => listener({ type, ...event }));
const settle = () => vi.advanceTimersByTimeAsync(1);
const last = () => Socket.all.at(-1)!;

beforeEach(async () => {
  vi.useFakeTimers();
  [asks, version, failing, Socket.all] = [0, 1, null, []];
  listeners = { visibilitychange: [], online: [], pageshow: [], message: [] };
  const addEventListener = (type: string, listener: (event: object) => void) => void listeners[type].push(listener);
  page = { hidden: false };
  vi.stubGlobal("document", Object.assign(page, { addEventListener }));
  vi.stubGlobal("window", { addEventListener });
  vi.stubGlobal("navigator", { serviceWorker: { addEventListener } });
  vi.stubGlobal("location", { origin: "https://penultima.test" });
  vi.stubGlobal("WebSocket", Socket);
  vi.stubGlobal("fetch", async (path: string) => {
    asks++;
    if (failing instanceof Error) throw failing;
    if (failing) return failing.clone();
    return Number(path.split("v=")[1]) === version ? new Response(null, { status: 204 }) : Response.json({ v: version, rounds: [], me: null, bell: false });
  });
  const { follow } = await import("../web/sync.js");
  await follow("t", (next: { v: number }) => (state = next), () => {}, () => {}).start();
  last().onopen!();
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

test("coming to a table asks once and opens one socket: the first answer to a ping settles the rest", async () => {
  last().hear("1");
  await settle();
  expect([asks, Socket.all.length]).toEqual([1, 1]);
});

test("a version this page has not heard is asked for once, and nothing is asked while it is up to date", async () => {
  version = 2;
  last().hear("2");
  await settle();
  expect([asks, state.v]).toEqual([2, 2]);
  for (let beat = 0; beat < 5; beat++) last().hear("2");
  await settle();
  expect(asks).toBe(2);
});

test("a version that the answer does not bring is not asked for again and again", async () => {
  for (let beat = 0; beat < 5; beat++) {
    last().hear("9");
    await settle();
  }
  expect(asks).toBe(2);
});

test("an object that says no version makes the page ask when the socket opens, and only then", async () => {
  for (let beat = 0; beat < 5; beat++) {
    last().hear("pong");
    await settle();
  }
  expect(asks).toBe(2);
});

test("a question that is lost is asked again at the next answer to a ping, not before", async () => {
  version = 2;
  failing = new TypeError("network");
  last().hear("2");
  await settle();
  expect([asks, state.v]).toEqual([2, 1]);
  failing = null;
  last().hear("2");
  await settle();
  expect([asks, state.v]).toEqual([3, 2]);
});

test("with the day's requests spent the answers to a ping ask for nothing", async () => {
  version = 2;
  failing = new Response("Error 1027", { status: 429 });
  for (let beat = 0; beat < 5; beat++) {
    last().hear("2");
    await settle();
  }
  expect(asks).toBe(2);
});

test("a page on screen that is told nothing asks every five minutes", async () => {
  last().hear("1");
  for (let beat = 0; beat < 45; beat++) {
    await vi.advanceTimersByTimeAsync(20 * SECOND);
    last().hear("1");
  }
  expect(asks).toBe(1 + 3);
});

test("a hidden page that is rung asks when somebody comes back to it, and the first load does not ask twice", async () => {
  fire("pageshow", { persisted: false });
  page.hidden = true;
  fire("visibilitychange");
  fire("message");
  await settle();
  expect(asks).toBe(1);
  page.hidden = false;
  fire("visibilitychange");
  await settle();
  expect([asks, Socket.all.length]).toEqual([2, 2]);
});
