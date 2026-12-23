// "Tell me when somebody calls a round": the page's side of the notifications.

const PUBLIC_KEY = "BGeM7TiIU08jAHv7VHVAMWJHVVlxIWV4GZvBk9kgKIZwUvtFCy6gH0kibOxHYC-OHXhrmpvsvIKCUeQ7vrMNG48";
const TABLE = "/current-table";

export const canRing = "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
/** An iPhone rings only for a page on its home screen, and only there has the means to ask. */
export const needsHomeScreen = !canRing && /iPhone|iPad/.test(navigator.userAgent);
export const refused = () => canRing && Notification.permission === "denied";
export const allowed = () => canRing && Notification.permission === "granted";

const keyBytes = () => Uint8Array.from(atob(PUBLIC_KEY.replaceAll("-", "+").replaceAll("_", "/")), (c) => c.charCodeAt(0));

/** The table a notification opens: the last one visited. */
export async function rememberTable(token) {
  if (!canRing) return;
  const kept = await caches.open("table");
  await kept.put(TABLE, new Response(token));
}

/** Asks for permission if needed and returns the address to ring, or null if it was refused. */
export async function pushAddress() {
  if ((await Notification.requestPermission()) !== "granted") return null;
  await navigator.serviceWorker.register("/sw.js");
  const { pushManager } = await navigator.serviceWorker.ready;
  const subscription = (await pushManager.getSubscription()) ?? (await pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyBytes() }));
  return subscription.endpoint;
}

/** Takes the notification away once the round has been answered. */
export async function hushBell() {
  if (!allowed()) return;
  const registration = await navigator.serviceWorker.getRegistration();
  for (const shown of (await registration?.getNotifications({ tag: "round" })) ?? []) shown.close();
}
