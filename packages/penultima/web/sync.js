// Talks to the API of one table. A tap counts only once the server has answered. Changes made by
// others arrive on a socket; while there is none, the page asks for them, often only while
// something is going on, so a long day without sockets stays inside the free plan too.

const SECOND = 1000;
const TIMEOUT = 8 * SECOND;
const PING = 20 * SECOND;
/** An answer to a ping takes a moment; after this the socket is taken for dead. */
const PONG = 6 * SECOND;
/**
 * The answer to each ping says which version the table is at, so a change lost on the way is noticed
 * there. The page still asks now and then, for a change that never got to the table's object.
 */
const CHECK = 5 * 60 * SECOND;
const LONGEST_RETRY = 2 * 60 * SECOND;

/** Without a socket: how long to wait before asking again, by what is going on and for how long nothing has changed. */
export function pace(open, quiet) {
  if (quiet > 3 * 60 * 60 * SECOND) return null;
  if (quiet > 30 * 60 * SECOND) return 60 * SECOND;
  if (quiet > 5 * 60 * SECOND) return 15 * SECOND;
  return open ? 5 * SECOND : 8 * SECOND;
}

/** How long to wait before asking again: with a socket `alive` it only makes sure nothing was lost. */
export function wait(open, quiet, alive) {
  const rest = pace(open, quiet);
  if (rest === null || !alive) return rest;
  return Math.max(rest, CHECK);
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
 * What a page knows after an answer. The table (`shared`, with its version) and who I am in it
 * (`mine`, with the version that said so) are kept apart, since a socket brings only the first and
 * an answer can come later than newer news.
 */
export function merge(known, answer, personal) {
  const { me, bell, ...table } = answer;
  const shared = !known || table.v > known.shared.v ? table : known.shared;
  const mine = personal && (!known || table.v >= known.mine.v) ? { v: table.v, me, bell } : known.mine;
  const same = known && shared === known.shared && mine.me === known.mine.me && mine.bell === known.mine.bell;
  return same ? known : { shared, mine };
}

/**
 * A socket that keeps itself open: it notices when it has died, which on a phone happens without
 * a word, and tries again, each time later.
 */
function wire(url, onChange, onVersion, onDown) {
  let socket = null;
  let beat = 0;
  let limit = 0;
  let again = 0;
  let failures = 0;
  let alive = false;

  function open() {
    clearTimeout(again);
    again = 0;
    if (socket || !("WebSocket" in globalThis)) return;
    const mine = new WebSocket(url);
    socket = mine;
    const dead = () => {
      if (socket !== mine) return;
      const was = alive;
      close();
      again = setTimeout(open, Math.min(LONGEST_RETRY, 2 ** failures++ * SECOND) * (0.5 + Math.random()));
      if (was) onDown();
    };
    const pulse = () => {
      mine.send("ping");
      limit = setTimeout(dead, PONG);
      beat = setTimeout(pulse, PING);
    };
    let beats = 0;
    mine.onopen = () => {
      alive = true;
      pulse();
    };
    mine.onmessage = ({ data }) => {
      clearTimeout(limit);
      if (data.startsWith("{")) return onChange(JSON.parse(data));
      // One that opens and dies at once does not count as working, or it would be tried without a rest.
      if (++beats === 2) failures = 0;
      // The table's version as its object knows it, or a bare "pong" from one that has not been told.
      onVersion(Number(data), beats === 1);
    };
    mine.onclose = mine.onerror = dead;
  }

  function close() {
    clearTimeout(beat);
    clearTimeout(limit);
    clearTimeout(again);
    again = 0;
    alive = false;
    const old = socket;
    socket = null;
    old?.close();
  }

  return { open, close, alive: () => alive, waiting: () => again !== 0 };
}

/**
 * Follows a table. `onState` gets every new state, `onGone` runs if the table is deleted and
 * `onSignal` says whether the last request arrived.
 */
export function follow(token, onState, onGone, onSignal) {
  const path = `/api/m/${token}`;
  let known = null;
  let state = null;
  let changed = Date.now();
  let timer = 0;
  let asking = false;
  /** Asked for while another question was on its way, which may have been answered too soon. */
  let askAgain = false;
  let ended = false;
  let spent = false;

  /** The highest version an answer to a ping has said, and the highest asked for because of it. */
  let ahead = 0;
  let asked = 0;

  /** Asks once for a version this page has not heard. */
  const catchUp = () => {
    if (ended || spent || ahead <= Math.max(state?.v ?? 0, asked)) return false;
    asked = ahead;
    poll();
    return true;
  };

  const take = (answer, personal = true) => {
    const next = answer ? merge(known, answer, personal) : known;
    if (next === known) return;
    known = next;
    state = { ...known.shared, me: known.mine.me, bell: known.mine.bell };
    changed = Date.now();
    onState(state);
  };

  const socket = wire(
    `${location.origin.replace("http", "ws")}${path}/live`,
    // What everybody gets does not say who I am.
    (shared) => known && take(shared, false),
    (version, first) => {
      // Told nothing, something may have changed before the socket opened.
      if (!Number.isFinite(version)) return first && poll();
      ahead = Math.max(ahead, version);
      // Up to date, with a socket that works: the question planned while there was none can wait.
      if (!asking && !catchUp() && first) plan();
    },
    () => poll(),
  );

  const plan = () => {
    clearTimeout(timer);
    if (ended || document.hidden) return;
    const rest = wait(state?.rounds.at(-1)?.state === "open", Date.now() - changed, socket.alive());
    // Nothing for hours: a page left on screen lets go until somebody comes back to it.
    if (rest === null) return socket.close();
    timer = setTimeout(poll, spent ? 10 * 60 * SECOND : rest);
  };

  async function poll() {
    if (asking) {
      askAgain = true;
      return;
    }
    asking = true;
    let arrived = false;
    try {
      take(await ask(`${path}?v=${state?.v ?? 0}`));
      spent = false;
      arrived = true;
      onSignal(true);
    } catch (error) {
      // The next answer to a ping asks again for what this one did not bring.
      asked = 0;
      spent = error.reason === "day-over";
      if (error.reason === "table") {
        ended = true;
        socket.close();
        onGone();
      } else onSignal(false, error.reason);
    } finally {
      asking = false;
      if (askAgain && !ended) {
        askAgain = false;
        poll();
      } else if (!arrived || !catchUp()) plan();
    }
  }

  const wake = (event) => {
    if (document.hidden) {
      socket.close();
      return clearTimeout(timer);
    }
    changed = Math.max(changed, Date.now() - 4 * 60 * SECOND);
    if (state && !ended) {
      // A socket from before the network changed looks open and hears nothing.
      if (event.type === "online") socket.close();
      socket.open();
      poll();
    }
  };
  document.addEventListener("visibilitychange", wake);
  // The service worker says a round was called: no need to wait for the next question.
  navigator.serviceWorker?.addEventListener("message", () => state && !document.hidden && poll());
  window.addEventListener("online", wake);
  window.addEventListener("pageshow", (event) => event.persisted && wake(event));

  const post = async (where, body) => {
    const answer = await ask(path + where, body).catch((error) => {
      // Refused, because the table is not what this page thinks: it asks how it is now.
      if (!["offline", "busy", "table", "day-over"].includes(error.reason)) poll();
      throw error;
    });
    onSignal(true);
    take(answer);
    // One that is refused keeps its own rests between tries, however many taps there are.
    if (!document.hidden && !socket.waiting()) socket.open();
    plan();
    return answer;
  };

  return {
    /** The first read; it fails when the table does not exist. */
    async start() {
      const first = await ask(`${path}?v=0`);
      take(first);
      if (!document.hidden) socket.open();
      plan();
    },
    join: (body) => post("/join", body),
    act: (action) => post("/act", action),
  };
}
