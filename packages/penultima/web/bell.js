// "Tell me when somebody calls a round": the page's side of the notifications.

const PUBLIC_KEY = "BGeM7TiIU08jAHv7VHVAMWJHVVlxIWV4GZvBk9kgKIZwUvtFCy6gH0kibOxHYC-OHXhrmpvsvIKCUeQ7vrMNG48";
const TABLE = "/current-table";

export const canRing = "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
/** An iPhone or an iPad, which says it is a Mac, rings only for a page on its home screen. */
export const needsHomeScreen = !canRing && (/iPhone|iPad/.test(navigator.userAgent) || (/Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1));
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
  const kept = await pushManager.getSubscription();
  if (kept && madeWithThisKey(kept)) return kept.endpoint;
  await kept?.unsubscribe();
  return (await pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyBytes() })).endpoint;
}

/** One made with a key since replaced would never ring. */
function madeWithThisKey(subscription) {
  const theirs = subscription.options?.applicationServerKey;
  if (!theirs) return true;
  const ours = keyBytes();
  return new Uint8Array(theirs).every((byte, i) => byte === ours[i]);
}

/** Stops the notifications of every table: the address itself is given up. */
export async function forgetAddress() {
  const registration = await navigator.serviceWorker.getRegistration();
  await (await registration?.pushManager.getSubscription())?.unsubscribe();
}

/** Takes the notification away once the round has been answered. */
export async function hushBell() {
  if (!allowed()) return;
  const registration = await navigator.serviceWorker.getRegistration();
  for (const shown of (await registration?.getNotifications({ tag: "round" })) ?? []) shown.close();
}
