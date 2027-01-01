// What "Cómo funciona" says. The figures of its example are worked out by the same functions as any
// table's, so the words cannot say one thing and the accounts another.

import { accounts, settle, shares } from "./money.js";

/** `art` is a drink of `icons.js`, the bottle cap ("cap") or the ticket ("ticket"). */
export const STEPS = [
  { art: "otra", title: "Uno abre la mesa", text: "y pasa el enlace a los demás." },
  { art: "cap", title: "¡Otra ronda!", text: "Se pulsa la chapa y cada uno pide desde su móvil." },
  { art: "doble", title: "Alguien va a la barra", text: "con la lista en la mano, y apunta quién paga." },
  { art: "ticket", title: "Al final, toca tu saldo", text: "Arriba, donde pone «Cuentas» o lo que debes: ahí sale quién paga a quién." },
];

/** The ways of sharing, by the names they have on the page. */
export const WAYS = [
  ["A partes iguales", "Cada ronda, entre los que beben. Así empieza la mesa, y quien pasa no paga."],
  ["Cada uno lo suyo", "El cubata paga más que el refresco. Va a ojo, con precios aproximados, sin cambiar el total."],
  ["Con los precios del bar", "A mano o con la foto del ticket: en esa ronda cada uno paga justo lo que ha tomado. Si falta un precio, ese va a ojo."],
];

export const QUESTIONS = [
  { key: "all", ask: "He pagado yo todo", answer: "Toca «Nos lo cobran todo al final» y, con el ticket, «Ya tenemos la cuenta» y «Pago yo»." },
  { key: "left", ask: "Alguien se va antes", answer: "Que toque «Me voy ya» en las cuentas. No se le espera, y lo que ha tomado sigue contando." },
  { key: "wrong", ask: "Me he equivocado de ronda", answer: "«Corregir algo» cambia un pedido o anula la ronda. Las de antes, en las cuentas." },
  { key: "blurred", ask: "El ticket no se lee", answer: "Otra foto, con más luz y el papel liso. O pon los precios a mano, o solo el total." },
  { key: "seen", ask: "¿Quién ve la mesa y cuándo se borra?", answer: "Quien tenga el enlace. Se borra a los 14 días si estáis en paz, a los 90 si alguien debe." },
];

const [ANA, LUIS, MARTA] = [1, 2, 3];
const NAMES = new Map([[ANA, "Ana"], [LUIS, "Luis"], [MARTA, "Marta"]]);

/** Two rounds: one in equal parts and one with the bar's prices. @type {import("./money.js").Tab} */
export const EXAMPLE = {
  people: [...NAMES.keys()].map((id) => ({ id })),
  rounds: [
    { n: 1, by: ANA, state: "closed", payer: ANA, cents: 1200, picks: { [ANA]: { d: "cana" }, [LUIS]: { d: "vermu" }, [MARTA]: { d: "refresco" } } },
    {
      n: 2,
      by: LUIS,
      state: "closed",
      payer: LUIS,
      cents: 1200,
      picks: { [ANA]: { d: "cana" }, [LUIS]: { d: "cubata" }, [MARTA]: { d: "refresco" } },
      lines: [
        { name: "Caña", n: 1, cents: 200, who: { [ANA]: 1 }, of: "cana", d: "cana" },
        { name: "Cubata", n: 1, cents: 800, who: { [LUIS]: 1 }, of: "cubata", d: "cubata" },
        { name: "Refresco", n: 1, cents: 200, who: { [MARTA]: 1 }, of: "refresco", d: "refresco" },
      ],
    },
  ],
  payments: [],
  prices: {},
};

const whole = (/** @type {number} */ cents) => `${cents / 100}\u00a0€`;
const name = (/** @type {number} */ id) => NAMES.get(id) ?? "";
const list = new Intl.ListFormat("es", { type: "conjunction" });

/** The example told, a paragraph each. */
export function story() {
  const [first, second] = EXAMPLE.rounds.map((round) => ({ ...round, ...shares(EXAMPLE, round) }));
  const had = second.lines?.map((line) => `${name(Number(Object.keys(line.who)[0]))} ${whole(line.cents ?? 0)} (${line.name.toLowerCase()})`) ?? [];
  const all = [...accounts(EXAMPLE)];
  const even = all.filter(([, { balance }]) => balance === 0).map(([id]) => name(id));
  const [{ from, to, cents }] = settle(EXAMPLE);
  const debts = [first, second].flatMap(({ payer, parts }) => [...parts.keys()].filter((id) => id !== payer)).length;
  return [
    `Ronda 1: ${name(first.payer ?? 0)} paga ${whole(first.total)}. A partes iguales: ${whole(first.parts.get(ANA) ?? 0)} cada uno.`,
    `Ronda 2: ${name(second.payer ?? 0)} paga ${whole(second.total)}. Con los precios del bar: ${list.format(had)}.`,
    `En total, ${all.map(([id, { paid, drank }]) => `${name(id)} ha puesto ${whole(paid)} y le tocan ${whole(drank)}`).join("; ")}.`,
    `Eran ${debts} deudas pequeñas y queda un solo pago: ${name(from)} le da ${whole(cents)} a ${name(to)}. ${list.format(even)} ya está en paz.`,
  ];
}
