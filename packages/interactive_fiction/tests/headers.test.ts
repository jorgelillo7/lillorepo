import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, test } from "vitest";
import { headersFor, patternMatches } from "../scripts/serve.ts";

const root = new URL("..", import.meta.url).pathname;
const read = (path: string) => readFileSync(join(root, path), "utf8");

/** The headers of the `/*` block of public/_headers, by lower-cased name. */
function headers(): Map<string, string> {
  const found = new Map<string, string>();
  let inBlock = false;
  for (const line of read("public/_headers").split("\n")) {
    if (line.startsWith("#") || !line.trim()) continue;
    if (!line.startsWith(" ")) {
      inBlock = line.trim() === "/*";
      continue;
    }
    if (!inBlock) continue;
    const at = line.indexOf(":");
    found.set(line.slice(0, at).trim().toLowerCase(), line.slice(at + 1).trim());
  }
  return found;
}

function csp(): Map<string, string[]> {
  const policy = new Map<string, string[]>();
  for (const part of headers().get("content-security-policy")!.split(";")) {
    const [name, ...sources] = part.trim().split(/\s+/);
    if (name) policy.set(name, sources);
  }
  return policy;
}

function files(dir: string, extension: string): string[] {
  return readdirSync(join(root, dir)).flatMap((name) => {
    const path = `${dir}/${name}`;
    return statSync(join(root, path)).isDirectory() ? files(path, extension) : path.endsWith(extension) ? [path] : [];
  });
}

describe("response headers", () => {
  test("every response forbids framing, sniffing and referrer leaks, and uses HTTPS", () => {
    const sent = headers();
    expect(sent.get("x-frame-options")).toBe("DENY");
    expect(sent.get("x-content-type-options")).toBe("nosniff");
    expect(sent.get("referrer-policy")).toBe("same-origin");
    expect(sent.get("strict-transport-security")).toMatch(/^max-age=\d{7,}$/);
    expect(csp().get("frame-ancestors")).toEqual(["'none'"]);
  });

  test("the policy denies by default and allows only this origin, plus what the 3D renderer needs to compile and run its workers", () => {
    const policy = csp();
    expect(policy.get("default-src")).toEqual(["'none'"]);
    // 'wasm-unsafe-eval' lets WebAssembly compile and nothing else: eval and new Function stay blocked.
    expect(policy.get("script-src")).toEqual(["'self'", "'wasm-unsafe-eval'"]);
    expect(policy.get("worker-src")).toEqual(["'self'", "blob:"]);
    expect(policy.get("connect-src")).toEqual(["'self'"]);
    expect(policy.get("img-src")).toEqual(["'self'", "data:"]);
    for (const directive of ["object-src", "base-uri", "form-action"]) {
      expect(policy.get(directive)).toEqual(["'none'"]);
    }
    for (const sources of policy.values()) {
      expect(sources.join(" ")).not.toMatch(/https?:|\*|(?<!wasm-)unsafe-eval|unsafe-inline(?!')/);
    }
    expect(policy.get("script-src")!.join(" ")).not.toMatch(/unsafe-inline|blob:|data:/);
  });

  test("world files and hashed assets are cached for a year, and nothing else is", () => {
    const file = read("public/_headers");
    const cache = (path: string) => headersFor(file, path).find(([name]) => name === "Cache-Control")?.[1];
    const year = "public, max-age=31536000, immutable";
    expect(cache("/assets/index-abc123.js")).toBe(year);
    expect(cache("/stories/samantha/worlds/room-500k.0123456789.spz")).toBe(year);
    for (const path of ["/", "/index.html", "/stories/library.json", "/stories/samantha/worlds.json", "/stories/samantha/01.json", "/stories/samantha/scenes/room.jpg"]) {
      expect(cache(path), path).toBeUndefined();
      expect(headersFor(file, path).some(([name]) => name === "Content-Security-Policy"), path).toBe(true);
    }
    expect(patternMatches("/stories/:series/worlds/*", "/stories/a/b/worlds/x.spz")).toBe(false);
  });

  test("the powerful browser features the reader never uses are denied", () => {
    const denied = headers().get("permissions-policy")!;
    for (const feature of ["camera", "microphone", "geolocation", "payment", "usb"]) {
      expect(denied).toContain(`${feature}=()`);
    }
  });

  test("the source loads nothing the policy forbids: no inline script, no remote host, no eval", () => {
    const page = read("index.html");
    const scripts = [...page.matchAll(/<script\b[^>]*>/g)].map((match) => match[0]);
    expect(scripts.length).toBeGreaterThan(0);
    for (const tag of scripts) expect(tag).toMatch(/\ssrc="[^"h][^"]*"/);
    expect(page).not.toMatch(/<script\b(?![^>]*\ssrc=)[^>]*>\s*[^<\s]/);
    expect(page).not.toMatch(/\son\w+\s*=/);
    expect(page).not.toMatch(/(?:src|href)="https?:/);

    for (const path of files("src", ".ts")) {
      const code = read(path);
      expect(code, path).not.toMatch(/\bnew Function\(|(?<![.\w])(?<!private )eval\(|\bimportScripts\(|\b(?:window|globalThis)\.eval\b/);
      expect(code, path).not.toMatch(/\b(?:fetch|import)\(\s*["'`]https?:/);
      expect(code, path).not.toMatch(/\bnew (?:Worker|WebSocket|EventSource)\(/);
    }
    for (const path of files("src", ".css")) {
      const css = read(path);
      expect(css, path).not.toMatch(/@import|url\(\s*["']?(?:https?:|\/\/)/);
    }
  });
});
