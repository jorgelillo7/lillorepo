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
import base64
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

    def table(self, expression):
        """Something of the `table` as the server has it."""
        return self.page.evaluate(
            f"""async () => {{
              const {{ shares }} = await import("/money.js");
              const answer = await fetch(`/api${{location.pathname}}?v=0`);
              const table = await answer.json();
              return {expression};
            }}"""
        )

    def paid(self, parts):
        """What each one has in the last round."""
        got = self.table("[...shares(table, table.rounds.at(-1)).parts.values()]")
        if got != parts:
            self.problems.append(f"the bar's prices came out as {got}, not {parts}")

    def change(self, person, kind):
        """Puts right an order of the round at the bar."""
        self.page.locator('[data-key="fix"]').click()
        self.page.locator(f'[data-key="edit-{person}"]').click()
        self.page.locator(f'#sheet [data-key="drink-{kind}"]').click()
        self.page.wait_for_timeout(400)
        if self.page.locator("#sheet[open]").count():
            self.tap("Cerrar", exact=True)

    def round(self, orders):
        """Calls a round, these phones order and it goes to the bar."""
        self.call()
        for phone, kind in orders.items():
            phone.drink(kind)
        self.page.get_by_text(f"Ya han pedido: {len(orders) - 1}").wait_for()
        self.tap("Voy a la barra")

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
    how_it_works(ana)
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
    expect(beto.page.get_by_role("button", name="¿Primera vez?")).to_be_visible()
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
    sums_explained(ana)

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
    orders_that_move(ana, beto, caro)
    ticket_photo(ana, beto, caro)
    ticket_gap(ana, beto, caro)
    ticket_stray(ana, beto, caro)
    ticket_gone(ana, beto, caro)
    another_round(ana, beto, caro)


def how_it_works(ana):
    """The help opens from the start page, and the focus goes back to its link."""
    link = ana.page.get_by_role("button", name="Cómo funciona")
    link.press("Enter")
    sheet = ana.page.get_by_role("dialog", name="Cómo funciona")
    expect(sheet.get_by_role("heading", level=1)).to_be_focused()
    expect(sheet).to_contain_text("queda un solo pago: Marta le da 6")
    ana.shot("help")
    question = sheet.locator('[data-key="fold-help-seen"]')
    question.press("Enter")
    expect(sheet.get_by_text("Quien tenga el enlace")).to_be_visible()
    ana.shot("help_question")
    ana.page.keyboard.press("Escape")
    expect(link).to_be_focused()


def sums_explained(ana):
    """Once there is a round only the accounts offer the help, open at the sums."""
    ana.page.locator("button.cap").wait_for()
    expect(ana.page.get_by_role("button", name="¿Primera vez?")).to_have_count(0)
    ana.page.locator('[data-key="bill"]').click()
    ana.tap("¿Cómo se calcula?")
    heading = ana.page.get_by_role("heading", name="Cómo se hacen las cuentas")
    expect(heading).to_be_focused()
    expect(heading).to_be_in_viewport()
    ana.shot("help_sums")
    ana.tap("Volver a las cuentas")
    expect(ana.page.locator("#sheet-title")).to_have_text("La dolorosa")
    ana.tap("Cerrar", exact=True)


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
    ana.tap("Poner los precios a mano")
    sheet = ana.page.locator("#sheet")
    ana.refused(re.compile("Cada uno, Dobles"), "3,,", "Listo", "Revisa", "3,20")
    expect(sheet).to_contain_text("unos 9,40")
    doubles = ana.page.get_by_label(re.compile("Cada uno, Dobles"))
    doubles.fill("32")
    expect(sheet).to_contain_text("¿Seguro que son 32,00 € cada uno?")
    ana.shot("odd_price")
    doubles.fill("3,20")
    expect(sheet).not_to_contain_text("¿Seguro que son")
    ana.shot("bar_prices")
    beto.change(2, "doble")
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
    ana.paid([320, 720, 720])


def orders_that_move(ana, beto, caro):
    """No price goes to an order it was not put for, whenever that order changes."""
    ana.round({ana: "doble", beto: "cana", caro: "vermu"})
    ana.tap("¿Quién paga?")
    ana.tap("Poner los precios a mano")
    ana.tap("Borrarlos: es otro bar")
    sheet, toast = ana.page.locator("#sheet"), ana.page.locator("#toast")
    changed = "Acaba de cambiar un pedido"

    # The line above the one being typed goes away.
    vermouth = ana.page.get_by_label("Precio, Vermú")
    vermouth.click()
    ana.page.keyboard.type("4")
    beto.change(2, "doble")
    expect(toast).to_contain_text(changed)
    expect(vermouth).to_be_focused()
    ana.page.keyboard.type(",5")
    expect(vermouth).to_have_value("4,5")
    expect(ana.page.get_by_label("Cada uno, Dobles")).to_have_value("")
    toast.get_by_role("button", name="Cerrar aviso").click()
    ana.refused("Cada uno, Dobles", "1100", "Listo", "Como mucho, 2000 €", "3")

    # While something else is being added.
    ana.tap("+ Añadir algo")
    ana.write("¿Qué es?", "Bravas")
    beto.change(2, "vermu")
    ana.page.wait_for_timeout(1500)
    ana.write("¿Cuánto cuesta?", "6")
    ana.tap("Añadir", exact=True)
    expect(toast).to_contain_text(changed)
    expect(sheet).to_contain_text("2 Vermús")
    expect(sheet).to_contain_text("1 Doble")
    ana.shot("moved_meanwhile")
    ana.tap("Listo", exact=True)

    # While the payment is on its way.
    held = []
    ana.page.route("**/api/m/*/act", held.append, times=1)
    ana.refusing = True
    ana.tap("Pago yo")
    ana.tap("Pagado")
    beto.change(2, "doble")
    ana.page.wait_for_timeout(1500)
    held[0].continue_()
    expect(toast).to_contain_text(changed)
    expect(sheet).to_contain_text("2 Dobles")
    expect(sheet).to_contain_text("6,50")
    ana.refusing = False
    ana.shot("moved_on_the_way")
    ana.tap("Pagado")
    ana.page.locator("button.cap").wait_for()
    ana.paid([500, 500, 650])


def another_round(ana, beto, caro):
    """A round served while a bill is being typed stays out of it until it is marked."""
    for phones in ((ana, beto, caro), (beto, caro, ana)):
        phones[0].round({phone: "cana" for phone in phones})
        phones[0].page.locator('[data-key="serve"]').click()
        for phone in phones:
            phone.page.locator("button.cap").wait_for()
    ana.page.locator('[data-key="bill"]').click()
    ana.tap("Ya tenemos la cuenta")
    sheet = ana.page.locator("#sheet")
    expect(sheet).to_contain_text("De las 2 rondas")
    ana.refused("¿Cuánto ha sido?", "2500", "Pagado", "Como mucho, 2000 €", "20")
    ana.tap("Pago yo")
    beto.round({beto: "sin", caro: "vermu"})
    beto.tap("Me voy a la barra")
    expect(beto.page.locator(".ticket")).to_contain_text("Cerveza 0,0")
    beto.page.locator('[data-key="serve"]').click()
    expect(ana.page.locator("#toast")).to_contain_text("Hay otra ronda sin pagar")
    expect(sheet).to_contain_text("De 2 de las 3 rondas")
    unmarked = sheet.locator('[aria-pressed="false"][data-key^="covers-"]')
    expect(unmarked).to_have_count(1)
    ana.shot("another_round")
    ana.tap("Pagado")
    expect(sheet).to_contain_text("La dolorosa")
    bills = ana.table("table.rounds.slice(-3).map(({ bill }) => bill !== undefined)")
    if bills != [True, True, False]:
        ana.problems.append(f"the bill took these of the last three rounds: {bills}")


TICKET = [
    "BAR INVENTADO",
    "UD ARTICULO         PRECIO IMPORTE",
    " 2 CAÑA               1,80    3,60",
    " 1 RUBIA ESPECIAL     2,90    2,90",
    " 1 BRAVAS             6,00    6,00",
    "TOTAL                        12,50",
]
DRAWN = """(lines) => {
  const canvas = document.createElement("canvas");
  [canvas.width, canvas.height] = [1200, 1500];
  const pen = canvas.getContext("2d");
  pen.fillStyle = "#4a3a30";
  pen.fillRect(0, 0, 1200, 1500);
  pen.translate(160, 260);
  pen.rotate(0.03);
  pen.fillStyle = "#f4f1ea";
  pen.fillRect(0, 0, 900, 700);
  pen.fillStyle = "#333";
  pen.font = "bold 40px 'Courier New', monospace";
  lines.forEach((line, i) => pen.fillText(line, 40, 110 + i * 80));
  return canvas.toDataURL("image/jpeg", 0.9).split(",")[1];
}"""


def ticket_photo(ana, beto, caro):
    """A made-up ticket is read on the phone, and nothing of it is sent."""
    ana.round({ana: "cana", beto: "cana", caro: "tercio"})
    page, sheet = ana.page, ana.page.locator("#sheet")
    ana.tap("¿Quién paga?")
    page.locator("#total").fill("13,75")
    # The camera may make the phone close the tab: what was typed is still there after.
    page.reload()
    page.get_by_role("button", name="¿Quién paga?").wait_for()
    # Nor does locking the phone before opening the sheet again lose it.
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    ana.tap("¿Quién paga?")
    expect(page.locator("#total")).to_have_value("13,75")
    page.locator("#total").fill("")
    ana.shot("pay_with_photo")
    ana.tap("Foto del ticket")
    sent = []
    page.on("request", lambda request: sent.append(request.method))
    with page.expect_file_chooser() as chooser:
        ana.tap("Elegir una que ya tengo")
    photo = base64.b64decode(page.evaluate(DRAWN, TICKET))
    chooser.value.set_files(
        {"name": "ticket.jpg", "mimeType": "image/jpeg", "buffer": photo}
    )
    # Paper found with no doubt is read at once; its corners can still be put right.
    expect(sheet).to_contain_text("Del ticket: 3 líneas y 12,50 €", timeout=60_000)
    ana.tap("Ajustar las esquinas")
    page.get_by_role("button", name="Leer el ticket").wait_for()
    ana.shot("corners")
    ana.tap("Leer el ticket")
    expect(sheet).to_contain_text("Del ticket: 3 líneas y 12,50 €", timeout=60_000)
    if set(sent) != {"GET"}:
        ana.problems.append(f"reading a photo made these requests: {sent}")
    expect(page.get_by_label("Cada uno, Cañas")).to_have_value("1,80")
    expect(sheet).to_contain_text("Creo que es lo que pedisteis: 1 Tercio")
    ana.shot("ticket")
    ana.tap("No es eso")
    if not page.evaluate("document.activeElement.dataset.key ?? ''").startswith(
        "line-"
    ):
        ana.problems.append("an answer about a line lost the focus")
    expect(sheet).to_contain_text("No lo encuentro en el ticket")
    ana.tap("Es: 1 Tercio")
    expect(sheet).to_contain_text("Cuadra con los 12,50 €")
    ana.tap("Listo", exact=True)
    expect(sheet).to_contain_text("Queda 1 cosa del ticket por mirar")
    ana.shot("ticket_doubts")
    ana.tap("Pagado")
    page.locator("button.cap").wait_for()
    ana.paid([380, 380, 490])


LOST = [
    "BAR INVENTADO",
    "UD ARTICULO         PRECIO IMPORTE",
    " 2 CAÑA               1,80    3,60",
    "TOTAL                        21,60",
]


def ticket_gap(ana, beto, caro):
    """What was not read of a ticket is not put on the one order it does not have."""
    ana.round({ana: "cana", beto: "cana", caro: "tercio"})
    page, sheet = ana.page, ana.page.locator("#sheet")
    ana.tap("¿Quién paga?")
    ana.tap("Foto del ticket")
    with page.expect_file_chooser() as chooser:
        ana.tap("Elegir una que ya tengo")
    photo = base64.b64decode(page.evaluate(DRAWN, LOST))
    chooser.value.set_files(
        {"name": "ticket.jpg", "mimeType": "image/jpeg", "buffer": photo}
    )
    expect(sheet).to_contain_text("Del ticket: 1 línea y 21,60 €", timeout=60_000)
    ana.tap("Listo", exact=True)
    ana.tap("Pagado")
    expect(sheet).to_contain_text("Faltan 18,00 € que no he sabido leer")
    question = page.locator("#gap")
    expect(question).to_be_in_viewport(ratio=1)
    expect(sheet).to_contain_text("Falta una respuesta sobre el ticket")
    expect(page.locator("#toast")).to_be_empty()
    ana.shot("ticket_gap")
    ana.tap("Volver a los precios")
    ana.tap("Listo", exact=True)
    ana.tap("Repartirlos entre todos")
    expect(sheet).to_contain_text("Sin leer en el ticket")
    ana.shot("ticket_gap_shared")
    ana.tap("Pagado")
    page.locator("button.cap").wait_for()
    ana.paid([780, 780, 600])


STRAY = [
    "BAR INVENTADO",
    "UD ARTICULO         PRECIO IMPORTE",
    " 2 BOTELLIN           1,80    3,60",
    " 1 CERVEZA 0,0        2,50    2,50",
    " 2 MENU DEL DIA      12,50   25,00",
    "TOTAL                        31,10",
]


def ticket_stray(ana, beto, caro):
    """A beer by another name is the one ordered; another table's lunch goes out."""
    ana.round({ana: "cana", beto: "cana", caro: "sin"})
    page, sheet = ana.page, ana.page.locator("#sheet")
    ana.tap("¿Quién paga?")
    ana.tap("Foto del ticket")
    with page.expect_file_chooser() as chooser:
        ana.tap("Elegir una que ya tengo")
    photo = base64.b64decode(page.evaluate(DRAWN, STRAY))
    chooser.value.set_files(
        {"name": "ticket.jpg", "mimeType": "image/jpeg", "buffer": photo}
    )
    expect(sheet).to_contain_text("Del ticket: 3 líneas y 31,10 €", timeout=60_000)
    ana.tap("Listo", exact=True)
    ana.tap("Pagado")
    expect(sheet).to_contain_text("¿Es lo que pedisteis como 2 Cañas?")
    ana.shot("ticket_stray")
    ana.tap("Sí: 2 Cañas")
    expect(sheet).to_contain_text("25,00 € del ticket que nadie ha pedido aquí")
    ana.shot("ticket_not_ours")
    ana.tap("No es nuestro")
    expect(page.locator("#total")).to_have_value("6,10")
    ana.tap("Pagado")
    page.locator("button.cap").wait_for()
    ana.paid([180, 180, 250])


PAY = """async () => {
  const table = await (await fetch(`/api${location.pathname}?v=0`)).json();
  const round = table.rounds.at(-2).n;
  const what = { type: "pay", round, payer: table.me, cents: 540 };
  const body = { id: crypto.randomUUID(), ...what };
  const headers = { "Content-Type": "application/json" };
  const sent = { method: "POST", headers, body: JSON.stringify(body) };
  return (await fetch(`/api${location.pathname}/act`, sent)).status;
}"""


def ticket_gone(ana, beto, caro):
    """A round paid elsewhere takes the ticket with it, and all it had filled in."""
    for last in ("cana", "tercio"):
        ana.round({ana: "cana", beto: "cana", caro: last})
        ana.page.locator('[data-key="serve"]').click()
        for phone in (ana, beto, caro):
            phone.page.locator("button.cap").wait_for()
    page, sheet = ana.page, ana.page.locator("#sheet")
    page.locator('[data-key="bill"]').click()
    ana.tap("Ya tenemos la cuenta")
    ana.tap("Foto del ticket")
    with page.expect_file_chooser() as chooser:
        ana.tap("Elegir una que ya tengo")
    photo = base64.b64decode(page.evaluate(DRAWN, LOST))
    chooser.value.set_files(
        {"name": "ticket.jpg", "mimeType": "image/jpeg", "buffer": photo}
    )
    expect(sheet).to_contain_text("Del ticket: 1 línea y 21,60 €", timeout=60_000)
    ana.tap("Listo", exact=True)
    expect(sheet).to_contain_text("Faltan 18,00 €")
    if beto.page.evaluate(PAY) != 200:
        ana.problems.append("Beto could not pay a round of the bill")
    expect(page.locator("#toast")).to_contain_text("el ticket ya no vale")
    expect(page.locator("#total")).to_have_value("")
    expect(page.locator("button.photo-card")).to_be_visible()
    expect(sheet).not_to_contain_text("18,00")
    ana.shot("ticket_gone")
    page.locator("#total").fill("12")
    ana.tap("Pago yo")
    ana.tap("Pagado")
    expect(sheet).to_contain_text("La dolorosa")
    ana.tap("Cerrar", exact=True)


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
