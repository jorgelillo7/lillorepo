import { readFileSync, readdirSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";
import { Live } from "../src/live.ts";
import type { Env, LiveSocket, Statement } from "../src/types.ts";
import worker from "../src/worker.ts";

const pending: Promise<unknown>[] = [];

export const ORIGIN = "https://penultima.test";
const MIGRATIONS = new URL("../migrations/", import.meta.url);

class AutoResponse {
  request: string;
  response: string;
  constructor(request: string, response: string) {
    this.request = request;
    this.response = response;
  }
}
class Pair {
  0 = {};
  1 = {};
}
Object.assign(globalThis, { WebSocketRequestResponsePair: AutoResponse, WebSocketPair: Pair });

export const tokenHash = async (token: string) => Buffer.from(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(token))).toString("hex");

/** The objects that hold each table's sockets. `page` opens one there and gives what it hears. */
function lives() {
  const sockets = new Map<string, LiveSocket[]>();
  const answers = new Map<string, { response: string }>();
  const of = (name: string) => sockets.get(name) ?? sockets.set(name, []).get(name)!;
  return {
    LIVE: {
      idFromName: (name: string) => name,
      get: (id: unknown) =>
        // A new object each time, over what the runtime keeps: as after it has slept.
        new Live({
          getWebSockets: () => of(id as string),
          acceptWebSocket: () => {},
          setWebSocketAutoResponse: (pair) => void answers.set(id as string, pair as { response: string }),
          getWebSocketAutoResponse: () => answers.get(id as string) ?? null,
          getWebSocketAutoResponseTimestamp: () => null,
        }),
    },
    /** What a ping at a table is answered. */
    pong: async (token: string) => answers.get(await tokenHash(token))?.response,
    async page(token: string, broken = false) {
      const heard: { v: number; rounds: unknown[] }[] = [];
      of(await tokenHash(token)).push({
        send(message) {
          if (broken) throw new Error("closed");
          heard.push(JSON.parse(message));
        },
        close: () => {},
      });
      return heard;
    },
  };
}

/** D1's surface over Node's SQLite, with the real migrations. `before` runs ahead of each write. */
export function environment() {
  const sqlite = new DatabaseSync(":memory:");
  for (const file of readdirSync(MIGRATIONS).sort()) sqlite.exec(readFileSync(new URL(file, MIGRATIONS), "utf8"));
  const hooks: { before?: (sql: string) => Promise<void> } = {};
  const prepare = (sql: string): Statement => {
    let values: unknown[] = [];
    const statement: Statement = {
      bind(...given) {
        values = given;
        return statement;
      },
      async run() {
        await hooks.before?.(sql);
        return { meta: { changes: Number(sqlite.prepare(sql).run(...(values as never[])).changes) } };
      },
      async all<T>() {
        return { results: sqlite.prepare(sql).all(...(values as never[])) as T[] };
      },
    };
    return statement;
  };
  const { LIVE, page, pong } = lives();
  return { env: { DB: { prepare }, LIVE } as Env, sqlite, hooks, page, pong };
}

/** A browser: it keeps the cookie the Worker sets, as a real one would. */
export function phone(env: Env) {
  let cookie = "";
  const send = async (path: string, body?: unknown, headers: Record<string, string> = {}) => {
    const response = await worker.fetch(
      new Request(ORIGIN + path, {
        method: body === undefined ? "GET" : "POST",
        headers: {
          ...(body === undefined ? {} : { "Content-Type": "application/json", Origin: ORIGIN }),
          ...(cookie ? { Cookie: cookie } : {}),
          ...headers,
        },
        body: body === undefined ? undefined : JSON.stringify(body),
      }),
      env,
      { waitUntil: (work) => void pending.push(work) },
    );
    await Promise.all(pending.splice(0));
    const set = response.headers.get("Set-Cookie");
    if (set) cookie = set.split(";")[0];
    return response;
  };
  const act = async (token: string, type: string, more: Record<string, unknown> = {}, id = crypto.randomUUID() as string) =>
    (await send(`/api/m/${token}/act`, { id, type, ...more })).json();
  return { send, act };
}
