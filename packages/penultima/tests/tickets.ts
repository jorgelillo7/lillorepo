// Invented tickets as a bar prints them, and the ways a photo spoils them.
import type { Ticket } from "../web/ticket.js";

/** The same numbers for the same seed. */
export function chance(seed: number) {
  const next = () => {
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  const int = (from: number, to: number) => from + Math.floor(next() * (to - from + 1));
  return { next, int, pick: <T>(all: readonly T[]) => all[int(0, all.length - 1)], some: (part: number) => next() < part };
}
export type Chance = ReturnType<typeof chance>;

const NAMES = ["Caña", "Doble", "Tercio", "Vermut", "Vino tinto", "Rioja", "Coca Cola", "Coca Cola Zero", "Fanta Limon", "Gin Tonic", "Ron Cola", "Agua", "Cafe solo", "Cafe con leche", "Mahou", "Cubo Lager", "Bravas", "Tortilla", "Pan", "Croquetas 6 uds", "Clara", "Radler", "Zumo", "7up", "Tinto Verano"];
export type Sold = { n: number; name: string; cents: number };
export type Printed = { text: string[]; sold: Sold[]; total: number };

export const printed = (cents: number) => (cents / 100).toFixed(2).replace(".", ",");

/** A ticket as printed: with the price of one or without, with how many or without, and what goes under the lines. */
export function printTicket({ int, pick, some, next }: Chance): Printed {
  const layout = pick(["each", "each", "each", "amount", "bare"] as const);
  const names = [...NAMES].map((name) => ({ name, at: next() })).sort((a, b) => a.at - b.at);
  const lines = names.slice(0, int(1, 8)).map(({ name }) => ({ name, n: layout === "bare" ? 1 : int(1, 8), each: int(2, 28) * 50 + pick([0, 0, 10, 30]) }));
  const sold = lines.map(({ n, name, each }) => ({ n, name, cents: n * each }));
  const sum = sold.reduce((all, { cents }) => all + cents, 0);
  const discount = sum > 100 && some(0.12) ? 100 : 0;
  const apart = some(0.12) ? Math.round((sum - discount) * 0.1) : 0;
  const total = sum - discount + apart;
  const text = lines.map(({ n, name, each }) => (layout === "each" ? `${n} ${name}   ${printed(each)}  ${printed(n * each)}` : layout === "amount" ? `${n} ${name}   ${printed(n * each)}` : `${name}   ${printed(each)}`));
  if (discount) text.push(`DTO -${printed(discount)}`);
  if (apart) text.push(`SUBTOTAL ${printed(sum - discount)}`, `IVA 10% ${printed(apart)}`);
  if (some(0.85)) text.push(`TOTAL ${printed(total)}`);
  if (!apart && some(0.4)) {
    const base = Math.round(total / 1.1);
    text.push(`BASE ${printed(base)}  IVA 10%  ${printed(total - base)}`);
  }
  if (some(0.3)) text.push(`TARJETA ${printed(total)}`);
  else if (some(0.4)) {
    const given = Math.ceil(total / 1000) * 1000;
    text.push(`EFECTIVO ${printed(given)}`, `CAMBIO ${printed(given - total)}`);
  }
  return { text, sold, total };
}

/** The same ticket with `times` lines spoiled: a figure lost, changed or too many, a comma or a gap lost, a line not seen. */
export function spoil(text: string[], times: number, { int, pick, some }: Chance): string[] {
  const now = [...text];
  for (let left = times; left > 0; left--) {
    const at = int(0, now.length - 1);
    if (now.length > 1 && some(0.15)) {
      now.splice(at, 1);
      continue;
    }
    for (let hits = int(1, 2); hits > 0 && now[at]; hits--) {
      const line = now[at];
      const i = int(0, line.length - 1);
      now[at] = pick([
        () => line.slice(0, i) + line.slice(i + 1),
        () => line.slice(0, i) + pick([..."0123456789,. |x"]) + line.slice(i + 1),
        () => line.slice(0, i) + pick([..."0123456789"]) + line.slice(i),
        () => line.replace(",", ""),
        () => line.replace(/\s{2,}(\S+)$/, "$1"),
      ])();
    }
  }
  return now;
}

/** Whether the page says of a ticket that something in it has to be looked at. */
export const isDoubtful = (ticket: Ticket) => ticket.total === null || ticket.other != null || (ticket.off !== 0 && !ticket.tax) || ticket.items.some(({ doubt }) => doubt !== null);

const listed = (all: { n: number; cents: number | null }[]) => all.map(({ n, cents }) => `${n} ${cents}`).sort().join("|");
const amounts = (all: { cents: number | null }[]) => all.map(({ cents }) => cents).sort().join("|");
/** How what was read is not what was printed: another `amount`, or only another `count`. */
export const wrongIn = (ticket: Ticket, sold: Sold[]) => (listed(ticket.items) === listed(sold) ? null : amounts(ticket.items) === amounts(sold) ? "count" : "amount");
