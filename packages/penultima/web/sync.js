// Talks to the API of one table. A tap counts only once the server has answered, and the page
// asks for news often only while a round is open, so a long day stays inside the free plan.

const SECOND = 1000;
const TIMEOUT = 8 * SECOND;

/** How long to wait before asking again, by what is going on and how long nothing has changed. */
export function pace(open, quiet) {
  if (quiet > 3 * 60 * 60 * SECOND) return null;
  if (quiet > 30 * 60 * SECOND) return 60 * SECOND;
  if (quiet > 5 * 60 * SECOND) return 15 * SECOND;
  return open ? 5 * SECOND : 8 * SECOND;
}

export class Failed extends Error {
  /** @param {string} reason `offline` when the server never answered */
  constructor(reason) {
    super(reason);
    this.reason = reason;
  }
}

async function ask(path, body) {
  let response;
  try {
    response = await fetch(path, {
      method: body ? "POST" : "GET",
      headers: body ? { "Content-Type": "application/json" } : {},
      body: body ? JSON.stringify(body) : undefined,
      // Safari before 16 has no timeout signal: there a request ends when the browser gives up.
      signal: AbortSignal.timeout?.(TIMEOUT),
    });
  } catch {
    throw new Failed("offline");
  }
  if (response.status === 204) return null;
  const answer = await response.json().catch(() => null);
  // Cloudflare's own refusal, not the Worker's: the day's free requests are spent.
  if (response.status === 429 && !answer) throw new Failed("day-over");
  if (!response.ok || !answer) throw new Failed(answer?.error ?? "offline");
  return answer;
}

/** A table as it is now, read once. */
export const glance = (token) => ask(`/api/m/${token}?v=0`);

export const openTable = (name) => ask("/api/m", { name });

/**
 * Follows a table. `onState` gets every new state, `onGone` runs if the table is deleted and
 * `onSignal` says whether the last request arrived.
 */
export function follow(token, onState, onGone, onSignal) {
  const path = `/api/m/${token}`;
  let state = null;
  let changed = Date.now();
  let timer = 0;
  let asking = false;
  let ended = false;
  let spent = false;

  const take = (next) => {
    // Answers can arrive out of order: an older one never replaces a newer one.
    if (next && (!state || next.v > state.v || next.me !== state.me)) {
      state = next;
      changed = Date.now();
      onState(state);
    }
  };

  const plan = () => {
    clearTimeout(timer);
    const wait = spent ? 10 * 60 * SECOND : pace(state?.rounds.at(-1)?.state === "open", Date.now() - changed);
    if (!ended && !document.hidden && wait !== null) timer = setTimeout(poll, wait);
  };

  async function poll() {
    if (asking) return;
    asking = true;
    try {
      take(await ask(`${path}?v=${state?.v ?? 0}`));
      spent = false;
      onSignal(true);
    } catch (error) {
      spent = error.reason === "day-over";
      if (error.reason === "table") {
        ended = true;
        onGone();
      } else onSignal(false, error.reason);
    } finally {
      asking = false;
      plan();
    }
  }

  const wake = () => {
    if (document.hidden) return clearTimeout(timer);
    changed = Math.max(changed, Date.now() - 4 * 60 * SECOND);
    if (state) poll();
  };
  document.addEventListener("visibilitychange", wake);
  // The service worker says a round was called: no need to wait for the next question.
  navigator.serviceWorker?.addEventListener("message", () => state && poll());
  window.addEventListener("online", wake);
  window.addEventListener("pageshow", wake);

  const post = async (where, body) => {
    const answer = await ask(path + where, body);
    onSignal(true);
    take(answer);
    plan();
    return answer;
  };

  return {
    /** The first read; it fails when the table does not exist. */
    async start() {
      const first = await ask(`${path}?v=0`);
      take(first);
      plan();
    },
    join: (body) => post("/join", body),
    act: (action) => post("/act", action),
  };
}
