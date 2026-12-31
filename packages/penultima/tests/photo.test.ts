import { readFileSync, statSync } from "node:fs";
import { createHash } from "node:crypto";
import { gunzipSync } from "node:zlib";
import { describe, expect, test, vi } from "vitest";
import { MOST_DECODED, PARTS, canRead, findPaper, flattened, greyOf, imageSize, lit, paperIn, readPhoto, turned } from "../web/photo.js";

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

describe("the reader's files are the ones that were checked", () => {
  const SUMS = {
    "core.js": "e48e2f02ddae3716c8dd24bf41cd290d4efa96892d689cdc4013c2545d63f469",
    "core.wasm.gz": "34e8d50cac216427d86bf397d610fdd9f49492539bbcdfbfccc4eda20c810bea",
    "spa.traineddata.gz": "6f2e04d02774a18f01bed44b1111f2cd7f3ba7ac9dc4373cd3f898a40ea6b464",
  };
  test("each has its SHA-256 once unpacked", () => {
    for (const [file, sum] of Object.entries(SUMS)) {
      const bytes = readFileSync(new URL(file, folder));
      expect(createHash("sha256").update(file.endsWith(".gz") ? gunzipSync(bytes) : bytes).digest("hex"), file).toBe(sum);
    }
  });
});

describe("before a photo is opened", () => {
  test("its size is read from its first bytes", () => {
    const jpeg = [0xff, 0xd8, 0xff, 0xe0, 0, 4, 1, 2, 0xff, 0xc4, 0, 3, 9, 0xff, 0xc2, 0, 17, 8, 0x2f, 0xd0, 0x3f, 0xc0, 3];
    expect(imageSize(new Uint8Array(jpeg))).toEqual([16320, 12240]);
    const png = [0x89, 0x50, 0x4e, 0x47, 13, 10, 26, 10, 0, 0, 0, 13, 0x49, 0x48, 0x44, 0x52, 0, 0, 4, 0, 0, 0, 3, 0];
    expect(imageSize(new Uint8Array(png))).toEqual([1024, 768]);
    expect(imageSize(new Uint8Array([1, 2, 3]))).toBe(null);
    expect(8064 * 6048).toBeLessThan(MOST_DECODED);
    expect(16320 * 12240).toBeGreaterThan(MOST_DECODED);
  });

  test("a browser that lacks something the photo needs is told so", () => {
    const has = { WebAssembly: {}, DecompressionStream: class {}, createImageBitmap: () => {}, Worker: class {} };
    for (const [name, value] of Object.entries(has)) vi.stubGlobal(name, value);
    expect(canRead()).toBe(true);
    for (const name of Object.keys(has)) {
      vi.stubGlobal(name, undefined);
      expect(canRead(), name).toBe(false);
      vi.stubGlobal(name, has[name as keyof typeof has]);
    }
    vi.unstubAllGlobals();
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

  test("is sure of a sheet with four straight sides, though it fills the photo, and not of one with a corner folded or much narrower at one end", () => {
    const [width, height] = [300, 400];
    const drawn = (inside: (x: number, y: number) => boolean) => findPaper({ width, height, data: Uint8Array.from({ length: width * height }, (_, i) => (inside(i % width, Math.floor(i / width)) ? 215 : 70)) });
    expect(drawn((x, y) => x > 60 && x < 240 && y > 40 && y < 360)?.sure).toBe(true);
    expect(drawn((x, y) => x - y / 20 > 50 && x - y / 20 < 220 && y > 40 && y < 360)?.sure).toBe(true);
    expect(drawn((x, y) => x > 60 && x < 240 && y > 40)?.sure).toBe(true);
    expect(drawn((x, y) => x > 60 && x < 60 + y / 2 && y > 40 && y < 360)?.sure ?? false).toBe(false);
    expect(drawn((x, y) => x > 60 && x < 240 && y > 40 && y < 360 && x + y < 500)?.sure ?? false).toBe(false);
    expect(drawn(() => true)).toBe(null);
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
