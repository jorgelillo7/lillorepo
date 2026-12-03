// @vitest-environment happy-dom
import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";
import { routeOf } from "../src/app/rooms.ts";
import type { SeriesEntry } from "../src/contract.ts";

const page = readFileSync("index.html", "utf8");

const entry = (id: string, ...chapters: string[]): SeriesEntry => ({
  id,
  title: id,
  carry: null,
  about: [],
  credits: [],
  game: {},
  chapters: chapters.map((c) => ({ id: c, title: c, draft: false })),
});

describe("the reader's page", () => {
  test("every control of the page has a name, and the sound switch says whether it is pressed", () => {
    document.documentElement.innerHTML = page.slice(page.indexOf("<head>"));
    const controls = [...document.querySelectorAll<HTMLElement>("button")];
    expect(controls.length).toBeGreaterThan(8);
    // Three are named when they are filled: the status, the next chapter, and a thing's choices.
    const filledLater = ["bar-status", "subs-next-chapter"];
    for (const c of controls) {
      if (filledLater.includes(c.id)) continue;
      expect(c.getAttribute("aria-label") || c.textContent!.trim(), c.outerHTML).toBeTruthy();
      expect(c.getAttribute("type"), c.outerHTML).toBe("button");
    }
    expect(document.getElementById("mute")!.getAttribute("aria-pressed")).toBe("false");
    for (const nav of document.querySelectorAll("nav")) expect(nav.getAttribute("aria-label")).toBeTruthy();
    expect(document.querySelectorAll("main")).toHaveLength(1);
    // What a reader of the screen is told is text and buttons: the canvas is not announced.
    expect(document.getElementById("world")!.getAttribute("aria-hidden")).toBe("true");
    expect(document.querySelector("progress")!.labels.length).toBe(1);
  });

  test("the page does not turn zoom off, and is not hidden from search", () => {
    const viewport = /<meta name="viewport" content="([^"]*)"/.exec(page)![1];
    expect(viewport).not.toMatch(/user-scalable|maximum-scale/);
    expect(page).not.toMatch(/noindex/);
  });

  test("a link to a chapter opens that chapter, and anything else the title", () => {
    const library = [entry("samantha", "01", "02"), entry("other", "01")];
    expect(routeOf("#/samantha/02", library)).toEqual({ series: library[0], chapter: "02" });
    expect(routeOf("#/other/01", library)).toEqual({ series: library[1], chapter: "01" });
    for (const hash of ["", "#/", "#/samantha", "#/samantha/09", "#/capitulos/samantha", "#/nobody/01"]) {
      expect(routeOf(hash, library), hash).toEqual({ series: library[0] });
    }
    expect(routeOf("#/other", library)).toEqual({ series: library[1] });
    expect(routeOf("#/samantha/01", [])).toBeNull();
  });
});
