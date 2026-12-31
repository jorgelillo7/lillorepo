import { readFileSync, statSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import { describe, expect, test, vi } from "vitest";
import { PARTS, flattened, greyOf, lit, paperIn, readPhoto, turned } from "../web/photo.js";

const folder = new URL("../web/vendor/tesseract-7.0.0/", import.meta.url);
const whole: [number, number][] = [[0, 0], [1, 0], [1, 1], [0, 1]];
const picture = (rows: number[][]) => ({ width: rows[0].length, height: rows.length, data: new Uint8Array(rows.flat()) });

describe("the reader's files", () => {
  test("weigh what the page says they do, and are whole", () => {
    for (const [file, size] of Object.entries(PARTS)) {
      expect(statSync(new URL(file, folder)).size, file).toBe(size);
      expect(gunzipSync(readFileSync(new URL(file, folder))).length).toBeGreaterThan(size);
    }
  });
});

describe("the picture", () => {
  test("turns a quarter at a time", () => {
    const grey = picture([[1, 2, 3], [4, 5, 6]]);
    expect([...turned(grey, 1).data]).toEqual([4, 1, 5, 2, 6, 3]);
    expect([...turned(grey, 2).data]).toEqual([6, 5, 4, 3, 2, 1]);
    expect(turned(turned(grey, 1), 3)).toEqual(grey);
  });

  test("goes to greys", () => {
    expect([...greyOf({ width: 2, height: 1, data: new Uint8Array([255, 255, 255, 255, 0, 0, 0, 255]) }).data]).toEqual([255, 0]);
  });

  test("lays flat what is inside the corners", () => {
    const size = 40;
    const grey = { width: size, height: size, data: new Uint8Array(size * size) };
    for (let y = 10; y < 30; y++) for (let x = 10; x < 30; x++) grey.data[y * size + x] = 200;
    const inside = flattened(grey, [[0.3, 0.3], [0.7, 0.3], [0.7, 0.7], [0.3, 0.7]], 16);
    expect([inside.width, inside.height]).toEqual([16, 16]);
    expect(Math.min(...inside.data)).toBe(200);
    expect(Math.min(...flattened(grey, whole, 40).data)).toBe(0);
  });

  test("finds the paper on a darker table, and says nothing when there is none", () => {
    const [width, height] = [300, 400];
    const data = new Uint8Array(width * height).fill(70);
    for (let y = 80; y < 320; y++) for (let x = 60; x < 240; x++) data[y * width + x] = y % 12 < 3 && x > 80 && x < 220 ? 60 : 215;
    const corners = paperIn({ width, height, data })!;
    [[0.2, 0.2], [0.8, 0.2], [0.8, 0.8], [0.2, 0.8]].forEach(([x, y], i) => {
      expect(corners[i][0]).toBeCloseTo(x, 1);
      expect(corners[i][1]).toBeCloseTo(y, 1);
    });
    expect(paperIn({ width, height, data: new Uint8Array(width * height).fill(200) })).toBe(null);
  });

  test("takes a shadow off the paper and keeps the ink", () => {
    const [width, height] = [120, 60];
    const data = new Uint8Array(width * height);
    for (let i = 0; i < data.length; i++) data[i] = 240 - (i % width);
    for (const x of [20, 100]) for (let y = 25; y < 30; y++) data[y * width + x] = 30;
    const even = lit({ width, height, data }).data;
    for (const x of [20, 100]) {
      expect(even[27 * width + x]).toBeLessThan(60);
      expect(even[10 * width + x]).toBeGreaterThan(220);
    }
  });
});

describe("reading a photo", () => {
  const grey = { width: 100, height: 100, data: new Uint8Array(10_000).fill(200) };
  const ticket = (off: number | null) => ({ items: [{ cents: 100, doubt: null }], off, tax: false });

  test("stops at the first way that adds up", async () => {
    const read = vi.fn(async () => ["x"]);
    expect(await readPhoto({ read }, grey, whole, () => ticket(0))).toEqual(ticket(0));
    expect(read).toHaveBeenCalledTimes(1);
  });

  test("keeps the best of the ways that do not, without turning what already says something", async () => {
    const all = [ticket(5), ticket(null), null];
    const read = vi.fn(async () => ["x"]);
    expect(await readPhoto({ read }, grey, whole, () => all.shift() ?? null)).toEqual(ticket(5));
    expect(read).toHaveBeenCalledTimes(3);
  });

  test("turns it when it says nothing, and gives up after the last side", async () => {
    const read = vi.fn(async () => []);
    expect(await readPhoto({ read }, grey, whole, () => null)).toBe(null);
    expect(read).toHaveBeenCalledTimes(6);
  });
});
