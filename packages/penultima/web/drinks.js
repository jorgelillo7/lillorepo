// The drinks, shared by the page and the Worker. A price is only a weight for splitting the bill.

/**
 * `kinds` are the usual answers to "which one?", for a drink that is ordered by its name;
 * with `mixers`, it takes one of each. The orders of one that is `told` carry its name, for a page
 * opened before the drink was on the menu.
 * @typedef {{ id: string, one: string, many: string, cents: number, kinds?: string[], mixers?: string[], told?: boolean }} Drink
 */

/** @type {Drink[]} */
export const DRINKS = [
  { id: "cana", one: "Caña", many: "Cañas", cents: 250 },
  { id: "doble", one: "Doble", many: "Dobles", cents: 350 },
  { id: "tercio", one: "Tercio", many: "Tercios", cents: 350 },
  { id: "sin", one: "Cerveza 0,0", many: "Cervezas 0,0", cents: 250, told: true },
  { id: "vermu", one: "Vermú", many: "Vermús", cents: 300 },
  { id: "vino", one: "Vino", many: "Vinos", cents: 300, kinds: ["Vino tinto", "Crianza", "Vino blanco", "Verdejo", "Vino rosado"] },
  {
    id: "refresco",
    one: "Refresco",
    many: "Refrescos",
    cents: 250,
    kinds: ["Coca-Cola", "Coca-Cola Zero", "Coca-Cola Zero Zero", "Fanta naranja", "Fanta limón", "Nestea", "Aquarius", "Tónica", "Sprite"],
  },
  { id: "mosto", one: "Mosto", many: "Mostos", cents: 250 },
  {
    id: "cubata",
    one: "Cubata",
    many: "Cubatas",
    cents: 800,
    kinds: ["Ron", "Ginebra", "Whisky", "Vodka"],
    mixers: ["Coca-Cola", "Coca-Cola Zero", "Coca-Cola Zero Zero", "Tónica", "Limón", "Naranja", "Sprite"],
  },
  { id: "agua", one: "Agua", many: "Aguas", cents: 200, kinds: ["Agua sin gas", "Agua con gas"] },
  {
    id: "cafe",
    one: "Café",
    many: "Cafés",
    cents: 150,
    kinds: ["Café solo", "Cortado", "Café con leche", "Café con hielo", "Descafeinado"],
  },
];

/** The name of a spirit with its mixer; only a brand keeps its capital. */
export const mixed = (/** @type {string} */ spirit, /** @type {string} */ mixer) =>
  `${spirit} con ${/^(Coca|Sprite)/.test(mixer) ? mixer : mixer.toLocaleLowerCase("es")}`;

/** What a drink that is not on the list can count as when the bill is split. */
export const COUNTS_AS = ["refresco", "cana", "cubata"];

/** Usual drinks with no card of their own, and what each one counts as. */
export const OTHERS = [
  { t: "Clara", as: "cana" },
  { t: "Tinto de verano", as: "cana" },
  { t: "Sidra", as: "cana" },
  { t: "Zumo", as: "refresco" },
  { t: "Chupito", as: "cana" },
  { t: "Zurito", as: "cana" },
];

export const OTHER = "otra";
export const PASS = "paso";

/** @type {Map<string, Drink>} */
export const DRINK = new Map(DRINKS.map((drink) => [drink.id, drink]));

/** The drink of the menu an order is, from its key, when it was not asked for by another name. */
export function drinkOf(/** @type {string} */ of = "") {
  const [id, name] = of.split(":");
  const drink = DRINK.get(id);
  return drink && (name === undefined || (drink.told && name === drink.one.toLocaleLowerCase("es"))) ? drink : undefined;
}

/**
 * What one of each may cost anywhere, in cents, from a village bar to a club on New Year's Eve:
 * outside of it somebody is asked to look, and nothing is refused.
 * @type {Record<string, [number, number]>}
 */
const USUAL = { agua: [20, 1000], cafe: [30, 1000], cubata: [200, 3000], vino: [50, 3000] };

/** Whether nobody would charge that for one of an order, by its key. What was free is not odd, nor what is not on the menu. */
export function isOddPrice(/** @type {string | undefined} */ of, /** @type {number | null} */ cents) {
  const id = of?.split(":")[0] ?? "";
  const [least, most] = USUAL[id] ?? [50, 1500];
  return DRINK.has(id) && Boolean(cents) && (Number(cents) < least || Number(cents) > most);
}

/** The same of a line, by what one of it costs. One that several shared, as a bucket or a bottle, is no single drink. */
export const isOddLine = (/** @type {{ of?: string, n: number, cents: number | null, who: Record<string, number> }} */ { of, n, cents, who }) =>
  cents !== null && Object.values(who).reduce((all, units) => all + units, 0) <= n && isOddPrice(of, cents / n);
