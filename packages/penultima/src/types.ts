import type { Bill, Line, Payment, Pick, Pot, Round } from "../web/money.js";

export type { Bill, Line, Payment, Pick, Pot, Round };

export interface Person {
  id: number;
  name: string;
  gone: boolean;
  /** Hashes of the browsers that answer as this person. Never sent to a page. */
  seats: string[];
}

export interface Tab {
  /** What the table calls itself; without it, it is whoever opened it. */
  name?: string;
  people: Person[];
  rounds: Round[];
  payments: Payment[];
  /** Approximate prices changed by the table; a drink not here keeps its default. */
  prices: Record<string, number>;
  /** Each one pays by what they drink; otherwise a round is shared in equal parts. */
  byDrink?: boolean;
  /** The bar charges everything at the end: rounds wait for a bill instead of a payer. */
  atEnd?: boolean;
  bills?: Bill[];
  /** Money put in beforehand, which one of them keeps. One for the whole table. */
  pot?: Pot;
  /** The push address of each browser, by its hash, that asked to be told of a round. */
  bells?: Record<string, string>;
  /** The latest actions applied, so one sent twice counts once. */
  done: string[];
  /** The next id for a person or a payment. */
  next: number;
}

export interface Statement {
  bind(...values: unknown[]): Statement;
  run(): Promise<{ meta: { changes: number } }>;
  all<T>(): Promise<{ results: T[] }>;
}

export interface Env {
  DB: { prepare(sql: string): Statement };
  /** "off" leaves every page asking instead of listening: the way back if the sockets misbehave. */
  LIVE_SWITCH?: string;
  /** The sockets of each table (src/live.ts), by the hash of its token. */
  LIVE: { idFromName(name: string): unknown; get(id: unknown): { fetch(request: Request): Promise<Response> } };
  /** The private key that signs notifications, as a JWK. Without it nobody is rung. */
  VAPID_KEY?: string;
  /** The bot and the chat that get the day's figures and may ask for more. Without them nothing is sent. */
  TELEGRAM_TOKEN?: string;
  TELEGRAM_CHAT?: string;
  /** The account and a key that may only read its analytics, for what is spent of the free plan. Without them it is not looked at. */
  CF_ACCOUNT?: string;
  CF_ANALYTICS_TOKEN?: string;
  /** This site's own address, for Telegram to call. */
  SITE?: string;
}

/** The part of a Cloudflare WebSocket this code uses. */
export interface LiveSocket {
  send(message: string): void;
  close(code: number): void;
}

/** The part of a Durable Object's state this code uses. */
export interface LiveContext {
  acceptWebSocket(socket: LiveSocket): void;
  getWebSockets(): LiveSocket[];
  setWebSocketAutoResponse(pair: unknown): void;
  /** What was last set, kept while the object sleeps. */
  getWebSocketAutoResponse(): { response: string } | null;
  /** When a page last said "ping". */
  getWebSocketAutoResponseTimestamp(socket: LiveSocket): Date | null;
}

/** What the Worker offers to go on working after it has answered. */
export interface Later {
  waitUntil(work: Promise<unknown>): void;
}
