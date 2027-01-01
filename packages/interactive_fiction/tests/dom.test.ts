// @vitest-environment happy-dom
import { beforeEach, describe, expect, test, vi } from "vitest";

import { STATUS_MS, armed, openModal, showStatus } from "../src/app/dom.ts";
import { openStatus } from "../src/app/hud.ts";
import { chapterState, openChapters, openSheet } from "../src/app/panels.ts";

describe("the sheets and controls around the story", () => {
  beforeEach(() => {
    document.body.innerHTML = `<div id="app"></div>`;
  });

  test("a sheet opens as a modal dialog, and closing it removes it and gives focus back", () => {
    const opener = document.createElement("button");
    document.body.appendChild(opener);
    opener.focus();
    const dialog = document.createElement("dialog");
    dialog.innerHTML = `<form method="dialog"><button class="close" autofocus>Close</button></form>`;
    openModal(dialog);
    expect(dialog.isConnected).toBe(true);
    expect(dialog.open).toBe(true);
    dialog.close();
    expect(dialog.isConnected).toBe(false);
    expect(document.activeElement).toBe(opener);
  });

  test("where the browser lacks closedby, a press and release outside a light-dismiss sheet close it; one inside does not", () => {
    const dialog = document.createElement("dialog");
    dialog.setAttribute("closedby", "any");
    dialog.innerHTML = `<button class="close">Close</button>`;
    openModal(dialog);
    dialog.getBoundingClientRect = () => new DOMRect(100, 100, 200, 200);
    const at = (type: string, x: number) => dialog.dispatchEvent(new PointerEvent(type, { clientX: x, clientY: 150 }));
    at("pointerdown", 150);
    at("pointerup", 20);
    expect(dialog.open).toBe(true);
    at("pointerdown", 20);
    at("pointerup", 20);
    expect(dialog.isConnected).toBe(false);
  });

  test("the status sheet is a native dialog: named, light-dismissed, closed by a dialog form", () => {
    openStatus({}, { value: 1, label: "Pánico", level: "critical" }, ["Llave"]);
    const sheet = document.querySelector("dialog")!;
    expect(sheet.open).toBe(true);
    expect(sheet.getAttribute("aria-label")).toBe("Estado");
    expect(sheet.getAttribute("closedby")).toBe("any");
    expect(sheet.querySelector('form[method="dialog"] button[autofocus]')).not.toBeNull();
    expect(sheet.querySelector("[role=dialog], [aria-modal]")).toBeNull();
    sheet.close();
  });

  test("a panel is a modal dialog named by its heading; an action closes it and then runs", () => {
    vi.useFakeTimers();
    try {
      let ran = 0;
      const panel = openSheet("Capítulos", [document.createElement("p")], [{ label: "Empezar", run: () => ran++ }]);
      expect(panel.open).toBe(true);
      expect(document.getElementById(panel.getAttribute("aria-labelledby")!)!.textContent).toBe("Capítulos");
      expect(panel.getAttribute("closedby")).toBe("any");
      const [action, back] = [...panel.querySelectorAll<HTMLButtonElement>('form[method="dialog"] button')];
      expect(back.textContent).toBe("← Volver");
      action.click();
      panel.close();
      vi.runAllTimers();
      expect(ran).toBe(1);
      expect(panel.isConnected).toBe(false);
    } finally {
      vi.useRealTimers();
    }
  });

  test("closing a sheet after a setting redrew the page gives focus to the new copy of its opener", () => {
    document.getElementById("app")!.innerHTML = `<nav><button data-tool="settings" aria-label="Ajustes">⚙</button></nav>`;
    document.querySelector<HTMLElement>('[data-tool="settings"]')!.focus();
    const dialog = document.createElement("dialog");
    dialog.innerHTML = `<button class="close">Close</button>`;
    openModal(dialog);
    document.getElementById("app")!.innerHTML = `<nav><button data-tool="settings" aria-label="Ajustes">⚙</button></nav>`;
    dialog.close();
    expect(document.activeElement).toBe(document.querySelector('[data-tool="settings"]'));
  });

  test("an armed restart is named by its question, which the live region reads, and rests again after 4 s", () => {
    vi.useFakeTimers();
    try {
      document.getElementById("app")!.innerHTML = `<button data-tool="restart" aria-label="Reiniciar el capítulo"><svg></svg><span>Reiniciar</span></button>`;
      const tool = document.querySelector<HTMLElement>('[data-tool="restart"]')!;
      expect(armed(tool, "¿Seguro? Toca otra vez")).toBe(false);
      expect(tool.hasAttribute("aria-label")).toBe(false);
      expect(tool.textContent).toBe("¿Seguro? Toca otra vez");
      expect(document.getElementById("announcer")!.textContent).toBe("¿Seguro? Toca otra vez");
      expect(armed(tool, "¿Seguro? Toca otra vez")).toBe(true);
      vi.advanceTimersByTime(4000);
      expect(tool.getAttribute("aria-label")).toBe("Reiniciar el capítulo");
      expect(tool.querySelector("span")!.textContent).toBe("Reiniciar");
      expect(tool.dataset.armed).toBeUndefined();
      expect(document.getElementById("announcer")!.textContent).toBe("");
    } finally {
      vi.useRealTimers();
    }
  });

  test("a copied link is reported in a visible status that clears itself", () => {
    vi.useFakeTimers();
    try {
      document.getElementById("app")!.innerHTML = `<footer><p class="share-status" role="status"></p></footer>`;
      const region = document.querySelector<HTMLElement>(".share-status")!;
      showStatus(region, "Enlace copiado");
      expect(region.textContent).toBe("Enlace copiado");
      vi.advanceTimersByTime(STATUS_MS);
      expect(region.textContent).toBe("");
    } finally {
      vi.useRealTimers();
    }
  });

  test("a link that could not be copied stays on screen in a selected read-only field, once", () => {
    document.getElementById("app")!.innerHTML = `<footer><p class="share-status" role="status"></p></footer>`;
    const region = document.querySelector<HTMLElement>(".share-status")!;
    showStatus(region, "No se ha podido copiar. Este es el enlace:", "https://x.test/leer/s/01/");
    showStatus(region, "No se ha podido copiar. Este es el enlace:", "https://x.test/leer/s/01/");
    const fields = document.querySelectorAll<HTMLInputElement>(".status-link");
    expect(fields).toHaveLength(1);
    expect(fields[0].readOnly).toBe(true);
    expect(fields[0].value).toBe("https://x.test/leer/s/01/");
    expect(document.activeElement).toBe(fields[0]);
    expect(region.textContent).toContain("No se ha podido copiar");
  });
});

describe("the status button", () => {
  test("a value with no state of its own, such as the 0 of a Game Over, draws no heartbeat", async () => {
    const { statusButton } = await import("../src/app/hud.ts");
    const items = statusButton(undefined, ["Linterna"]);

    expect(items?.html).not.toContain("ecg");
    expect(items?.name).toBe("Estado: Objetos");
    expect(statusButton({ value: 1, label: "Pánico", level: "critical" }, undefined)?.html).toContain("ecg-critical");
    expect(statusButton(undefined, undefined)).toBeNull();
  });
});

describe("the list of chapters", () => {
  test("a chapter reads as untouched, under way or finished, and a restart does not forget its endings", () => {
    expect(chapterState(null, 0)).toEqual({ state: "new", label: "Sin empezar" });
    expect(chapterState({ finished: false }, 0).label).toBe("En curso");
    expect(chapterState({ finished: true }, 1)).toEqual({ state: "finished", label: "Terminado\u00a0· 1 final" });
    expect(chapterState(null, 2)).toEqual({ state: "finished", label: "Terminado\u00a0· 2 finales" });
    expect(chapterState({ finished: false }, 2)).toEqual({ state: "reading", label: "En curso\u00a0· 2 finales" });
  });

  test("each chapter is one button with its number, title and state, and picking it closes the list", () => {
    const pick = vi.fn();
    const chapters = [
      { id: "01", title: "Capitulo 1 - Uno", draft: false, cover: "stories/s/scenes/a.jpg" },
      { id: "02", title: "Capitulo 2 - Dos", draft: false },
    ];
    openChapters({ id: "s", title: "S", carry: null, about: [], credits: [], game: {}, chapters }, pick);
    const cards = [...document.querySelectorAll<HTMLButtonElement>("dialog .chapter-card")];
    expect(cards.map((c) => c.textContent)).toEqual(["Capítulo 1 Uno Sin empezar", "Capítulo 2 Dos Sin empezar"]);
    expect(cards.map((c) => c.querySelectorAll("img[alt='']").length)).toEqual([1, 0]);
    cards[1].click();
    expect(pick).toHaveBeenCalledWith("02");
    expect(document.querySelector("dialog")).toBeNull();
  });
});
