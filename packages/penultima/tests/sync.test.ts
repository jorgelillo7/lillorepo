import { expect, test } from "vitest";
import { pace } from "../web/sync.js";

const MINUTE = 60_000;

test("the page asks often only while something is going on, and in the end stops", () => {
  expect(pace(true, 0)).toBeLessThan(pace(false, 0)!);
  const waits = [0, 6 * MINUTE, 31 * MINUTE].map((quiet) => pace(false, quiet)!);
  expect(waits).toEqual([...waits].sort((a, b) => a - b));
  expect(pace(true, 200 * MINUTE)).toBeNull();
});
