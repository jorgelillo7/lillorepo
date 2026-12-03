/**
 * Serves a built site as the host will: every file with the response headers
 * its `_headers` gives it, the Content-Security-Policy among them. `vite
 * preview` sends none of them, so a script the policy blocks would work in
 * every local check and fail only in production.
 *
 *   node scripts/serve.ts [port] [dir]     default: 4173, dist/
 */

import { existsSync, readFileSync, statSync } from "node:fs";
import { createServer, type Server } from "node:http";
import { extname, join, normalize } from "node:path";

const TYPES: Record<string, string> = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".json": "application/json",
  ".webmanifest": "application/manifest+json",
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".webp": "image/webp",
  ".avif": "image/avif",
  ".svg": "image/svg+xml",
  ".woff2": "font/woff2",
  ".wasm": "application/wasm",
  ".txt": "text/plain; charset=utf-8",
};

/** The blocks of a Cloudflare `_headers` file: a path pattern and the headers it adds. */
export function headerBlocks(headersFile: string): { pattern: string; headers: [string, string][] }[] {
  const blocks: { pattern: string; headers: [string, string][] }[] = [];
  for (const line of headersFile.split("\n")) {
    if (line.startsWith("#") || !line.trim()) continue;
    if (!/^\s/.test(line)) {
      blocks.push({ pattern: line.trim(), headers: [] });
      continue;
    }
    const at = line.indexOf(":");
    blocks[blocks.length - 1]?.headers.push([line.slice(0, at).trim(), line.slice(at + 1).trim()]);
  }
  return blocks;
}

/** Whether a `_headers` pattern covers a path: `*` is the rest of the path, `:name` one segment. */
export function patternMatches(pattern: string, path: string): boolean {
  const source = pattern
    .split(/(\*|:[A-Za-z]\w*)/)
    .map((part) => (part === "*" ? ".*" : part.startsWith(":") ? "[^/]+" : part.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")))
    .join("");
  return new RegExp(`^${source}$`).test(path);
}

/** The headers a path is served with: those of every block whose pattern covers it. */
export function headersFor(headersFile: string, path: string): [string, string][] {
  return headerBlocks(headersFile).flatMap((b) => (patternMatches(b.pattern, path) ? b.headers : []));
}

/** Serve `dir` on `port` with its `_headers`; resolves once it listens. */
export function serve(dir: string, port: number): Promise<Server> {
  const headersFile = existsSync(join(dir, "_headers")) ? readFileSync(join(dir, "_headers"), "utf8") : "";
  const server = createServer((req, res) => {
    const path = decodeURIComponent(new URL(req.url ?? "/", "http://localhost").pathname);
    let file = join(dir, normalize(path));
    if (!file.startsWith(dir)) {
      res.writeHead(403).end();
      return;
    }
    if (existsSync(file) && statSync(file).isDirectory()) file = join(file, "index.html");
    if (!existsSync(file)) {
      res.writeHead(404).end("Not found");
      return;
    }
    // The host sends HSTS over HTTPS only; over plain HTTP here it would mean nothing.
    for (const [name, value] of headersFor(headersFile, path)) if (name.toLowerCase() !== "strict-transport-security") res.setHeader(name, value);
    res.setHeader("Content-Type", TYPES[extname(file).toLowerCase()] ?? "application/octet-stream");
    res.setHeader("Content-Length", statSync(file).size);
    res.end(readFileSync(file));
  });
  return new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(port, "127.0.0.1", () => resolve(server));
  });
}

if (import.meta.url === `file://${process.argv[1]}`) {
  const port = Number(process.argv[2] ?? 4173);
  const dir = process.argv[3] ?? new URL("../dist", import.meta.url).pathname;
  await serve(dir, port);
  console.log(`Serving ${dir} with its _headers at http://127.0.0.1:${port}/`);
}
