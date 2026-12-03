// @vitest-environment happy-dom
import { existsSync, lstatSync, mkdirSync, mkdtempSync, readdirSync, statSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import sharp from "sharp";
import { describe, expect, test } from "vitest";
import { copyMedia, encodeImages, variantPath, widthsFor } from "../scripts/images.ts";
import { picture, titlePreload, upgradeImages } from "../src/app/picture.ts";
import type { ImageSet } from "../src/contract.ts";

const room: ImageSet = {
  width: 1600,
  height: 900,
  avif: [["s/room.w640.avif", 640], ["s/room.w1600.avif", 1600]],
  webp: [["s/room.w640.webp", 640], ["s/room.w1600.webp", 1600]],
};

describe("pictures are encoded at build and offered lightest first", () => {
  test("a picture is encoded at the widths below its own and at its own, never enlarged", () => {
    expect(widthsFor(1600)).toEqual([640, 1024, 1280, 1600]);
    expect(widthsFor(1024)).toEqual([640, 1024]);
    expect(widthsFor(500)).toEqual([500]);
    expect(widthsFor(3000)).toEqual([640, 1024, 1280, 1600]);
    expect(variantPath("scenes/room.jpg", 640, "avif")).toBe("scenes/room.w640.avif");
  });

  test("the build writes AVIF and WebP beside each JPEG and PNG, smaller than the original, and lists them", async () => {
    const dir = mkdtempSync(join(tmpdir(), "if-images-"));
    mkdirSync(join(dir, "scenes"));
    const noise = Buffer.alloc(800 * 450 * 3);
    for (let i = 0; i < noise.length; i++) noise[i] = (i * 2654435761) >>> 24;
    await sharp(noise, { raw: { width: 800, height: 450, channels: 3 } }).blur(3).jpeg({ quality: 95 }).toFile(join(dir, "scenes/room.jpg"));
    await sharp({ create: { width: 64, height: 64, channels: 4, background: "#336" } }).png().toFile(join(dir, "scenes/sign.png"));

    const sets = await encodeImages(dir, "stories/s/");
    expect(Object.keys(sets)).toEqual(["stories/s/scenes/room.jpg", "stories/s/scenes/sign.png"]);
    const set = sets["stories/s/scenes/room.jpg"];
    expect([set.width, set.height]).toEqual([800, 450]);
    expect(set.avif).toEqual([["stories/s/scenes/room.w640.avif", 640], ["stories/s/scenes/room.w800.avif", 800]]);
    expect(set.webp.map(([, w]) => w)).toEqual([640, 800]);
    const original = statSync(join(dir, "scenes/room.jpg")).size;
    for (const [path] of [...set.avif, ...set.webp]) {
      const file = join(dir, path.replace("stories/s/", ""));
      expect(existsSync(file), path).toBe(true);
      expect(statSync(file).size, path).toBeLessThan(original);
    }
    expect((await sharp(join(dir, "scenes/room.w640.avif")).metadata()).format).toBe("heif");
    // A second build encodes nothing new and lists the same files.
    expect(await encodeImages(dir, "stories/s/")).toEqual(sets);
  });

  test("a scene is a picture element: AVIF, then WebP, then the original with its pixel size", () => {
    const html = picture({ "s/room.jpg": room }, "s/room.jpg", `alt=""`, "100vw");
    expect(html).toBe(
      `<picture><source type="image/avif" srcset="s/room.w640.avif 640w, s/room.w1600.avif 1600w" sizes="100vw">` +
        `<source type="image/webp" srcset="s/room.w640.webp 640w, s/room.w1600.webp 1600w" sizes="100vw">` +
        `<img src="s/room.jpg" width="1600" height="900" alt=""></picture>`,
    );
  });

  test("a picture the build did not encode is shown as it is", () => {
    expect(picture({}, "s/other.gif", `alt=""`, "100vw")).toBe(`<img src="s/other.gif" alt="">`);
  });

  test("with one series, the build preloads the title picture as the cover's <picture> will choose it", () => {
    const game = { title: { image: "s/room.jpg" } };
    expect(titlePreload([{ game, images: { "s/room.jpg": room } }])).toEqual({
      rel: "preload",
      as: "image",
      fetchpriority: "high",
      imagesrcset: "s/room.w640.avif 640w, s/room.w1600.avif 1600w",
      imagesizes: "100vw",
      type: "image/avif",
    });
    expect(titlePreload([{ game }])).toEqual({ rel: "preload", as: "image", fetchpriority: "high", href: "s/room.jpg" });
    expect(titlePreload([{ game }, { game }])).toBeNull();
    expect(titlePreload([{ game: {} }])).toBeNull();
  });

  test("a picture in the passage's own markup is wrapped in place, keeping its class and gaining its size", () => {
    const root = document.createElement("div");
    root.innerHTML = `<p>before</p><img src="s/room.jpg" class="mirror"><img src="s/unknown.png">`;
    upgradeImages(root, { "s/room.jpg": room }, "640px");
    const img = root.querySelector<HTMLImageElement>("img.mirror")!;
    expect(img.parentElement!.tagName).toBe("PICTURE");
    expect(img.parentElement!.querySelectorAll("source")).toHaveLength(2);
    expect([img.getAttribute("width"), img.getAttribute("height")]).toEqual(["1600", "900"]);
    expect(root.querySelector('img[src="s/unknown.png"]')!.parentElement).toBe(root);
    upgradeImages(root, { "s/room.jpg": room }, "640px");
    expect(root.querySelectorAll("picture")).toHaveLength(1);
  });
});

describe("a build never writes into a story's own folder", () => {
  test("media reached through a link is copied as files, so the encoded pictures land in the build and the source keeps only its own", async () => {
    const root = mkdtempSync(join(tmpdir(), "if-media-"));
    const [real, series, out] = [join(root, "author/scenes"), join(root, "series"), join(root, "out")];
    mkdirSync(join(real, "inner-real"), { recursive: true });
    mkdirSync(series);
    mkdirSync(out);
    await sharp({ create: { width: 800, height: 450, channels: 3, background: "#223" } }).jpeg().toFile(join(real, "room.jpg"));
    await sharp({ create: { width: 800, height: 450, channels: 3, background: "#322" } }).jpeg().toFile(join(real, "inner-real/hall.jpg"));
    writeFileSync(join(real, "prompt.txt"), "not media");
    symlinkSync(real, join(series, "scenes"));
    symlinkSync(join(real, "inner-real"), join(real, "inner"));

    copyMedia(join(series, "scenes"), join(out, "scenes"));
    copyMedia(join(series, "nothing"), join(out, "nothing"));
    expect(lstatSync(join(out, "scenes")).isSymbolicLink()).toBe(false);
    expect(lstatSync(join(out, "scenes/inner")).isSymbolicLink()).toBe(false);
    expect(existsSync(join(out, "scenes/prompt.txt"))).toBe(false);
    expect(existsSync(join(out, "nothing"))).toBe(false);

    await encodeImages(out, "s/");
    expect(existsSync(join(out, "scenes/room.w640.avif"))).toBe(true);
    expect(existsSync(join(out, "scenes/inner/hall.w640.webp"))).toBe(true);
    expect(readdirSync(real).sort()).toEqual(["inner", "inner-real", "prompt.txt", "room.jpg"]);
    expect(readdirSync(join(real, "inner-real"))).toEqual(["hall.jpg"]);
  });
});
