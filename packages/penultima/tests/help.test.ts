import { expect, test } from "vitest";
import { EXAMPLE, QUESTIONS, STEPS, WAYS, story } from "../web/help.js";
import { accounts, settle, shares } from "../web/money.js";
import { KEPT_DAYS } from "../src/tab.ts";

const [ANA, LUIS, MARTA] = EXAMPLE.people.map(({ id }) => id);

test("the worked example says what the accounts work out", () => {
  const [first, second] = EXAMPLE.rounds.map((round) => shares(EXAMPLE, round));
  expect([first.total, [...first.parts.values()]]).toEqual([1200, [400, 400, 400]]);
  expect([second.total, [...second.parts.values()]]).toEqual([1200, [200, 800, 200]]);
  expect([first.estimated, second.estimated]).toEqual([false, false]);
  expect([...accounts(EXAMPLE).entries()].map(([id, { paid, drank }]) => [id, paid, drank])).toEqual([[ANA, 1200, 600], [LUIS, 1200, 1200], [MARTA, 0, 600]]);
  expect(settle(EXAMPLE)).toEqual([{ from: MARTA, to: ANA, cents: 600 }]);

  const text = story().join("\n").replaceAll("\u00a0", " ");
  expect(text).toContain("Ana paga 12 €. A partes iguales: 4 € cada uno.");
  expect(text).toContain("Luis paga 12 €. Con los precios del bar: Ana 2 € (caña), Luis 8 € (cubata) y Marta 2 € (refresco).");
  expect(text).toContain("Ana ha puesto 12 € y le tocan 6 €; Luis ha puesto 12 € y le tocan 12 €; Marta ha puesto 0 € y le tocan 6 €.");
  // Everybody else owes each payer: those are the debts that one payment settles.
  const debts = EXAMPLE.rounds.flatMap((round) => [...shares(EXAMPLE, round).parts.keys()].filter((id) => id !== round.payer));
  expect(debts).toHaveLength(4);
  expect(text).toContain("Eran 4 deudas pequeñas y queda un solo pago: Marta le da 6 € a Ana. Luis ya está en paz.");
});

test("the help says how long a table is kept, and is read in under a minute", () => {
  // The button at the top only says "Cuentas" for whoever is even.
  expect(STEPS.at(-1)?.text).toMatch(/«Cuentas» o lo que debes/);
  const said = QUESTIONS.map(({ answer }) => answer).join(" ");
  expect(said).toContain(`a los ${KEPT_DAYS.even} días si estáis en paz, a los ${KEPT_DAYS.pending} si alguien debe`);
  // What is in sight, at 240 words a minute; the questions are folded.
  const words = [...STEPS.map(({ text }) => text), ...WAYS.flat(), ...story()].join(" ").split(/\s+/).length;
  expect(words).toBeLessThan(240);
  for (const { answer } of QUESTIONS) expect(answer.length, answer).toBeLessThan(95);
});
