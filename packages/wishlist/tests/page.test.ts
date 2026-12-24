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

  test("the alert is in the page from the start and not hidden, so a screen reader hears its text change", () => {
    // A live region that is shown rather than changed is not announced reliably.
    for (const file of ["index.html", "admin.html"]) {
      const html = readFileSync(new URL(`../web/${file}`, import.meta.url), "utf8");
      const alerts = html.match(/<p class="error"[^>]*>/g)!;
      expect(alerts.length).toBeGreaterThan(0);
      for (const alert of alerts) {
        expect(alert).toContain('role="alert"');
        expect(alert).not.toContain("hidden");
      }
    }
  });

  test("Enter in a sheet's text field saves: its first submit button is never the one that cancels", () => {
    // Enter presses a form's first submit button, whatever it says.
    let checked = 0;
    for (const file of ["index.html", "admin.html"]) {
      const html = readFileSync(new URL(`../web/${file}`, import.meta.url), "utf8");
      for (const [form] of html.matchAll(/<form method="dialog"[\s\S]*?<\/form>/g)) {
        if (!/<input (?![^>]*type="(?:file|checkbox)")/.test(form)) continue;
        const submit = form.match(/<button(?![^>]*type="button")[^>]*>/)![0];
        expect(submit).toMatch(/value="(confirm|save)"/);
        checked++;
      }
    }
    expect(checked).toBe(3);
  });

  test("every sheet has a name for a screen reader", () => {
    for (const file of ["index.html", "admin.html"]) {
      const html = readFileSync(new URL(`../web/${file}`, import.meta.url), "utf8");
      for (const [dialog] of html.matchAll(/<dialog[^>]*>/g)) {
        const id = dialog.match(/aria-labelledby="([^"]+)"/)![1];
        expect(html).toContain(`id="${id}"`);
      }
    }
  });

  test("an empty alert takes no room but is still drawn, since a region that appears is not announced like one that changes", () => {
    const css = readFileSync(new URL("../web/app.css", import.meta.url), "utf8");
    const empty = css.match(/\.error:empty\s*\{([^}]*)\}/)![1];
    expect(empty).not.toMatch(/display\s*:\s*none/);
    expect(empty).toMatch(/padding\s*:\s*0/);
    expect(empty).toMatch(/margin\s*:\s*0/);
  });

  test("the filters stay hidden until the list has loaded, so nothing offers to filter nothing", () => {
    expect(page).toMatch(/<search class="filters"[^>]*\shidden>/);
  });
});
