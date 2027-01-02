// The label reader's own rules, on lines as the models return them. Run: node --test <this file>

import assert from "node:assert/strict";
import { test } from "node:test";

import { agreed, imbalance, linesOf, mineralsIn, tableIn } from "../static/label/label.js";

const values = (found) => Object.fromEntries(Object.entries(found).map(([name, { value }]) => [name, value]));
const read = (...lines) => values(mineralsIn(lines));

test("names with their symbol and charge, two to a line", () => {
  assert.deepEqual(
    read("Análisis químico (mg/l):", "Residuo seco (a 18o°c) 28 / Sodio (Na*) 1,9", "Bicarbonatos (HCO;) 9,2 / Calcio (Ca) 2,3", "Magnesio (Mg²) 1,4 / Cloruros (Cl) 3,1", "Sulfatos (SO.) 2,3/ Potasio (K*) 0,2"),
    { tds: 28, sodium: 1.9, bicarbonates: 9.2, calcium: 2.3, magnesium: 1.4, chlorides: 3.1, sulfates: 2.3, potassium: 0.2 },
  );
});

test("the amount before its name", () => {
  assert.deepEqual(
    read("Composición Analitica / Composição Analítica (mg/l): 174", "(Residuo seco/residuo fixo), 189,7 (HCOs), 57,9 (Na), 24,6", "(Si02), 6,7 (CI), 4.9 (Ca), 3.4 (Mg), 3.2 (K), 0,88 (F), 0,19 (Li).", "pH: 7,1 - Lab. Dr. Oliver Rodés"),
    { tds: 174, bicarbonates: 189.7, sodium: 57.9, silica: 24.6, chlorides: 6.7, calcium: 4.9, magnesium: 3.4, potassium: 3.2, fluoride: 0.88, ph: 7.1 },
  );
});

test("symbols in a row, with an a that looks like an o", () => {
  const sought = { bicarbonates: 158, calcium: 43.6, magnesium: 10.4, sodium: 12.8 };
  assert.deepEqual(read("Análisis (mg/l): HC03 158-CA 43,6-Mg 10,4-Na 12,8. CNTA 2023."), sought);
  assert.deepEqual(read("HCO3 158", "Co 43,6-Mg 10,4- No 12,8.CNTA-2023."), sought);
});

test("the temperature and the unit are not amounts", () => {
  assert.deepEqual(read("Residuo seco a 180 °C 249 mg/l", "Sodio 5,2 mg/l"), { tds: 249, sodium: 5.2 });
});

test("text with no minerals gives none", () => {
  assert.deepEqual(read("Consumir preferentemente antes del 12/2027", "RGSEAA 27.01078/OR. Tel. 900 100 700"), {});
});

const reading = (given) => Object.fromEntries(Object.entries(given).map(([name, value]) => [name, { value }]));

test("what the readings agree on is sure, and the rest is in doubt", () => {
  const { minerals } = agreed([{ sodium: 5.2, calcium: 60.1 }, { sodium: 5.2, calcium: 66.1 }, { sodium: 5.2, calcium: 50.1 }].map(reading));
  assert.deepEqual(minerals.sodium, { value: 5.2, doubt: false });
  assert.equal(minerals.calcium.doubt, true);
});

test("a comma seen once is a comma", () => {
  assert.equal(agreed([{ potassium: 21 }, { potassium: 21 }, { potassium: 2.1 }].map(reading)).minerals.potassium.value, 2.1);
});

test("a whole amount among decimals, and a nought, are in doubt", () => {
  const { minerals } = agreed(Array(3).fill(reading({ sodium: 5.2, calcium: 60.1, chlorides: 84, magnesium: 0 })));
  assert.equal(minerals.chlorides.doubt, true);
  assert.equal(minerals.magnesium.doubt, true);
  assert.equal(minerals.calcium.doubt, false);
});

test("the charges of a real water balance, and not with a comma lost", () => {
  const water = { calcium: 2.3, magnesium: 1.4, sodium: 1.9, bicarbonates: 9.2, chlorides: 3.1, sulfates: 2.3 };
  assert.ok((imbalance(water) ?? 1) < 0.12);
  assert.ok((imbalance({ ...water, sodium: 19 }) ?? 0) > 0.12);
  assert.equal(imbalance({ calcium: 2.3 }), null);
});

const piece = (text, x, y, wide, drop = 0) => ({ text, corners: [[x, y], [x + wide, y + drop], [x + wide, y + drop + 20], [x, y + 20]] });

test("lines are put together along the curve of the bottle", () => {
  const pieces = [piece("Sodio", 0, 0, 100, 10), piece("5,2", 200, 14, 40), piece("Calcio", 0, 40, 100, 10), piece("60,1", 200, 54, 40)];
  assert.deepEqual(linesOf(pieces), ["Sodio  5,2", "Calcio  60,1"]);
});

test("the table's zone takes in the whole of its lines and stays inside the picture", () => {
  const zone = tableIn([piece("Sodio (Na) 5,2", 400, 500, 120), piece("una linea larga de texto al lado", 100, 530, 800)], { width: 1000, height: 1000 });
  assert.ok(zone && zone.x <= 100 && zone.x + zone.width >= 900);
  assert.ok(zone.y >= 0 && zone.y + zone.height <= 1000);
  assert.equal(tableIn([], { width: 10, height: 10 }), null);
});
