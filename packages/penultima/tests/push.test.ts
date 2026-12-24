import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { pushAddress } from "../src/push.ts";
import { ORIGIN, environment, phone } from "./support.ts";

const GOOGLE = "https://fcm.googleapis.com/fcm/send/";
const APPLE = "https://web.push.apple.com/";

let world: ReturnType<typeof environment>;
let ana: ReturnType<typeof phone>;
let beto: ReturnType<typeof phone>;
let token: string;
let publicKey: CryptoKey;
const rung = vi.fn(async (_address: string, _init: RequestInit) => new Response(null, { status: 201 }));

beforeEach(async () => {
  vi.stubGlobal("fetch", rung);
  world = environment();
  const pair = (await crypto.subtle.generateKey({ name: "ECDSA", namedCurve: "P-256" }, true, ["sign", "verify"])) as CryptoKeyPair;
  publicKey = pair.publicKey;
  world.env.VAPID_KEY = JSON.stringify(await crypto.subtle.exportKey("jwk", pair.privateKey));
  ana = phone(world.env);
  beto = phone(world.env);
  token = (await (await ana.send("/api/m", { name: "Ana" })).json()).token;
  await beto.send(`/api/m/${token}/join`, { name: "Beto" });
  await ana.act(token, "bell", { address: `${GOOGLE}ana` });
  await beto.act(token, "bell", { address: `${APPLE}beto` });
});

afterEach(() => {
  vi.unstubAllGlobals();
  rung.mockClear();
});

const addresses = () => rung.mock.calls.map(([address]) => address);

test("a round rings the phones that asked for it, but not the one that called it", async () => {
  await ana.act(token, "call", { after: 0 });
  expect(addresses()).toEqual([`${APPLE}beto`]);
  await beto.act(token, "call", { after: 0 });
  await beto.act(token, "pick", { round: 1, person: 2, d: "cana" });
  expect(rung).toHaveBeenCalledTimes(1);
});

test("the notification is empty and signed for its push service", async () => {
  await ana.act(token, "call", { after: 0 });
  const [, init] = rung.mock.calls[0];
  expect(init.body).toBeUndefined();
  // Apple refuses a push with a Topic.
  expect(Object.keys(init.headers as object)).not.toContain("Topic");
  const [, jwt, key] = (init.headers as Record<string, string>).Authorization.match(/^vapid t=(.+), k=(.+)$/)!;
  const [head, claims, signature] = jwt.split(".");
  expect(JSON.parse(Buffer.from(claims, "base64url").toString())).toMatchObject({ aud: "https://web.push.apple.com", sub: ORIGIN });
  const signed = new TextEncoder().encode(`${head}.${claims}`);
  expect(await crypto.subtle.verify({ name: "ECDSA", hash: "SHA-256" }, publicKey, Buffer.from(signature, "base64url"), signed)).toBe(true);
  expect(Buffer.from(key, "base64url")).toEqual(Buffer.from((await crypto.subtle.exportKey("raw", publicKey)) as ArrayBuffer));
});

test("whoever left or no longer wants it is not rung", async () => {
  await beto.act(token, "bell", { address: null });
  await ana.act(token, "call", { after: 0 });
  await ana.act(token, "void", { round: 1 });
  await beto.act(token, "bell", { address: `${APPLE}beto` });
  await beto.act(token, "gone", { person: 2, gone: true });
  await ana.act(token, "call", { after: 1 });
  expect(rung).not.toHaveBeenCalled();
});

test("an address that no longer exists is forgotten, and one that fails does not stop the round", async () => {
  rung.mockResolvedValueOnce(new Response(null, { status: 410 }));
  await ana.act(token, "call", { after: 0 });
  const seen = await (await beto.send(`/api/m/${token}`)).json();
  expect([seen.bell, seen.rounds.length]).toEqual([false, 1]);
  await beto.act(token, "bell", { address: `${APPLE}beto` });
  await ana.act(token, "void", { round: 1 });
  rung.mockRejectedValueOnce(new Error("down"));
  expect((await ana.act(token, "call", { after: 1 })).rounds).toHaveLength(2);
});

test("a page is told whether it is rung, never the address of anybody", async () => {
  const body = await (await beto.send(`/api/m/${token}`)).text();
  expect(JSON.parse(body).bell).toBe(true);
  expect(body).not.toContain("push.apple.com");
});

test("a push refused is logged with its reason, not with the address", async () => {
  const log = vi.spyOn(console, "warn").mockImplementation(() => {});
  rung.mockResolvedValueOnce(new Response('{"reason":"BadWebPushTopic"}', { status: 400 }));
  await ana.act(token, "call", { after: 0 });
  expect(log.mock.calls).toEqual([["push refused", "web.push.apple.com", 400, '{"reason":"BadWebPushTopic"}']]);
  log.mockRestore();
});

test("a phone is rung once a round, whoever it answers for", async () => {
  const caro = phone(world.env);
  await caro.send(`/api/m/${token}/join`, { name: "Caro" });
  await caro.act(token, "bell", { address: `${APPLE}beto` });
  await ana.act(token, "call", { after: 0 });
  expect(addresses()).toEqual([`${APPLE}beto`]);
});

test("a signing key that is not one rings nobody, and does not stop the round or reach the log", async () => {
  const log = vi.spyOn(console, "error").mockImplementation(() => {});
  world.env.VAPID_KEY = "secret-pasted-wrong";
  expect((await ana.act(token, "call", { after: 0 })).rounds).toHaveLength(1);
  expect(rung).not.toHaveBeenCalled();
  expect(JSON.stringify(log.mock.calls)).not.toContain("secret");
  log.mockRestore();
});

test("only the browsers' own push services are taken as an address", async () => {
  for (const good of [`${GOOGLE}x`, `${APPLE}x`, "https://updates.push.services.mozilla.com/wpush/v2/x", "https://wns2-db5p.notify.windows.com/w/?token=xxx"]) {
    expect(pushAddress(good), good).not.toBeNull();
  }
  for (const bad of ["http://fcm.googleapis.com/x", "https://evil.test/", "https://fcm.googleapis.com.evil.test/", "https://fcm.googleapis.com:8443/", "https://a@fcm.googleapis.com/", "https://evilpush.apple.com/", "https://a1.push.apple.com/x", "https://169.254.169.254/", "", 7, `${GOOGLE}${"x".repeat(1100)}`]) {
    expect(pushAddress(bad), String(bad).slice(0, 60)).toBeNull();
  }
  expect(await beto.act(token, "bell", { address: "https://evil.test/" })).toEqual({ error: "address" });
});
