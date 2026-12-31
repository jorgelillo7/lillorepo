#!/usr/bin/env python3
"""An evening with three phones: a pot, two rounds from it, one with real prices.

Fails on a step that does not happen, a console error or a page that scrolls
sideways, and leaves a screenshot of each screen in --out. Each run opens one table,
which on the live site counts towards the day's new tables (`TABS_PER_DAY`) and is
deleted by itself.

  python3 scripts/evening.py                                          # `npm run dev`
  python3 scripts/evening.py --site https://penultima.jorgelillo.workers.dev --width 320

Needs Playwright: pip3 install playwright && python3 -m playwright install chromium
"""

import argparse
import re
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


class Phone:
    def __init__(self, browser, name, width, out, problems):
        context = browser.new_context(
            viewport={"width": width, "height": 780},
            device_scale_factor=2,
            has_touch=True,
            is_mobile=True,
            locale="es-ES",
        )
        self.page = context.new_page()
        self.page.set_default_timeout(20_000)
        self.refusing = False

        def heard(message):
            # Chromium logs each refusal that `refused` brings about.
            expected = self.refusing and re.search(r"status of 4(00|09)", message.text)
            if message.type == "error" and not expected:
                problems.append(f"{name}: {message.text}")

        self.page.on("console", heard)
        self.page.on("pageerror", lambda error: problems.append(f"{name}: {error}"))
        self.out, self.problems = out, problems

    def tap(self, label, exact=False):
        self.page.get_by_role("button", name=label, exact=exact).first.click()

    def write(self, label, text):
        self.page.get_by_label(label).fill(text)

    def drink(self, kind):
        self.page.locator(f'[data-key="drink-{kind}"]').click()

    def lose_one_tap(self):
        self.page.route("**/api/m/*/act", lambda route: route.abort(), times=1)

    def order(self):
        """This person's drink in the last round, as the server has it."""
        return self.page.evaluate(
            """async () => {
              const table = await (await fetch(`/api${location.pathname}?v=0`)).json();
              return table.rounds.at(-1).picks[table.me]?.d;
            }"""
        )

    def call(self):
        self.tap("¡Otra ronda!")
        self.page.get_by_text("La has pedido tú").wait_for()
        self.page.wait_for_timeout(1700)  # The shout covers the drinks meanwhile.

    def shot(self, name):
        self.page.wait_for_timeout(450)
        if self.page.evaluate("document.documentElement.scrollWidth > innerWidth"):
            self.problems.append(f"{name}: scrolls sideways")
        self.page.screenshot(
            path=self.out / f"{len(list(self.out.glob('*.png'))):02d}_{name}.png"
        )

    def refused(self, label, typed, button, says, right):
        """A wrong field says so beside itself, until it is put right."""
        field = self.page.get_by_label(label)
        field.fill(typed)
        self.refusing = True
        self.tap(button, exact=True)
        expect(field).to_have_attribute("aria-invalid", "true")
        expect(field).to_have_accessible_description(re.compile(re.escape(says)))
        expect(field).to_be_focused()
        expect(self.page.locator("#toast")).to_be_empty()
        self.shot("refused")
        self.refusing = False
        field.fill(right)
        expect(self.page.locator(".wrong")).to_have_count(0)
        expect(field).not_to_have_attribute("aria-invalid", "true")


def evening(site, ana, beto, caro):
    ana.page.goto(site)
    ana.refused("Tu nombre", " ", "Abrir mesa", "Escribe un nombre", "Ana")
    ana.write("Tu nombre", "Ana")
    ana.tap("Abrir mesa")
    ana.page.locator(".qr").wait_for()
    ana.tap("Cerrar")
    for phone, name in ((beto, "Beto"), (caro, "Caro")):
        phone.page.goto(ana.page.url)
        if phone is beto:
            taken = "Ese nombre ya está en la mesa"
            phone.refused("Tu nombre", "Ana", "Entrar", taken, name)
        phone.write("Tu nombre", name)
        phone.tap("Entrar", exact=True)
        phone.page.locator(".cap").wait_for()
    ana.page.get_by_text("Sois 3").wait_for()
    ana.shot("table")
    ana.page.locator(".faces").click()
    expect(ana.page.get_by_role("dialog").get_by_text("Caro")).to_be_visible()
    ana.shot("people")
    ana.tap("Cerrar")

    ana.tap("¿Ponéis bote?")
    ana.refused("¿Cuánto pone cada uno?", "x", "Hacer bote", "Revisa el importe", "20")
    ana.shot("pot")
    ana.tap("Hacer bote")
    expect(beto.page.get_by_role("button", name="Quedan 60,00")).to_be_visible()

    called_by_mistake(ana, beto)
    ana.call()
    ana.shot("drinks")
    for phone, kind in ((ana, "cana"), (beto, "cana"), (caro, "vermu")):
        phone.drink(kind)
    ana.page.get_by_text("Ya han pedido: 2").wait_for()
    ana.tap("Voy a la barra")
    ana.shot("ticket")
    ana.tap("¿Quién paga?")
    ana.refused("¿Cuánto ha sido?", "9,,", "Pagado", "Revisa el importe", "9")
    ana.shot("pay")
    ana.tap("Pagado")

    ana.call()
    ana.page.locator('[data-key="same"]').click()
    ana.tap("Lo mismo para todos")
    ana.page.get_by_text("Ya han pedido: 2").wait_for()
    ana.shot("same_for_all")
    ana.tap("Voy a la barra")
    ana.tap("¿Quién paga?")
    ana.write("¿Cuánto ha sido?", "10,50")
    ana.tap("Pagado")

    caro.tap("Quedan 40,50")
    caro.shot("bill")
    caro.tap("Repartirlo")
    caro.tap("Repartirlo")
    caro.page.get_by_text("te debe").first.wait_for()
    expect(caro.page.locator("#sheet")).to_contain_text("13,50")
    caro.shot("shared")
    caro.page.get_by_text("Quién paga a quién (2)").click()
    tills = caro.page.locator("#sheet .till")
    expect(tills).to_have_count(2)
    expect(tills.filter(has_text="Cobras tú")).to_contain_text("Ana")
    expect(tills.filter(has_text="Cobra Beto")).to_contain_text("Ana")
    caro.shot("detail")
    toast = caro.page.locator("#toast")
    for again in (False, True):
        done = caro.page.locator('[data-key^="paid-mine-"]')
        if not again:
            done.click()
            caro.shot("sure")
            caro.tap("Todavía no")
            expect(caro.page.locator(".paid")).to_have_count(0)
        done.click()
        caro.tap("Sí, está pagado")
        expect(toast).to_contain_text("Ana te ha pagado 13,50")
        expect(caro.page.locator(".paid")).to_contain_text("Ana te ha pagado 13,50")
        if not again:
            caro.shot("paid")
            toast.get_by_role("button", name="Deshacer").click()
            expect(toast).to_contain_text("Deshecho")
            expect(caro.page.locator(".paid")).to_have_count(0)
    expect(caro.page.get_by_text("Estás en paz")).to_be_visible()
    lost_taps(ana, beto)
    bar_prices(ana, beto, caro)


def called_by_mistake(ana, beto):
    """A call stopped in time never reaches the table, nor one that comes second."""
    calls = []

    def note(request):
        if '"call"' in (request.post_data or ""):
            calls.append(request)

    for phone in (ana, beto):
        phone.page.on("request", note)
    ana.tap("¡Otra ronda!")
    ana.shot("counting_down")
    ana.tap("Ha sido sin querer")
    ana.page.wait_for_timeout(4000)
    for phone in (ana, beto):
        expect(phone.page.locator("button.cap")).to_be_visible()
    if calls:
        ana.problems.append("a call taken back was sent")

    beto.tap("¡Otra ronda!")
    beto.page.wait_for_timeout(1500)
    ana.tap("¡Otra ronda!")
    beto.page.get_by_text("La has pedido tú").wait_for()
    ana.page.get_by_text("La pide Beto. ¿Qué quieres?").wait_for()
    ana.page.wait_for_timeout(3000)
    if len(calls) != 1:
        ana.problems.append(f"{len(calls)} calls sent for one round")
    beto.shot("called")
    beto.tap("Anular esta ronda")
    beto.tap("Sí, anularla")
    for phone in (ana, beto):
        expect(phone.page.locator("button.cap")).to_be_visible()


def lost_taps(ana, beto):
    """An order that did not arrive gives way to the next one, and outlives a sheet."""
    ana.call()
    beto.page.get_by_text("La pide Ana. ¿Qué quieres?").wait_for()

    beto.lose_one_tap()
    beto.drink("cana")
    beto.page.get_by_role("button", name="Reintentar").wait_for()
    beto.shot("not_sent")
    beto.drink("vermu")
    beto.page.wait_for_timeout(2000)
    if beto.order() != "vermu":
        beto.problems.append(f"the order that was lost won: {beto.order()}")

    beto.tap("Cambiar", exact=True)
    beto.lose_one_tap()
    beto.drink("cana")
    beto.page.get_by_role("button", name="Reintentar").wait_for()
    beto.drink("refresco")
    beto.page.locator("#sheet[open]").wait_for()
    beto.shot("not_sent_with_a_sheet")
    beto.page.get_by_role("button", name="Reintentar").click()
    beto.page.wait_for_timeout(1000)
    if beto.order() != "cana":
        beto.problems.append(f"the order sent again did not arrive: {beto.order()}")
    beto.tap("Cerrar", exact=True)
    beto.page.get_by_role("button", name="Cambiar", exact=True).wait_for()

    # One still on its way when the next is tapped, and that fails after it.
    beto.tap("Cambiar", exact=True)
    held = []
    beto.page.route("**/api/m/*/act", held.append, times=1)
    beto.drink("cana")
    beto.drink("vermu")
    beto.page.wait_for_timeout(1000)
    held[0].abort()
    beto.page.wait_for_timeout(1000)
    if beto.page.get_by_role("button", name="Reintentar").count():
        beto.problems.append("an order already replaced is offered again")
    if beto.order() != "vermu":
        beto.problems.append(f"the order that failed late won: {beto.order()}")
    # The browser logs each of the requests made to fail.
    beto.problems[:] = [one for one in beto.problems if "ERR_FAILED" not in one]


def bar_prices(ana, beto, caro):
    """Real prices put by hand, while an order changes; one missing is a guess."""
    ana.drink("doble")
    beto.page.get_by_role("button", name="Cambiar", exact=True).wait_for()
    caro.drink("doble")
    ana.page.get_by_text("Ya han pedido: 2").wait_for()
    ana.tap("Voy a la barra")
    ana.tap("¿Quién paga?")
    ana.tap("Poner los precios del bar")
    sheet = ana.page.locator("#sheet")
    ana.refused(re.compile("Cada uno, Dobles"), "3,,", "Listo", "Revisa", "3,20")
    expect(sheet).to_contain_text("unos 9,40")
    ana.shot("bar_prices")
    beto.page.locator('[data-key="fix"]').click()
    beto.page.locator('[data-key="edit-2"]').click()
    beto.page.locator('#sheet [data-key="drink-doble"]').click()
    expect(ana.page.locator("#toast")).to_contain_text("Acaba de cambiar un pedido")
    expect(sheet).to_contain_text("3 Dobles")
    expect(sheet).to_contain_text("Suman 9,60")
    ana.tap("+ Añadir algo")
    ana.write("¿Qué es?", "Bravas")
    ana.write("¿Cuánto cuesta?", "8")
    ana.page.locator('[data-key="had-1"]').click()
    ana.shot("something_else")
    ana.tap("Añadir", exact=True)
    ana.tap("Listo", exact=True)
    ana.write("¿Cuánto ha sido?", "20")
    expect(sheet).to_contain_text("faltan 2,40")
    ana.tap("Pagado")
    expect(ana.page.locator("#toast")).to_contain_text("no suman la cuenta")
    ana.write("¿Cuánto ha sido?", "17,60")
    ana.shot("priced")
    ana.tap("Pagado")
    ana.page.locator("button.cap").wait_for()
    parts = ana.page.evaluate(
        """async () => {
          const { shares } = await import("/money.js");
          const table = await (await fetch(`/api${location.pathname}?v=0`)).json();
          return [...shares(table, table.rounds.at(-1)).parts.values()];
        }"""
    )
    if parts != [320, 720, 720]:
        ana.problems.append(f"the bar's prices came out as {parts}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--site", default="http://localhost:8787")
    parser.add_argument("--width", type=int, default=390)
    parser.add_argument(
        "--out",
        type=Path,
        help="folder for the screenshots (a new temporary one by default)",
    )
    args = parser.parse_args()
    out = args.out or Path(tempfile.mkdtemp(prefix="penultima-evening-"))
    out.mkdir(parents=True, exist_ok=True)
    problems = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        evening(
            args.site,
            *(
                Phone(browser, name, args.width, out, problems)
                for name in ("Ana", "Beto", "Caro")
            ),
        )
        browser.close()
    print(f"screens in {out}")
    print("\n".join(problems) or "no problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
