import { handle } from "./app.ts";
import { daily } from "./daily.ts";
import type { Env, Later } from "./types.ts";

export { Live } from "./live.ts";

export default {
  fetch: (request: Request, env: Env, later: Later) => handle(request, env, later),
  scheduled: (event: { scheduledTime: number }, env: Env) => daily(env, Math.floor(event.scheduledTime / 1000)),
};
