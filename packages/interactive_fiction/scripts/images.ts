/**
 * Encodes every published JPEG and PNG of a series as AVIF and WebP at the
 * widths the reader asks for, beside the original, which stays as the
 * fallback. Encoded files are kept in a cache keyed by the image's content,
 * so a build only encodes what changed.
 */

import { createHash } from "node:crypto";
import { copyFileSync, cpSync, existsSync, mkdirSync, readdirSync, readFileSync, statSync } from "node:fs";
import { dirname, join } from "node:path";
import sharp from "sharp";
import type { ImageSet } from "../src/contract.ts";

/** Widths offered: a phone at 1x and 2x, at 3x (390 px × 3 = 1170), and the full picture for a desktop. */
export const WIDTHS = [640, 1024, 1280, 1600];
const FORMATS = { avif: { quality: 64, effort: 5 }, webp: { quality: 82, effort: 5 } } as const;
/** Bump when the encoder settings change: cached files of the old settings are then ignored. A width is part of each cached file's name, so a new width needs no bump. */
const SETTINGS = `v1:${JSON.stringify(FORMATS)}`;
const CACHE = join(import.meta.dirname, "../node_modules/.cache/if-images");
const SOURCE = /\.(png|jpe?g)$/i;

/** Only media is published from a series folder; prompts, scripts and notes beside the art stay local. */
const MEDIA = /\.(png|jpe?g|webp|avif|gif|svg|mp3|ogg|webm|m4a)$/i;

/**
 * Copy a series' media folder into the build. A link in the source — the folder itself, or
 * anything under it — is copied as what it points at, never as a link: the build encodes pictures
 * beside the copies, and through a link it would write them into the story's own folder.
 */
export function copyMedia(from: string, to: string, wanted: (src: string) => boolean = () => true): void {
  if (!existsSync(from)) return;
  cpSync(from, to, { recursive: true, dereference: true, filter: (src) => !/\.[^/]+$/.test(src) || (MEDIA.test(src) && wanted(src)) });
}

/** The widths to encode for a picture `width` pixels wide: those below it, and its own. Never enlarged. */
export function widthsFor(width: number, offered: number[] = WIDTHS): number[] {
  const widest = Math.min(width, Math.max(...offered));
  return [...offered.filter((w) => w < widest), widest];
}

/** `scenes/room.jpg` at 640 px as AVIF → `scenes/room.w640.avif`. */
export function variantPath(path: string, width: number, format: string): string {
  return path.replace(SOURCE, `.w${width}.${format}`);
}

function filesUnder(dir: string, base = ""): string[] {
  return readdirSync(join(dir, base)).flatMap((name) => {
    const path = base ? `${base}/${name}` : name;
    return statSync(join(dir, path)).isDirectory() ? filesUnder(dir, path) : [path];
  });
}

/**
 * Encode every JPEG and PNG under `dir` (a series' published folder) and return what was made,
 * keyed by the path the reader knows the original by (`served` + its path under `dir`).
 */
export async function encodeImages(dir: string, served: string): Promise<Record<string, ImageSet>> {
  const sets: Record<string, ImageSet> = {};
  for (const path of filesUnder(dir).filter((p) => SOURCE.test(p) && !/\.w\d+\./.test(p)).sort()) {
    const file = join(dir, path);
    const bytes = readFileSync(file);
    const digest = createHash("sha256").update(SETTINGS).update(bytes).digest("hex").slice(0, 24);
    const { width, height } = await sharp(bytes).metadata();
    if (!width || !height) continue;
    const set: ImageSet = { width, height, avif: [], webp: [] };
    for (const format of ["avif", "webp"] as const) {
      for (const w of widthsFor(width)) {
        const out = variantPath(path, w, format);
        const cached = join(CACHE, `${digest}.w${w}.${format}`);
        if (!existsSync(cached)) {
          mkdirSync(dirname(cached), { recursive: true });
          await sharp(bytes).resize({ width: w, withoutEnlargement: true })[format](FORMATS[format]).toFile(cached);
        }
        copyFileSync(cached, join(dir, out));
        set[format].push([served + out, w]);
      }
    }
    sets[served + path] = set;
  }
  return sets;
}
