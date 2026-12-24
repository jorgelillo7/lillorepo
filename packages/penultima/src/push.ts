// Rings the phones of a table when a round is called, over Web Push. The message is empty: the
// phone asks the table what is new, so nothing about it reaches Google, Apple or Mozilla.

import type { Env, Tab } from "./types.ts";

/** The browsers' own push services. The Worker calls the address a page sends, so no other host is taken. */
const SERVICES = /^(?:fcm\.googleapis\.com|web\.push\.apple\.com|updates\.push\.services\.mozilla\.com|(?:[a-z0-9-]+\.)*notify\.windows\.com)$/;
const LONGEST = 1024;
/** Under the free plan's 50 outgoing requests for each one received. */
export const RINGS = 40;
const TTL_SECONDS = 10 * 60;
const TOKEN_SECONDS = 12 * 60 * 60;

/** A push address that may be kept, or null. */
export function pushAddress(value: unknown): string | null {
  if (typeof value !== "string" || value.length > LONGEST || !URL.canParse(value)) return null;
  const url = new URL(value);
  const plain = url.protocol === "https:" && !url.port && !url.username && !url.password;
  return plain && SERVICES.test(url.hostname) ? url.href : null;
}

/** The addresses to ring for the open round: who is here, has not answered and did not call it. */
export function toRing(tab: Tab): string[] {
  const round = tab.rounds.at(-1);
  if (round?.state !== "open") return [];
  const addresses = tab.people
    .filter((person) => !person.gone && person.id !== round.by && !round.picks[person.id])
    .flatMap((person) => person.seats.map((seat) => tab.bells?.[seat]))
    .filter((address) => address !== undefined);
  return [...new Set(addresses)].slice(0, RINGS);
}

const base64url = (bytes: Uint8Array) =>
  btoa(String.fromCharCode(...bytes)).replaceAll("+", "-").replaceAll("/", "_").replaceAll("=", "");
const encode = (value: unknown) => base64url(new TextEncoder().encode(JSON.stringify(value)));

/** The signature that tells a push service who sends (RFC 8292), good for one service. */
async function vapid(audience: string, site: string, key: CryptoKey, publicKey: string, time: number): Promise<string> {
  const text = `${encode({ typ: "JWT", alg: "ES256" })}.${encode({ aud: audience, exp: time + TOKEN_SECONDS, sub: site })}`;
  const signature = await crypto.subtle.sign({ name: "ECDSA", hash: "SHA-256" }, key, new TextEncoder().encode(text));
  return `vapid t=${text}.${base64url(new Uint8Array(signature))}, k=${publicKey}`;
}

/** The signing key and its public half, or null when the secret is not a key: its text is never logged. */
async function signingKey(secret: string): Promise<{ key: CryptoKey; publicKey: string } | null> {
  try {
    const jwk = JSON.parse(secret) as JsonWebKey;
    const key = await crypto.subtle.importKey("jwk", jwk, { name: "ECDSA", namedCurve: "P-256" }, false, ["sign"]);
    return { key, publicKey: base64url(Uint8Array.from([4, ...bytesOf(jwk.x), ...bytesOf(jwk.y)])) };
  } catch {
    console.error("VAPID_KEY is not a P-256 private key as a JWK: nobody is rung");
    return null;
  }
}

const bytesOf = (text = "") => Uint8Array.from(atob(text.replaceAll("-", "+").replaceAll("_", "/")), (c) => c.charCodeAt(0));

/**
 * Rings every address; returns the ones that no longer exist. One that fails is let go. The push
 * has no Topic header, since Apple refuses one that carries it.
 */
export async function ring(env: Env, addresses: string[], site: string, time: number): Promise<string[]> {
  if (!env.VAPID_KEY || !addresses.length) return [];
  const signing = await signingKey(env.VAPID_KEY);
  if (!signing) return [];
  const origins = [...new Set(addresses.map((address) => new URL(address).origin))];
  const signed = new Map(await Promise.all(origins.map(async (origin) => [origin, await vapid(origin, site, signing.key, signing.publicKey, time)] as const)));
  const dead = await Promise.all(
    addresses.map(async (address) => {
      try {
        const answer = await fetch(address, {
          method: "POST",
          redirect: "manual",
          headers: { Authorization: signed.get(new URL(address).origin)!, TTL: String(TTL_SECONDS), Urgency: "high" },
        });
        const { status } = answer;
        // Which service and why, never whose: the address stays out of the log.
        if (!answer.ok) console.warn("push refused", new URL(address).hostname, status, (await answer.text()).slice(0, 100));
        return status === 404 || status === 410 ? address : null;
      } catch {
        return null;
      }
    }),
  );
  return dead.filter((address) => address !== null);
}
