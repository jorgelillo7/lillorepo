// One of these per table: it holds the open pages' sockets and passes each change on to them.
// It keeps nothing: D1 has the table, and a page that hears nothing asks as before. With the
// Hibernation API it is only awake while there is something to pass on.

import type { LiveContext, LiveSocket } from "./types.ts";

declare const WebSocketPair: new () => { 0: LiveSocket; 1: LiveSocket };
declare const WebSocketRequestResponsePair: new (request: string, response: string) => unknown;

/** Pages open at once at one table: everybody's phone, some of them twice. */
export const SOCKETS = 60;
/** A page says "ping" every 20 seconds: one silent for this long has gone without a word. */
const SILENT_MS = 2 * 60 * 1000;

export class Live {
  readonly #context: LiveContext;

  constructor(context: LiveContext) {
    this.#context = context;
    // Answered by the runtime, without waking this object. This runs again on every wake: a
    // version already there is kept.
    if (!context.getWebSocketAutoResponse()) this.#answer("pong");
  }

  #answer(text: string): void {
    this.#context.setWebSocketAutoResponse(new WebSocketRequestResponsePair("ping", text));
  }

  /** A ping is answered with the table's version. It only goes up: changes can get here out of order. */
  #raise(version: number): void {
    if (version > (Number(this.#context.getWebSocketAutoResponse()?.response) || 0)) this.#answer(String(version));
  }

  /** A page that wants to listen (an upgrade), or the Worker with a change to pass on (a POST). Both bring the version, `v`. */
  async fetch(request: Request): Promise<Response> {
    const version = Number(new URL(request.url).searchParams.get("v")) || 0;
    if (request.method === "POST" && !request.headers.has("Upgrade")) {
      const change = await request.text();
      for (const socket of this.#context.getWebSockets()) {
        try {
          socket.send(change);
        } catch {
          // Already gone: its page asks again when it comes back.
        }
      }
      this.#raise(version);
      return new Response(null, { status: 204 });
    }
    if (this.#room() <= 0) return new Response(null, { status: 503 });
    const { 0: page, 1: ours } = new WebSocketPair();
    this.#context.acceptWebSocket(ours);
    this.#raise(version);
    return new Response(null, { status: 101, webSocket: page } as ResponseInit);
  }

  /** How many more fit, once those that went without closing are let go. */
  #room(): number {
    const sockets = this.#context.getWebSockets();
    if (sockets.length < SOCKETS) return SOCKETS - sockets.length;
    const silent = sockets.filter((socket) => {
      const last = this.#context.getWebSocketAutoResponseTimestamp(socket);
      return last === null || Date.now() - last.getTime() > SILENT_MS;
    });
    for (const socket of silent) socket.close(1001);
    return SOCKETS - sockets.length + silent.length;
  }

  /** Pages say nothing but "ping", which never gets here. */
  webSocketMessage(): void {}

  webSocketClose(socket: LiveSocket, code: number): void {
    // 1005 and 1006 are how a browser reports no code at all, and cannot be sent back.
    socket.close(code === 1005 || code === 1006 ? 1000 : code);
  }
}
