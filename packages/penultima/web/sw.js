// Shows the round that was called when the page is closed or the phone is locked. It keeps no
// copy of the site: without this file only the notifications are lost.

const TABLE = "/current-table";

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));

async function currentTable() {
  const kept = await caches.match(TABLE);
  return kept ? kept.text() : null;
}

/** Who calls the open round, or null when it cannot be known soon: the notification does not wait for a poor signal. */
async function caller(token) {
  try {
    const { rounds, people } = await (await fetch(`/api/m/${token}?v=0`, { signal: AbortSignal.timeout?.(4000) })).json();
    const round = rounds.at(-1);
    return round?.state === "open" ? people.find(({ id }) => id === round.by).name : null;
  } catch {
    return null;
  }
}

async function ring() {
  const pages = await self.clients.matchAll({ type: "window" });
  for (const page of pages) page.postMessage("round");
  const token = await currentTable();
  const name = token && (await caller(token));
  // A browser takes the permission away from a page that is rung and shows nothing.
  await self.registration.showNotification("🍻 ¡Otra ronda!", {
    body: name ? `La pide ${name}. ¿Qué quieres?` : "¿Qué quieres?",
    icon: "/icon-192.png",
    badge: "/badge-96.png",
    tag: "round",
    renotify: true,
    vibrate: [120, 60, 240],
    data: token ? `/m/${token}` : "/",
  });
}

self.addEventListener("push", (event) => event.waitUntil(ring()));

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const path = event.notification.data;
  event.waitUntil(
    self.clients.matchAll({ type: "window" }).then((pages) => {
      const page = pages.find(({ url }) => new URL(url).pathname === path);
      return page ? page.focus() : self.clients.openWindow(path);
    }),
  );
});
