// @vitest-environment happy-dom
import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";
import { titleLength } from "../src/app/dom.ts";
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

describe("the title screen", () => {
  test("the title screen has the site's imprint and a place for each thing a series says", () => {
    document.documentElement.innerHTML = page.slice(page.indexOf("<head>"));
    const title = document.getElementById("title")!;
    expect(title.querySelector(".title-imprint")!.textContent!.trim()).toBe("Historias");
    expect(title.querySelector(".title-imprint svg")!.getAttribute("aria-hidden")).toBe("true");
    for (const id of ["title-name", "title-byline", "title-tagline", "title-primary", "title-menu", "title-warning", "title-tip"]) {
      expect(title.querySelector(`#${id}`), id).not.toBeNull();
    }
    expect(title.getAttribute("aria-labelledby")).toBe("title-name");
    expect(document.querySelectorAll("h1")).toHaveLength(1);
  });

  test("a longer series title is set smaller", () => {
    expect(titleLength("Samantha")).toBe("short");
    expect(titleLength("  Samantha  ")).toBe("short");
    expect(titleLength("La casa del faro")).toBe("medium");
    expect(titleLength("La casa de los relojes parados")).toBe("long");
  });
});

describe("the site on a home screen", () => {
  const manifest = JSON.parse(readFileSync("public/manifest.webmanifest", "utf8")) as {
    id: string;
    name: string;
    short_name: string;
    display: string;
    orientation: string;
    icons: { src: string; sizes: string; type: string; purpose: string }[];
  };
  /** A PNG states its width and height in its first chunk. */
  const pngSize = (file: string) => {
    const bytes = readFileSync(file);
    return `${bytes.readUInt32BE(16)}x${bytes.readUInt32BE(20)}`;
  };

  test("the page links the site's manifest and touch icon, whatever series it holds", () => {
    expect(page).toContain('<link rel="manifest" href="/manifest.webmanifest" />');
    expect(page).toContain('<link rel="apple-touch-icon" href="/apple-touch-icon.png" />');
    expect(pngSize("public/apple-touch-icon.png")).toBe("180x180");
    // The page's own title names the series when there is one; the icon's label must not.
    expect(page).toContain('<meta name="apple-mobile-web-app-title" content="Historias" />');
  });

  test("the manifest names the site, has a stable id and opens full screen in landscape", () => {
    expect(manifest).toMatchObject({ id: "/", name: "Historias", short_name: "Historias", display: "fullscreen", orientation: "landscape" });
  });

  test("the manifest lists a 192 and a 512 px icon and a maskable one, each the size it says", () => {
    expect(manifest.icons.map((i) => `${i.sizes} ${i.purpose}`)).toEqual(["192x192 any", "512x512 any", "512x512 maskable"]);
    for (const icon of manifest.icons) {
      expect(icon.type).toBe("image/png");
      expect(pngSize(`public/${icon.src}`), icon.src).toBe(icon.sizes);
    }
  });
});
