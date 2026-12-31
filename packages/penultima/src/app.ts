// The API of a table. Anyone with its link is at the table: there are no accounts, and the
// random token in the address is the only key. A browser is remembered by an HttpOnly cookie.

import { talk } from "./bot.ts";
import { room, telegram } from "./daily.ts";
import { KEPT_DAYS, LIMITS, Refused, act, addPerson, clean, newTab, seated, sit, unsettled } from "./tab.ts";
import { pushAddress, ring, toRing } from "./push.ts";
import type { Env, Later, Tab } from "./types.ts";

const DAY = 24 * 60 * 60;
/** New tables a day, for everybody: it keeps an ordinary day well inside the free plan. */
export const TABS_PER_DAY = 100;
/** With this many the owner is told, while there is still room. */
export const MANY_TABS = 50;
/** And again with this many, while there is still time to do something. */
export const NEARLY_FULL = 80;
/** Holds the bar's prices for `LIMITS.lines` things and a full table. */
const BODY_LIMIT = 16 * 1024;
/** Two queries each, far under the free plan's 1,000 a request. */
const ATTEMPTS = 20;
const MAX_WAIT_MS = 250;
const COOKIE = "lp";
const COOKIE_AGE = 400 * DAY;

const HEADERS = {
  "Cache-Control": "no-store",
  "X-Robots-Tag": "noindex",
  "X-Content-Type-Options": "nosniff",
  "Referrer-Policy": "no-referrer",
};

function json(body: unknown, status = 200, headers: Record<string, string> = {}): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json; charset=utf-8", ...HEADERS, ...headers },
  });
}

const refuse = (error: string, status: number) => json({ error }, status);
const now = () => Math.floor(Date.now() / 1000);

async function sha256(text: string): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

/** 128 random bits as 22 characters that fit in an address. */
function newToken(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  return btoa(String.fromCharCode(...bytes)).replaceAll("+", "-").replaceAll("/", "_").replaceAll("=", "");
}

/** This browser's cookie, or a new one with the header that sets it. */
function browser(request: Request): { id: string; headers: Record<string, string> } {
  const found = (request.headers.get("Cookie") ?? "").match(new RegExp(`(?:^|;\\s*)${COOKIE}=([0-9a-f-]{36})(?:;|$)`));
  if (found) return { id: found[1], headers: {} };
  const id = crypto.randomUUID();
  return {
    id,
    headers: { "Set-Cookie": `${COOKIE}=${id}; Max-Age=${COOKIE_AGE}; Path=/api; HttpOnly; Secure; SameSite=Strict` },
  };
}

/** The JSON object of a POST sent by this site's own page, or a response that refuses it. */
async function readBody(request: Request): Promise<Record<string, unknown> | Response> {
  const site = request.headers.get("Sec-Fetch-Site");
  if (request.headers.get("Origin") !== new URL(request.url).origin || (site !== null && site !== "same-origin")) {
    return refuse("origin", 403);
  }
  if (Number(request.headers.get("Content-Length") ?? 0) > BODY_LIMIT) return refuse("size", 413);
  const text = await request.text();
  if (text.length > BODY_LIMIT) return refuse("size", 413);
  try {
    const body = JSON.parse(text);
    if (body && typeof body === "object" && !Array.isArray(body)) return body;
  } catch {
    // Falls through to the refusal below.
  }
  return refuse("json", 400);
}

/** The state as every page sees it: without the browsers behind each person. */
function shared(tab: Tab, version: number) {
  return {
    v: version,
    name: tab.name ?? null,
    people: tab.people.map(({ id, name, gone }) => ({ id, name, gone })),
    rounds: tab.rounds,
    payments: tab.payments,
    prices: tab.prices,
    byDrink: tab.byDrink === true,
    atEnd: tab.atEnd === true,
    bills: tab.bills ?? [],
    pot: tab.pot ?? null,
  };
}

/** The same for one browser, which also learns who it is there and whether it is rung. */
function view(tab: Tab, version: number, seat: string | null) {
  return { ...shared(tab, version), me: seated(tab, seat)?.id ?? null, bell: seat !== null && tab.bells?.[seat] !== undefined };
}

const live = (env: Env, key: string) => env.LIVE.get(env.LIVE.idFromName(key));

/** Passes a change on to the open pages. If it cannot, they find out by asking. */
async function tell(env: Env, key: string, tab: Tab, version: number): Promise<void> {
  if (env.LIVE_SWITCH === "off") return;
  try {
    const { ok, status } = await live(env, key).fetch(new Request(`https://live/?v=${version}`, { method: "POST", body: JSON.stringify(shared(tab, version)) }));
    if (!ok) console.warn("live not told", status);
  } catch (error) {
    console.warn("live not told", error instanceof Error ? error.message : "");
  }
}

/** Opens the socket of a page of this site at a table that exists. Its object learns the version, in case a change did not get there. */
async function listen(request: Request, env: Env, key: string): Promise<Response> {
  if (request.headers.get("Origin") !== new URL(request.url).origin) return refuse("origin", 403);
  if (env.LIVE_SWITCH === "off") return refuse("off", 503);
  const { results } = await env.DB.prepare("SELECT version FROM tabs WHERE token_hash = ? AND expires_at > ?").bind(key, now()).all<{ version: number }>();
  return results.length ? live(env, key).fetch(new Request(`https://live/?v=${results[0].version}`, request)) : refuse("table", 404);
}

const expiry = (tab: Tab, time: number) => time + (unsettled(tab) ? KEPT_DAYS.pending : KEPT_DAYS.even) * DAY;

/** Tells the owner when the day's tables reach a number worth knowing. */
async function warn(env: Env, time: number): Promise<void> {
  const { results } = await env.DB.prepare("SELECT COUNT(*) AS opened FROM tabs WHERE created_at > ?").bind(time - DAY).all<{ opened: number }>();
  const { opened } = results[0];
  const day = `${room(opened, TABS_PER_DAY)}, en 24 horas.`;
  if (opened === MANY_TABS) await telegram(env, `🍻 <b>La penúltima se anima</b>: ${day}`);
  if (opened === NEARLY_FULL) await telegram(env, `⚠️ <b>La penúltima, casi llena</b>: ${day}`);
  if (opened === TABS_PER_DAY) await telegram(env, `🚨 <b>La penúltima está llena</b>: ${day} Habrá sitio cuando pasen unas horas.`);
}

async function create(request: Request, env: Env, later: Later): Promise<Response> {
  const body = await readBody(request);
  if (body instanceof Response) return body;
  const { id, headers } = browser(request);
  const tab = newTab();
  sit(tab, addPerson(tab, body.name), await sha256(id));
  const time = now();
  const token = newToken();
  const { meta } = await env.DB.prepare(
    "INSERT INTO tabs (token_hash, version, doc, created_at, touched_at, expires_at) " +
      "SELECT ?, 1, ?, ?, ?, ? WHERE (SELECT COUNT(*) FROM tabs WHERE created_at > ?) < ?",
  )
    .bind(await sha256(token), JSON.stringify(tab), time, time, expiry(tab, time), time - DAY, TABS_PER_DAY)
    .run();
  if (meta.changes === 0) return refuse("too-many-tables", 429);
  later.waitUntil(warn(env, time));
  return json({ token, ...view(tab, 1, await sha256(id)) }, 201, headers);
}

async function read(request: Request, env: Env, key: string): Promise<Response> {
  const known = Number(new URL(request.url).searchParams.get("v") ?? 0);
  const { results } = await env.DB.prepare(
    "SELECT version, CASE WHEN version = ? THEN NULL ELSE doc END AS doc FROM tabs WHERE token_hash = ? AND expires_at > ?",
  )
    .bind(known, key, now())
    .all<{ version: number; doc: string | null }>();
  if (!results.length) return refuse("table", 404);
  const { version, doc } = results[0];
  if (doc === null) return new Response(null, { status: 204, headers: HEADERS });
  const { id, headers } = browser(request);
  return json(view(JSON.parse(doc), version, await sha256(id)), 200, headers);
}

/**
 * Changes a table: reads it, applies `change` and writes only if nobody wrote in between,
 * otherwise again on what they left.
 */
async function write(
  request: Request,
  env: Env,
  key: string,
  later: Later,
  change: (tab: Tab, body: Record<string, unknown>, seat: string) => void,
): Promise<Response> {
  const body = await readBody(request);
  if (body instanceof Response) return body;
  const { id, headers } = browser(request);
  const seat = await sha256(id);
  for (let attempt = 0; attempt < ATTEMPTS; attempt++) {
    const { results } = await env.DB.prepare("SELECT version, doc FROM tabs WHERE token_hash = ? AND expires_at > ?")
      .bind(key, now())
      .all<{ version: number; doc: string }>();
    if (!results.length) return refuse("table", 404);
    const { version, doc } = results[0];
    const tab: Tab = JSON.parse(doc);
    const rounds = tab.rounds.length;
    change(tab, body, seat);
    const after = JSON.stringify(tab);
    if (after === doc) return json(view(tab, version, seat), 200, headers);
    const { meta } = await env.DB.prepare(
      "UPDATE tabs SET doc = ?, version = version + 1, touched_at = ?, expires_at = ? WHERE token_hash = ? AND version = ?",
    )
      .bind(after, now(), expiry(tab, now()), key, version)
      .run();
    if (meta.changes === 1) {
      later.waitUntil(tell(env, key, tab, version + 1));
      if (tab.rounds.length > rounds) later.waitUntil(callEverybody(env, key, tab, new URL(request.url).origin));
      return json(view(tab, version + 1, seat), 200, headers);
    }
    // Phones that clashed wait a different while each, so they do not clash again.
    await new Promise((done) => setTimeout(done, Math.random() * Math.min(MAX_WAIT_MS, 20 * (attempt + 1))));
  }
  return refuse("busy", 503);
}

/** Rings whoever has to answer the new round, and forgets the addresses that no longer exist. */
async function callEverybody(env: Env, key: string, tab: Tab, site: string): Promise<void> {
  const dead = await ring(env, toRing(tab), site, now());
  if (!dead.length) return;
  // Only where the dead address is still the one kept: a browser may have sent a new one since.
  await env.DB.prepare(
    "UPDATE tabs SET version = version + 1, doc = json_set(doc, '$.bells', " +
      "(SELECT json_group_object(key, value) FROM json_each(doc, '$.bells') WHERE value NOT IN (SELECT value FROM json_each(?)))) " +
      "WHERE token_hash = ?",
  )
    .bind(JSON.stringify(dead), key)
    .run();
}

function join(tab: Tab, body: Record<string, unknown>, seat: string): void {
  if (body.person === undefined) {
    // The same browser asking again, because the first answer never reached it.
    if (seated(tab, seat)?.name === clean(body.name, LIMITS.name)) return;
    return sit(tab, addPerson(tab, body.name), seat);
  }
  const person = tab.people.find((one) => one.id === body.person);
  if (!person) throw new Refused("person");
  sit(tab, person, seat);
}

function action(tab: Tab, body: Record<string, unknown>, seat: string): void {
  const me = seated(tab, seat);
  if (!me) throw new Refused("not-seated");
  if (body.type === "bell") return setBell(tab, seat, body.address);
  act(tab, body, me);
}

/** This browser wants to be told of the rounds, or no longer when there is no address. */
function setBell(tab: Tab, seat: string, address: unknown): void {
  // Only browsers that still answer for somebody keep theirs.
  const bells = Object.fromEntries(Object.entries(tab.bells ?? {}).filter(([hash]) => hash !== seat && seated(tab, hash)));
  if (address !== null) {
    const good = pushAddress(address);
    if (!good) throw new Refused("address");
    bells[seat] = good;
  }
  tab.bells = bells;
}

export async function handle(request: Request, env: Env, later: Later): Promise<Response> {
  const { pathname } = new URL(request.url);
  const post = request.method === "POST";
  try {
    if (pathname === "/api/m" && post) return await create(request, env, later);
    if (pathname === "/api/bot" && post) return (await talk(request, env, now(), TABS_PER_DAY)) ?? refuse("not-found", 404);
    const match = pathname.match(/^\/api\/m\/([\w-]{22})(\/join|\/act|\/live)?$/);
    if (match) {
      const key = await sha256(match[1]);
      if (!match[2] && request.method === "GET") return await read(request, env, key);
      if (match[2] === "/live" && request.method === "GET" && request.headers.get("Upgrade") === "websocket") return await listen(request, env, key);
      if (match[2] === "/join" && post) return await write(request, env, key, later, join);
      if (match[2] === "/act" && post) return await write(request, env, key, later, action);
    }
  } catch (error) {
    if (error instanceof Refused) return refuse(error.message, error.message === "name-taken" ? 409 : 400);
    throw error;
  }
  return refuse("not-found", 404);
}
