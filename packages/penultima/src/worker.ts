import { TABS_PER_DAY, handle } from "./app.ts";
import { HOURLY, connect } from "./bot.ts";
import { daily } from "./daily.ts";
import { watch } from "./spend.ts";
import type { Env, Later } from "./types.ts";

export { Live } from "./live.ts";

export default {
  fetch: (request: Request, env: Env, later: Later) => handle(request, env, later),
  /** `HOURLY` keeps the bot connected and watches the free plan; the other time in `wrangler.toml` is the daily task. */
  scheduled: (event: { scheduledTime: number; cron?: string }, env: Env) =>
    event.cron === HOURLY ? Promise.all([connect(env), watch(env, Math.floor(event.scheduledTime / 1000))]) : daily(env, Math.floor(event.scheduledTime / 1000), TABS_PER_DAY),
};
