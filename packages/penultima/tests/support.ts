import { readFileSync, readdirSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";
import worker from "../src/worker.ts";
import type { Env, Statement } from "../src/types.ts";

const pending: Promise<unknown>[] = [];

export const ORIGIN = "https://penultima.test";
const MIGRATIONS = new URL("../migrations/", import.meta.url);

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
  return { env: { DB: { prepare } } as Env, sqlite, hooks };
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
