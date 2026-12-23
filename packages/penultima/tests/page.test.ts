import { existsSync, readFileSync } from "node:fs";
import { expect, test } from "vitest";

const WEB = new URL("../web/", import.meta.url);
const read = (file: string) => readFileSync(new URL(file, WEB), "utf8");
const served = (path: string) => existsSync(new URL(path.replace(/^\//, ""), WEB));

test("the page's policy takes scripts, styles and requests from this site only", () => {
  const policy = read("_headers").match(/Content-Security-Policy: (.+)/)![1];
  const rules = Object.fromEntries(policy.split("; ").map((rule) => [rule.split(" ")[0], rule.split(" ").slice(1).join(" ")]));
  expect(rules).toMatchObject({
    "default-src": "'none'",
    "script-src": "'self'",
    "style-src": "'self'",
    "connect-src": "'self'",
    "frame-ancestors": "'none'",
  });
  expect(policy).not.toMatch(/unsafe|https?:|\*/);
});

test("every file the page, the manifest and the service worker name is served", () => {
  const page = [...read("index.html").matchAll(/(?:href|src)="(\/[^"]+)"/g)].map(([, path]) => path);
  const icons = JSON.parse(read("manifest.webmanifest")).icons.map(({ src }: { src: string }) => src);
  const shown = [...read("sw.js").matchAll(/"(\/[\w-]+\.png)"/g)].map(([, path]) => path);
  expect(page).toContain("/manifest.webmanifest");
  expect(icons.length).toBeGreaterThan(0);
  expect(shown.length).toBeGreaterThan(0);
  expect([...page, ...icons, ...shown, "/sw.js"].filter((path) => !served(path))).toEqual([]);
});
