// One of these per table: it holds the open pages' sockets and passes each change on to them.
// It keeps nothing: D1 has the table, and a page that hears nothing asks as before. With the
// Hibernation API it is only awake while there is something to pass on.

import type { LiveContext, LiveSocket } from "./types.ts";

declare const WebSocketPair: new () => { 0: LiveSocket; 1: LiveSocket };
declare const WebSocketRequestResponsePair: new (request: string, response: string) => unknown;

/** Pages open at once at one table: everybody's phone, some of them twice. */
export const SOCKETS = 60;

export class Live {
  readonly #context: LiveContext;

  constructor(context: LiveContext) {
    this.#context = context;
    // Answered by the runtime, without waking this object.
    context.setWebSocketAutoResponse(new WebSocketRequestResponsePair("ping", "pong"));
  }

  /** A page that wants to listen (an upgrade), or the Worker with a change to pass on (a POST). */
  async fetch(request: Request): Promise<Response> {
    if (request.method === "POST") {
      const change = await request.text();
      for (const socket of this.#context.getWebSockets()) {
        try {
          socket.send(change);
        } catch {
          // Already gone: its page asks again when it comes back.
        }
      }
      return new Response(null, { status: 204 });
    }
    if (this.#context.getWebSockets().length >= SOCKETS) return new Response(null, { status: 503 });
    const { 0: page, 1: ours } = new WebSocketPair();
    this.#context.acceptWebSocket(ours);
    return new Response(null, { status: 101, webSocket: page } as ResponseInit);
  }

  /** Pages say nothing but "ping", which never gets here. */
  webSocketMessage(): void {}

  webSocketClose(socket: LiveSocket, code: number): void {
    // 1005 and 1006 are how a browser reports no code at all, and cannot be sent back.
    socket.close(code === 1005 || code === 1006 ? 1000 : code);
  }
}
