import { describe, expect, test } from "vitest";
// @ts-expect-error: a plain browser module without types
import { backAt, canRetry, failureKind, messageFor, refusal } from "../web/failure.js";

// Cloudflare's free plan counts its day in UTC, so the hour the list comes back is
// 00:00 UTC seen from the visitor's own clock.
const WINTER = new Date("2026-12-24T12:00:00Z");
const SUMMER = new Date("2026-07-01T12:00:00Z");

describe("when a spent day starts again", () => {
  test("is 00:00 UTC in the phone's own time, said the way Spanish says an hour", () => {
    expect(backAt(WINTER, "Europe/Madrid")).toBe("la 1:00");
    expect(backAt(SUMMER, "Europe/Madrid")).toBe("las 2:00");
    expect(backAt(WINTER, "Atlantic/Canary")).toBe("las 0:00");
    expect(backAt(WINTER, "America/Mexico_City")).toBe("las 18:00");
    expect(backAt(WINTER, "Asia/Kolkata")).toBe("las 5:30");
  });

  test("is the next midnight, also a minute before it and a minute after it", () => {
    expect(backAt(new Date("2026-12-24T23:59:00Z"), "UTC")).toBe("las 0:00");
    expect(backAt(new Date("2026-12-25T00:01:00Z"), "UTC")).toBe("las 0:00");
  });
});

describe("what kind of failure an answer is", () => {
  test("a 429 is the day's spent requests: the Worker never answers 429 itself", () => {
    expect(failureKind(429)).toBe("quota");
  });

  test("no answer at all is no connection", () => {
    expect(failureKind(null)).toBe("offline");
  });

  test("any other refusal is the server not answering well", () => {
    for (const status of [500, 502, 503, 404]) expect(failureKind(status)).toBe("server");
  });
});

describe("what the page says", () => {
  const at = { now: WINTER, timeZone: "Europe/Madrid" };

  test("a spent day says when the list is back, and does not blame the connection", () => {
    for (const what of ["list", "claims", "save"]) {
      const text = messageFor(what, "quota", at);
      expect(text).toContain("la 1:00");
      expect(text).not.toMatch(/conexión/);
    }
  });

  test("a gift list that cannot read the reservations says nothing can be reserved", () => {
    for (const kind of ["quota", "offline", "server"]) {
      expect(messageFor("claims", kind, at)).toContain("no se puede reservar ninguno");
    }
  });

  test("a lost connection and a failing server are told apart", () => {
    for (const what of ["list", "claims", "save"]) {
      expect(messageFor(what, "offline", at)).toMatch(/conexión/);
      expect(messageFor(what, "server", at)).not.toMatch(/conexión/);
      expect(messageFor(what, "offline", at)).not.toBe(messageFor(what, "server", at));
    }
  });

  test("a failed save says it was not saved, never that it was", () => {
    for (const kind of ["quota", "offline", "server"]) {
      expect(messageFor("save", kind, at)).toMatch(/no se ha guardado/i);
    }
  });

  test("only a list or reservations that can load again offer a retry button", () => {
    expect(canRetry("list", "offline")).toBe(true);
    expect(canRetry("claims", "server")).toBe(true);
    expect(canRetry("list", "quota")).toBe(false);
    expect(canRetry("claims", "quota")).toBe(false);
    expect(canRetry("save", "server")).toBe(false);
  });
});

describe("a change the Worker refuses", () => {
  test("a gift that left the list says so and asks for the list again; the rest only for who has what", () => {
    expect(refusal("gift")).toEqual({ message: "Ese regalo ya no está en la lista.", reload: true });
    expect(refusal("taken")).toMatchObject({ message: expect.stringContaining("acaba de reservarlo"), reload: false });
    expect(refusal("not-yours")).toMatchObject({ message: expect.stringContaining("otro móvil"), reload: false });
    expect(refusal(undefined)).toEqual({ message: messageFor("save", "server"), reload: false });
  });
});
