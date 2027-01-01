import { readFileSync, statSync } from "node:fs";
import { createHash } from "node:crypto";
import { gunzipSync } from "node:zlib";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import { MOST_DECODED, PARTS, canRead, findPaper, flattened, greyOf, imageSize, lit, paperIn, readPhoto, startReader, turned } from "../web/photo.js";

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

  test("lays flat a sheet that curls, and leaves a straight one as it is", () => {
    const [width, height] = [300, 400];
    const drawn = (bow: number) => {
      const down = (x: number) => -bow * 4 * ((x - 60) / 180) * (1 - (x - 60) / 180);
      return { width, height, data: Uint8Array.from({ length: width * height }, (_, i) => {
        const [x, y] = [i % width, Math.floor(i / width)];
        const v = y - down(x);
        return x < 60 || x >= 240 || v < 60 || v >= 340 ? 60 : x > 75 && x < 225 && v >= 198 && v < 202 ? 90 : 220;
      }) };
    };
    const curled = drawn(24);
    const paper = findPaper(curled)!;
    expect(paper.sure).toBe(true);
    expect(paper.bend[0]).toBeCloseTo(-24 / 280, 1);
    expect(paper.bend[1]).toBeCloseTo(-24 / 280, 1);
    const darkest = (grey: ReturnType<typeof flattened>, x: number) => [...Array(grey.height).keys()].reduce((best, y) => (grey.data[y * grey.width + x] < grey.data[best * grey.width + x] && y > 30 && y < grey.height - 30 ? y : best), 40);
    const flat = flattened(curled, paper.corners, 180, paper.bend);
    expect(Math.abs(darkest(flat, 90) - darkest(flat, 22))).toBeLessThan(5);
    const bent = flattened(curled, paper.corners, 180);
    expect(Math.abs(darkest(bent, 90) - darkest(bent, 22))).toBeGreaterThan(12);
    expect(findPaper(drawn(0))!.bend).toEqual([0, 0]);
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

  test("reads again one whose counts nothing proves, and doubts those that change", async () => {
    const loose = (n: number) => ({ items: [{ name: "", n: 6, cents: 600, unit: null, doubt: null }, { name: "", n, cents: 480, unit: null, doubt: null }], off: 0, tax: false });
    const all = [loose(4), loose(1)];
    const read = vi.fn(async () => ["x"]);
    expect((await readPhoto({ read }, grey, whole, () => all.shift() ?? null))?.items.map(({ doubt }) => doubt)).toEqual([null, "count"]);
    expect(read).toHaveBeenCalledTimes(2);
  });
});

describe("the extra reading", () => {
  const grey = { width: 100, height: 100, data: new Uint8Array(10_000).fill(200) };
  const loose = { items: [{ name: "", n: 6, cents: 600, unit: null, doubt: null }], off: 0, tax: false };
  afterEach(() => (vi.useRealTimers(), vi.unstubAllGlobals()));

  test("that fails leaves the first one", async () => {
    const read = vi.fn().mockResolvedValueOnce(["x"]).mockRejectedValueOnce(new Error("memory"));
    expect(await readPhoto({ read }, grey, whole, () => loose)).toEqual(loose);
    expect(read).toHaveBeenCalledTimes(2);
  });

  test("that never ends leaves the first one", async () => {
    vi.useFakeTimers();
    const read = vi.fn().mockResolvedValueOnce(["x"]).mockReturnValueOnce(new Promise(() => {}));
    const got = readPhoto({ read }, grey, whole, () => loose);
    await vi.advanceTimersByTimeAsync(10_000);
    expect(await got).toEqual(loose);
  });

  test("the time the phone looks at something else does not count", async () => {
    vi.useFakeTimers();
    let look = () => {};
    const screen = { hidden: false, addEventListener: (_: string, on: () => void) => (look = on), removeEventListener: vi.fn() };
    vi.stubGlobal("document", screen);
    const read = vi.fn(async () => {
      if (read.mock.calls.length === 1) {
        screen.hidden = true;
        look();
        vi.setSystemTime(Date.now() + 600_000);
        screen.hidden = false;
        look();
      }
      return ["x"];
    });
    expect(await readPhoto({ read }, grey, whole, () => null)).toBe(null);
    expect(read).toHaveBeenCalledTimes(6);
    expect(screen.removeEventListener).toHaveBeenCalledTimes(1);
  });
});

describe("the reader", () => {
  /** A worker that says only what the test makes it say. */
  function fake() {
    const heard: Record<string, ((event: unknown) => void)[]> = {};
    const page: Record<string, () => void> = {};
    const terminate = vi.fn();
    vi.stubGlobal("Worker", class {
      postMessage() {}
      terminate = terminate;
      addEventListener(type: string, on: (event: unknown) => void) {
        (heard[type] ??= []).push(on);
      }
    });
    const screen = { hidden: false, addEventListener: (type: string, on: () => void) => (page[type] = on), removeEventListener: vi.fn() };
    vi.stubGlobal("document", screen);
    const says = (data: unknown) => heard.message.forEach((on) => on({ data }));
    const look = (hidden: boolean) => ((screen.hidden = hidden), page.visibilitychange?.());
    return { says, look, terminate, breaks: () => heard.error.forEach((on) => on({ preventDefault() {} })) };
  }
  const picture = { width: 1, height: 1, data: new Uint8Array(1) };
  beforeEach(() => void vi.useFakeTimers());
  afterEach(() => (vi.useRealTimers(), vi.unstubAllGlobals()));

  test("with no news for a while is given up, and stopped", async () => {
    const { terminate } = fake();
    const { ready } = startReader(() => {});
    const end = expect(ready).rejects.toMatchObject({ reason: "slow" });
    await vi.advanceTimersByTimeAsync(26_000);
    await end;
    expect(terminate).toHaveBeenCalledTimes(1);
  });

  test("a phone looking at something else stops it, and it goes on when somebody comes back", async () => {
    const { says, look } = fake();
    const reader = startReader(() => {});
    says({ done: undefined });
    const lines = reader.read(picture, "6");
    await vi.advanceTimersByTimeAsync(5_000);
    look(true);
    await vi.advanceTimersByTimeAsync(10 * 60_000);
    look(false);
    await vi.advanceTimersByTimeAsync(20_000);
    says({ done: ["1 Pan 1,00"] });
    expect(await lines).toEqual(["1 Pan 1,00"]);
  });

  test("one that breaks halfway says so, and so does what is asked of it later", async () => {
    const { says, breaks } = fake();
    const reader = startReader(() => {});
    says({ done: undefined });
    const end = expect(reader.read(picture, "6")).rejects.toMatchObject({ reason: "reader" });
    await vi.advanceTimersByTimeAsync(0);
    breaks();
    await end;
    await expect(reader.read(picture, "6")).rejects.toMatchObject({ reason: "reader" });
  });
});
