import { handle } from "./app.ts";
import type { Env } from "./types.ts";

export default {
  fetch: (request: Request, env: Env) => handle(request, env),
};
