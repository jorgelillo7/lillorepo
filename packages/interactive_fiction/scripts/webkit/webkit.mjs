#!/usr/bin/env node
/**
 * Stands in for headless Chrome when Chrome will not start on this Mac: point
 * CHROME_PATH at this file and `npm run play`, `npm run verify` and `npm run deploy`
 * run in WebKit instead, unchanged. It answers the few DevTools methods
 * scripts/chrome.ts uses (evaluate, navigate, screenshot, size, click) over the
 * same port, with one WKWebView in `page` (page.swift, compiled here on first use
 * and again whenever the source is newer; `--build` only compiles it). Console errors
 * come back as exceptions.
 * macOS only; needs the Xcode command line tools for `swiftc`.
 */
import { createServer } from "node:http";
import { spawn, spawnSync } from "node:child_process";
import { createInterface } from "node:readline";
import { createRequire } from "node:module";
import { existsSync, statSync } from "node:fs";
// ws comes with the package's dev dependencies.
const { WebSocketServer } = createRequire(new URL("../../package.json", import.meta.url))("ws");

const source = new URL("./page.swift", import.meta.url).pathname;
const binary = new URL("./page", import.meta.url).pathname;
if (!existsSync(binary) || statSync(binary).mtimeMs < statSync(source).mtimeMs) {
  const built = spawnSync("swiftc", ["-O", source, "-o", binary], { stdio: "inherit" });
  if (built.status !== 0) process.exit(built.status ?? 1);
}
if (process.argv.includes("--build")) process.exit(0);
const port = Number(process.argv.find((a) => a.startsWith("--remote-debugging-port=")).split("=")[1]);
const kid = spawn(binary, { stdio: ["pipe", "pipe", "inherit"] });
let n = 0; const waiting = new Map(); let sock;
createInterface({ input: kid.stdout }).on("line", (l) => {
  const d = JSON.parse(l);
  if (d.error) sock?.send(JSON.stringify({ method: "Runtime.exceptionThrown", params: { exceptionDetails: { text: d.error } } }));
  else { waiting.get(d.id)?.(d); waiting.delete(d.id); }
});
const ask = (q) => new Promise((r) => { const id = ++n; waiting.set(id, r); kid.stdin.write(JSON.stringify({ id, ...q }) + "\n"); });
const does = {
  "Runtime.evaluate": async (p) => { const r = await ask({ do: "js", js: p.expression }); if (r.fault && !/unsupported type/.test(r.fault)) console.error("[evaluate]", r.fault, p.expression.slice(0, 160)); return { result: { value: r.value } }; },
  "Page.navigate": async (p) => { await ask({ do: "go", url: p.url }); return {}; },
  "Page.captureScreenshot": async () => ({ data: (await ask({ do: "shot" })).data }),
  "Emulation.setDeviceMetricsOverride": async (p) => { await ask({ do: "size", w: p.width, h: p.height }); return {}; },
  // The topmost element at the point gets the click, so a covered control fails as it would for a reader.
  "Input.dispatchMouseEvent": async (p) => { if (p.type === "mouseReleased") await ask({ do: "js", js: `document.elementFromPoint(${p.x}, ${p.y})?.click(); true` }); return {}; },
};
const http = createServer((q, s) => { s.setHeader("content-type", "application/json"); s.end(JSON.stringify(q.url === "/json/list" ? [{ type: "page", webSocketDebuggerUrl: `ws://127.0.0.1:${port}/page` }] : {})); });
new WebSocketServer({ server: http }).on("connection", (ws) => { sock = ws; ws.on("message", async (m) => { const d = JSON.parse(String(m)); ws.send(JSON.stringify({ id: d.id, result: (await does[d.method]?.(d.params)) ?? {} })); }); });
http.listen(port, "127.0.0.1");
for (const s of ["SIGTERM", "SIGINT"]) process.on(s, () => { kid.kill(); process.exit(0); });
kid.on("exit", () => process.exit(0));
