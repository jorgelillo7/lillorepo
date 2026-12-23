import type { Payment, Pick, Round } from "../web/money.js";

export type { Payment, Pick, Round };

export interface Person {
  id: number;
  name: string;
  gone: boolean;
  /** Hashes of the browsers that answer as this person. Never sent to a page. */
  seats: string[];
}

export interface Tab {
  people: Person[];
  rounds: Round[];
  payments: Payment[];
  /** Approximate prices changed by the table; a drink not here keeps its default. */
  prices: Record<string, number>;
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
}
