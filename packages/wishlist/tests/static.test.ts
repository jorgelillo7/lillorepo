// What Cloudflare serves without running the Worker, read from the files that decide it:
// wrangler.toml (which paths the Worker answers first), scripts/build.ts (what reaches
// dist/) and web/_headers (the headers of a static file).

import { mkdtempSync, readFileSync, readdirSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { afterAll, describe, expect, test } from "vitest";
import { copyStatic } from "../scripts/build.ts";
import { SECURITY } from "../src/http.ts";

const read = (file: string) => readFileSync(new URL(`../${file}`, import.meta.url), "utf8");
/** Every file under a folder, by its path inside it. */
const filesIn = (folder: string) =>
  readdirSync(folder, { recursive: true, withFileTypes: true })
    .filter((entry) => entry.isFile())
    .map((entry) => join(entry.parentPath, entry.name).slice(folder.length + 1));

const WEB = fileURLToPath(new URL("../web", import.meta.url));
const built = mkdtempSync(join(tmpdir(), "wishlist-static-"));
copyStatic(WEB, built);
/** What the build publishes from web/. */
const published = filesIn(built);
afterAll(() => rmSync(built, { recursive: true }));

const workerFirst: string[] = JSON.parse(read("wrangler.toml").match(/^run_worker_first = (\[.*\])$/m)![1]);

/** Cloudflare's own match: `*` is any run of characters, the rest is literal, on the path as sent. */
const matches = (pattern: string, path: string) =>
  new RegExp("^" + pattern.split("*").map((part) => part.replace(/[-/\\^$+?.()|[\]{}]/g, "\\$&")).join(".*") + "$").test(path);
const runsWorker = (path: string) => workerFirst.some((pattern) => matches(pattern, path));

/** The headers web/_headers gives a path: every rule that matches adds its own. */
function staticHeaders(path: string): Record<string, string> {
  const headers: Record<string, string> = {};
  let applies = false;
  for (const line of read("web/_headers").split("\n")) {
    if (!line.trim() || line.startsWith("#")) continue;
    if (!/^\s/.test(line)) applies = matches(line.trim(), path);
    else if (applies) headers[line.slice(0, line.indexOf(":")).trim()] = line.slice(line.indexOf(":") + 1).trim();
  }
  return headers;
}

const FOR_GOOD = "public, max-age=31536000, immutable";

describe("static files", () => {
  test("the admin page is never a static file, and the list is the only page that is", () => {
    expect(filesIn(WEB)).toContain("admin.html");
    expect(published).not.toContain("admin.html");
    expect(published.filter((file) => file.endsWith(".html"))).toEqual(["index.html"]);
  });

  test("the Worker answers the admin, the API, uploaded photos and every .html path before any file", () => {
    const paths = [
      "/admin",
      "/admin/",
      "/admin/index.html",
      "/admin/api/state",
      "/admin/api/gift/add",
      "/admin.html",
      "/index.html",
      "//admin.html",
      "/api/state",
      "/api/reserve",
      "/photos/u/3b241101-e2bb-4255-8caf-4136c566a962.jpg",
      ...filesIn(WEB).filter((file) => file.endsWith(".html")).map((file) => `/${file}`),
    ];
    expect(paths.filter((path) => !runsWorker(path))).toEqual([]);
    expect(workerFirst).not.toContain("/*");
  });

  test("the list page, its files and the seed photos are served without the Worker", () => {
    const files = [
      "/",
      ...published.filter((file) => !file.endsWith(".html") && file !== "_headers").map((file) => `/${file}`),
      ...readdirSync(new URL("../photos", import.meta.url)).map((photo) => `/photos/${photo}`),
    ];
    expect(files).toContain("/list.js");
    expect(files.filter(runsWorker)).toEqual([]);
  });

  test("a static file carries the headers the Worker puts on its own answers", () => {
    for (const path of ["/", "/app.css", "/admin.js", "/photos/lobito-book.jpg", "/fonts/fredoka-latin.woff2"]) {
      expect(staticHeaders(path)).toMatchObject(SECURITY);
    }
  });

  test("seed photos and the font are cached for good; pages and scripts are not", () => {
    expect(staticHeaders("/photos/lobito-book.jpg")["Cache-Control"]).toBe(FOR_GOOD);
    expect(staticHeaders("/fonts/fredoka-latin.woff2")["Cache-Control"]).toBe(FOR_GOOD);
    for (const path of ["/", "/list.js", "/app.css", "/fonts/OFL-Fredoka.txt", "/manifest.webmanifest"]) {
      expect(staticHeaders(path)["Cache-Control"]).toBeUndefined();
    }
  });
});
