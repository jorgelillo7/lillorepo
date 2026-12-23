import { handle } from "./app.ts";
import type { Env, Later } from "./types.ts";

export { Live } from "./live.ts";

export default {
  fetch: (request: Request, env: Env, later: Later) => handle(request, env, later),
};
