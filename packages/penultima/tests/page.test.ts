import { execFileSync } from "node:child_process";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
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
    "connect-src": "'self' wss://penultima.jorgelillo.workers.dev",
    "frame-ancestors": "'none'",
  });
  expect(policy).not.toMatch(/unsafe|https?:|\*/);
});

test("only the script that reads a ticket may run the reader's program, and it asks for nothing outside", () => {
  const [page, reader, ...more] = [...read("_headers").matchAll(/^ +Content-Security-Policy: (.+)/gm)].map(([, policy]) => policy);
  expect(more).toEqual([]);
  expect(page).not.toContain("wasm");
  expect(read("_headers")).toMatch(/^\/reader\.js\n {2}! Content-Security-Policy\n/m);
  expect(reader).toBe("default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; connect-src 'self'");
});

test("what reads a ticket is only asked for when somebody wants a photo", () => {
  const later = ["photo.js", "ticket.js", "match.js", "reader.js"];
  const page = read("index.html");
  const app = read("app.js");
  for (const file of later) {
    expect(page).not.toContain(file);
    expect(app).not.toMatch(new RegExp(`from "\\./${file}"`));
    expect(served(file), file).toBe(true);
  }
  // Every one it loads itself exists: a wrong name would only show on somebody's phone.
  expect([...app.matchAll(/import\("\.\/([\w-]+\.js)"\)/g)].map(([, file]) => file).sort()).toEqual(["match.js", "photo.js", "qr.js", "ticket.js"]);
});

test("only the reader's own files are kept for a year, by their names", () => {
  const kept = [...read("_headers").matchAll(/^(\/\S+)\n(?: +.+\n)*? +Cache-Control: .*immutable/gm)].map(([, path]) => path);
  expect(kept.filter((path) => path.startsWith("/vendor"))).toEqual(["core.js", "core.wasm.gz", "spa.traineddata.gz"].map((file) => `/vendor/tesseract-7.0.0/${file}`));
  expect(kept.filter((path) => !path.includes("*") && !served(path))).toEqual([]);
});

test("what reads a ticket calls nothing newer than the browsers it says it works in", () => {
  // In Chrome from 110 on: https://developer.mozilla.org/docs/Web/JavaScript/Reference/Global_Objects/Array
  for (const file of ["app.js", "photo.js", "ticket.js", "match.js", "reader.js"]) {
    expect(read(file), file).not.toMatch(/\.(?:with|toSorted|toReversed|toSpliced|findLastIndexOf|groupBy|isSubsetOf|intersection|union|difference)\(|\bPromise\.(?:try|withResolvers)|\bArray\.fromAsync/);
  }
});

test("the page names its Android app, with whole certificate fingerprints", () => {
  const statements = JSON.parse(read(".well-known/assetlinks.json"));
  expect(statements).toHaveLength(1);
  const [{ relation, target }] = statements;
  expect(relation).toEqual(["delegate_permission/common.handle_all_urls"]);
  expect(target).toMatchObject({ namespace: "android_app", package_name: "com.jorgelillo.penultima" });
  // 32 bytes as upper-case hex pairs with colons: what Play Console and keytool print.
  expect(target.sha256_cert_fingerprints.filter((print: string) => !/^([0-9A-F]{2}:){31}[0-9A-F]{2}$/.test(print))).toEqual([]);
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

test("the page asks at once for every script it imports, and for no other", () => {
  const asked = [...read("index.html").matchAll(/rel="modulepreload" href="\/([\w-]+\.js)"/g)].map(([, file]) => file);
  const imported = new Set<string>();
  const follow = (file: string) => {
    for (const [, next] of read(file).matchAll(/^import .* from "\.\/([\w-]+\.js)"/gm)) {
      if (!imported.has(next)) follow((imported.add(next), next));
    }
  };
  follow("app.js");
  expect(asked.sort()).toEqual([...imported].sort());
});

test("every script of the page loads: a name declared twice leaves the page blank", () => {
  const scripts = readdirSync(WEB).filter((file) => file.endsWith(".js"));
  expect(scripts).toContain("app.js");
  for (const file of scripts) execFileSync(process.execPath, ["--check", fileURLToPath(new URL(file, WEB))], { stdio: "pipe" });
});

test("the version in the information is the latest of the release notes", () => {
  const [, latest] = readFileSync(new URL("../release-notes.md", WEB), "utf8").match(/^### \*\*v([\d.]+)/m)!;
  expect(read("app.js")).toContain(`const VERSION = "${latest}"`);
});
