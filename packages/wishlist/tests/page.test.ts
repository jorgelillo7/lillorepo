import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";

const page = readFileSync(new URL("../web/index.html", import.meta.url), "utf8");

describe("the list page", () => {
  test("the list page says the gifts are only a guide", () => {
    const header = page.slice(page.indexOf('<header class="hero">'), page.indexOf("</header>"));
    expect(header).toContain("La lista es solo una guía");
    expect(header).toContain("No hace falta que sea la misma marca ni el mismo modelo");
    expect(header).toContain("personaje");
  });
});
