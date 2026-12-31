#!/usr/bin/env python3
"""What goes wrong while a ticket is read or a round is paid, on two phones.

A download that is cut, a file that is no photo, a reader that breaks, a tab the phone
closes, an answer that is lost, two people paying at once and a pot that is taken back:
each has to end in a message that says what to do, with nothing typed lost and
nothing noted twice.

  python3 scripts/mishaps.py                     # `npm run dev`
  python3 scripts/mishaps.py --browser webkit

Needs Playwright: pip3 install playwright && python3 -m playwright install
"""

import argparse
import base64
import re
import struct
import sys
import tempfile
import time
from pathlib import Path

from evening import DRAWN, TICKET, Phone
from playwright.sync_api import expect, sync_playwright

LONG = 60_000
READER = "**/vendor/**/*.gz"
READ = "Del ticket: 3 líneas y 12,50 €"
BREAKS = """
const say = (event) => self.postMessage(event);
self.onmessage = ({ data }) => {
  if (data.load) return say({ done: null });
  throw new WebAssembly.RuntimeError("memory access out of bounds");
};"""
NOISE = """() => {
  const canvas = document.createElement("canvas");
  [canvas.width, canvas.height] = [900, 1200];
  const pen = canvas.getContext("2d");
  for (let i = 0; i < 900; i++) {
    pen.fillStyle = `hsl(${(i * 47) % 360} 50% ${20 + ((i * 31) % 60)}%)`;
    pen.fillRect((i * 97) % 900, (i * 61) % 1200, 90, 70);
  }
  return canvas.toDataURL("image/jpeg", 0.9).split(",")[1];
}"""
HIDE = """(hidden) => {
  Object.defineProperty(document, "hidden", { value: hidden, configurable: true });
  document.dispatchEvent(new Event("visibilitychange"));
}"""


ACT = """async (what) => {
  const body = JSON.stringify({ id: crypto.randomUUID(), ...what });
  const headers = { "Content-Type": "application/json" };
  const sent = { method: "POST", headers, body };
  return (await fetch(`/api${location.pathname}/act`, sent)).status;
}"""
KEPT = "Object.keys(sessionStorage).some((key) => key.startsWith('left:'))"


def choose(phone, name, mime, content):
    with phone.page.expect_file_chooser() as chooser:
        phone.page.locator('[data-key="album"]').click()
    file = {"name": name, "mimeType": mime, "buffer": content}
    chooser.value.set_files(file)


def ticket(phone):
    photo = base64.b64decode(phone.page.evaluate(DRAWN, TICKET))
    choose(phone, "ticket.jpg", "image/jpeg", photo)


def cut_download(ana):
    """With the reader half down, or its first script not even begun."""
    page, sheet = ana.page, ana.page.locator("#sheet")
    ana.tap("¿Quién paga?")
    page.locator("#total").fill("12,50")
    ana.tap("Foto del ticket")
    page.route("**/match.js", lambda route: route.abort())
    ticket(ana)
    expect(sheet).to_contain_text("No se ha podido bajar el lector")
    page.unroute("**/match.js")
    half = b"\x1f\x8b\x08\x00" + b"\x00" * 900
    kind = "application/gzip"
    page.route(READER, lambda route: route.fulfill(body=half, content_type=kind))
    # The same photo, without taking it again.
    ana.tap("Probar otra vez")
    expect(sheet).to_contain_text("No se ha podido bajar el lector")
    page.unroute(READER)
    page.route(READER, lambda route: route.abort())
    ana.tap("Probar otra vez")
    expect(sheet).to_contain_text("No se ha podido bajar el lector")
    page.unroute(READER)
    ana.shot("cut_download")
    ana.tap("Probar otra vez")
    expect(sheet).to_contain_text(READ, timeout=LONG)
    ana.tap("Listo", exact=True)
    expect(page.locator("#total")).to_have_value("12,50")
    page.get_by_role("button", name="Quitarlos").click()


def not_a_ticket(ana):
    """A photo this browser cannot open, one too large and one of something else."""
    page, sheet = ana.page, ana.page.locator("#sheet")
    ana.tap("Foto del ticket")
    choose(ana, "foto.heic", "image/heic", b"\x00\x00\x00\x18ftypheic" + b"x" * 5000)
    expect(sheet).to_contain_text("no puede abrir esa foto")
    size = struct.pack(">II", 20_000, 15_000)
    png = b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\x0dIHDR" + size + b"\x08\x02" * 50
    choose(ana, "plano.png", "image/png", png)
    expect(sheet).to_contain_text("demasiado grande para este móvil")
    choose(ana, "vacia.jpg", "image/jpeg", b"")
    expect(sheet).to_contain_text("no puede abrir esa foto")
    noise = base64.b64decode(page.evaluate(NOISE))
    choose(ana, "gato.jpg", "image/jpeg", noise)
    read = page.locator('[data-key="read"]')
    read.or_(sheet.get_by_text("No he sabido leerlo")).first.wait_for(timeout=LONG)
    if read.count():
        read.click()
    expect(sheet).to_contain_text("No he sabido leerlo", timeout=LONG)
    ana.shot("not_a_ticket")
    page.locator('[data-key="by-hand"]').click()
    expect(sheet).to_contain_text("Precios del bar")
    ana.tap("Listo", exact=True)
    expect(page.locator("#total")).to_have_value("12,50")


def broken_reader(ana):
    """It stops halfway, as when the phone has no memory left, and then it does not."""
    page, sheet = ana.page, ana.page.locator("#sheet")
    ana.tap("Foto del ticket")
    kind = "text/javascript"
    page.route(
        "**/reader.js", lambda route: route.fulfill(body=BREAKS, content_type=kind)
    )
    ticket(ana)
    expect(sheet).to_contain_text("El lector se ha parado")
    ana.shot("broken_reader")
    page.unroute("**/reader.js")
    ana.tap("Probar otra vez")
    expect(sheet).to_contain_text(READ, timeout=LONG)


def closed_tab(ana):
    """The phone closes the tab with the ticket read and not paid yet."""
    page, sheet = ana.page, ana.page.locator("#sheet")
    ana.tap("No es eso")
    ana.tap("Es: 1 Tercio")
    before = sheet.inner_text()
    page.evaluate(HIDE, True)
    page.reload()
    page.get_by_role("button", name="¿Quién paga?").wait_for()
    ana.tap("¿Quién paga?")
    ana.tap("Seguir con los precios del ticket")
    expect(sheet).to_contain_text(READ)
    after = sheet.inner_text()
    # The photo itself is not kept, so its corners are not there to be moved.
    if after.split() != before.replace("Ajustar las esquinas", "").split():
        ana.problems.append(f"the ticket came back as\n{after}\nand was\n{before}")
    ana.shot("closed_tab")
    ana.tap("Listo", exact=True)


def lost_answer(ana):
    """It is noted, and the phone does not hear so: sent again it is the same one."""
    page, toast = ana.page, ana.page.locator("#toast")
    ana.tap("Pago yo")

    def lose(route):
        route.fetch()
        route.abort()

    page.route("**/api/m/*/act", lambda route: route.abort(), times=1)
    ana.tap("Pagado")
    expect(toast).to_contain_text("Reintentar")
    page.route("**/api/m/*/act", lose, times=1)
    ana.tap("Reintentar")
    expect(toast).to_contain_text("Reintentar")
    ana.shot("lost_answer")
    version = ana.table("table.v")
    if ana.table("table.rounds.at(-1).payer") != ana.table("table.me"):
        ana.problems.append("what the phone did not hear was not noted")
    ana.tap("Reintentar")
    expect(page.locator("#sheet[open]")).to_have_count(0)
    expect(toast).to_be_empty()
    if ana.table("table.v") != version:
        ana.problems.append("the payment sent again changed the table")
    ana.paid([380, 380, 490])


def lost_bill(ana):
    """The same with a bill, and «Pagado» pressed again in place of «Reintentar»."""
    page, sheet = ana.page, ana.page.locator("#sheet")
    page.locator('[data-key="bill"]').click()
    ana.tap("Ya tenemos la cuenta")
    page.locator("#total").fill("9")
    ana.tap("Pago yo")

    def lose(route):
        route.fetch()
        route.abort()

    page.route("**/api/m/*/act", lose, times=1)
    ana.tap("Pagado")
    ana.refusing = True
    page.wait_for_timeout(600)
    if page.get_by_role("button", name="Pagado").count():
        ana.tap("Pagado")
    page.wait_for_timeout(600)
    ana.refusing = False
    ana.shot("lost_bill")
    bills = ana.table("table.bills.map(({ cents }) => cents)")
    if bills != [900]:
        ana.problems.append(f"the bill was noted as {bills}")
    if sheet.is_visible():
        ana.tap("Cerrar", exact=True)


def both_pay(ana, beto, caro):
    """The second hears that it is paid, whether the news or the button came first."""
    for heard in (True, False):
        for phone in (ana, beto):
            phone.tap("¿Quién paga?" if phone is ana else "Apuntar quién paga")
            phone.page.locator("#total").fill("7" if phone is ana else "8")
            phone.tap("Pago yo")
        toast = beto.page.locator("#toast")
        if not heard:
            # A page nobody is looking at closes its socket and stops asking.
            beto.page.evaluate(HIDE, True)
        ana.tap("Pagado")
        expect(ana.page.locator("#sheet[open]")).to_have_count(0)
        if not heard:
            beto.refusing = True
            beto.tap("Pagado")
        expect(toast).to_contain_text("Acaban de apuntar quién pagó")
        beto.shot("both_pay")
        got = ana.table(
            "[table.rounds.at(-1).payer === table.me, table.rounds.at(-1).cents]"
        )
        if got != [True, 700]:
            ana.problems.append(f"the first to pay was replaced: {got}")
        if heard:
            # Whoever has read it may still put it right.
            beto.tap("Pagado")
            expect(beto.page.locator("#sheet[open]")).to_have_count(0)
            if ana.table("table.rounds.at(-1).cents") != 800:
                ana.problems.append("what was noted could not be put right")
            ana.round({ana: "cana", beto: "cana", caro: "tercio"})
    beto.refusing = False


def act(phone, **what):
    """Another tap at the table, which the page of `phone` does not know it made."""
    status = phone.page.evaluate(ACT, what)
    if status != 200:
        phone.problems.append(f"{what['type']} was refused with {status}")


def pot_gone(ana, beto):
    """The only money of the pot is taken back while it is chosen to pay a round."""
    page, toast = ana.page, ana.page.locator("#toast")
    sheet = page.locator("#sheet")
    for heard in (True, False):
        me = ana.table("table.me")
        act(beto, type="put", cents=2000, people=[me], after=0)
        page.wait_for_timeout(1500)
        ana.tap("¿Quién paga?")
        ana.tap("El bote", exact=True)
        expect(sheet).to_contain_text("en el bote")
        page.locator("#total").fill("7")
        if not heard:
            page.evaluate(HIDE, True)
        act(beto, type="unput", put=ana.table("table.pot.puts[0].id"))
        if not heard:
            ana.refusing = True
            ana.tap("Pagado")
            expect(toast).to_contain_text(
                re.compile("bote ya está repartido|no hay bote")
            )
            page.evaluate(HIDE, False)
        expect(toast).to_contain_text("Ya no hay bote")
        ana.shot("pot_gone")
        expect(page.locator("#total")).to_have_value("7")
        if heard:
            ana.tap("Cerrar", exact=True)
    ana.tap("Pago yo")
    ana.tap("Pagado")
    expect(page.locator("#sheet[open]")).to_have_count(0)
    if ana.table("table.rounds.at(-1).cents") != 700:
        ana.problems.append("a payment after the pot was gone was not noted")
    ana.refusing = False


def not_looked_at(ana):
    """A ticket nobody has accepted does not pay in equal parts unawares."""
    page, sheet = ana.page, ana.page.locator("#sheet")
    ana.tap("¿Quién paga?")
    ana.tap("Foto del ticket")
    ticket(ana)
    expect(sheet).to_contain_text(READ, timeout=LONG)
    ana.tap("Cerrar", exact=True)
    ana.tap("¿Quién paga?")
    ana.tap("Pago yo")
    ana.shot("not_looked_at")
    ana.tap("Pagado")
    expect(page.locator("#toast")).to_contain_text("mira los precios del ticket")
    expect(sheet).to_contain_text(READ)
    ana.shot("look_first")
    ana.tap("Cerrar", exact=True)
    ana.tap("¿Quién paga?")
    ana.tap("Pagar solo con el total")
    expect(page.locator("#total")).to_have_value("12,50")
    ana.tap("Pago yo")
    ana.tap("Pagado")
    expect(page.locator("#sheet[open]")).to_have_count(0)
    if ana.table("[table.rounds.at(-1).cents, !table.rounds.at(-1).lines]") != [
        1250,
        True,
    ]:
        ana.problems.append("only the total was not what was paid")


def refused_away(ana, beto):
    """What was sent with no network is refused later, with its sheet closed by then."""
    page, toast = ana.page, ana.page.locator("#toast")
    ana.tap("¿Quién paga?")
    page.locator("#total").fill("9")
    ana.tap("Pago yo")
    page.route("**/api/m/*/act", lambda route: route.abort())
    ana.tap("Pagado")
    expect(toast).to_contain_text("Reintentar")
    ana.tap("Cerrar", exact=True)
    round_, him = beto.table("[table.rounds.at(-1).n, table.me]")
    act(beto, type="pay", round=round_, payer=him, cents=700)
    ana.refusing = True
    page.unroute("**/api/m/*/act")
    retry = toast.get_by_role("button", name="Reintentar")
    if retry.count():
        retry.click()
    expect(toast).to_contain_text("lo tuyo no se ha guardado")
    ana.shot("refused_away")
    ana.tap("Verlo")
    expect(page.locator("#total")).to_have_value("7,00")
    ana.refusing = False
    # Another phone puts prices to it: the same total and payer, and it is said.
    lines = [{"name": "Todo", "n": 1, "cents": 700, "who": {str(him): 1}}]
    seen = ana.table("(await import('/money.js')).orderMark([table.rounds.at(-1)])")
    act(beto, type="pay", round=round_, payer=him, cents=700, lines=lines, seen=seen)
    expect(toast).to_contain_text("Acaban de apuntar quién pagó")
    ana.tap("Cerrar", exact=True)


def typed_over_prices(ana, beto, caro):
    """A total typed while another phone put prices keeps them, or says they go."""
    page, toast = ana.page, ana.page.locator("#toast")
    me, him = ana.table("table.me"), beto.table("table.me")
    lines = [
        {"name": "Caña", "n": 1, "cents": 200, "who": {str(him): 1}},
        {"name": "Gin tonic", "n": 1, "cents": 1000, "who": {str(me): 1}},
    ]
    noted = "[table.rounds.at(-1).cents, table.rounds.at(-1).lines?.length ?? 0]"
    for total in ("12", "13"):
        ana.tap("¿Quién paga?")
        page.locator("#total").fill(total)
        ana.tap("Pago yo")
        last = ana.table("table.rounds.at(-1).n")
        seen = ana.table("(await import('/money.js')).orderMark([table.rounds.at(-1)])")
        act(beto, type="pay", round=last, payer=him, cents=None, lines=lines, seen=seen)
        expect(toast).to_contain_text("Acaban de apuntar quién pagó")
        ana.tap("Pagado")
        if total == "13":
            expect(toast).to_contain_text("se quitan los precios")
            ana.shot("typed_over_prices")
            if ana.table(noted) != [None, 2]:
                ana.problems.append("the prices went away before saying so")
            ana.tap("Pagado")
        expect(page.locator("#sheet[open]")).to_have_count(0)
        got, right = ana.table(noted), [1200, 2] if total == "12" else [1300, 0]
        if got != right:
            ana.problems.append(f"{total} over prices was noted as {got}")
        if total == "12":
            ana.paid([1000, 200])
            ana.round({ana: "cana", beto: "cana", caro: "cana"})


def paid_elsewhere(ana, beto):
    """What was put away of a ticket goes when somebody else pays its round."""
    page, sheet = ana.page, ana.page.locator("#sheet")
    ana.tap("¿Quién paga?")
    ana.tap("Foto del ticket")
    ticket(ana)
    expect(sheet).to_contain_text(READ, timeout=LONG)
    page.evaluate(HIDE, True)
    if not page.evaluate(KEPT):
        ana.problems.append("the ticket was not put away")
    round_, him = beto.table("[table.rounds.at(-1).n, table.me]")
    act(beto, type="pay", round=round_, payer=him, cents=1250)
    # As when the scripts that read a ticket never come: the table opens all the same.
    held = []
    page.route("**/match.js", held.append)
    page.reload(wait_until="commit")
    page.locator("button.cap").wait_for(timeout=10_000)
    page.wait_for_timeout(500)
    if page.evaluate(KEPT):
        ana.problems.append("the ticket of a round paid elsewhere was still kept")
    if not held:
        ana.problems.append("the page did not ask for what reads a ticket")
    page.unroute("**/match.js")


def mishaps(site, ana, beto, caro):
    ana.page.goto(site)
    ana.write("Tu nombre", "Ana")
    ana.tap("Abrir mesa")
    ana.page.locator(".qr").wait_for()
    ana.tap("Cerrar")
    for phone, name in ((beto, "Beto"), (caro, "Caro")):
        phone.page.goto(ana.page.url)
        phone.write("Tu nombre", name)
        phone.tap("Entrar", exact=True)
        phone.page.locator("button.cap").wait_for()
    ana.round({ana: "cana", beto: "cana", caro: "tercio"})
    ana.refusing = True
    for step in (cut_download, not_a_ticket, broken_reader, closed_tab, lost_answer):
        since = time.monotonic()
        step(ana)
        print(f"{step.__name__}: {time.monotonic() - since:.0f} s", flush=True)
    ana.round({ana: "cana", beto: "cana", caro: "tercio"})
    both_pay(ana, beto, caro)
    beto.page.reload()
    beto.page.locator("button.cap").wait_for()
    steps = (pot_gone, (ana, beto)), (not_looked_at, (ana,))
    for step, phones in (
        *steps,
        (refused_away, (ana, beto)),
        (typed_over_prices, (ana, beto, caro)),
        (paid_elsewhere, (ana, beto)),
    ):
        ana.round({ana: "cana", beto: "cana", caro: "tercio"})
        since = time.monotonic()
        step(*phones)
        print(f"{step.__name__}: {time.monotonic() - since:.0f} s", flush=True)
    ana.round({ana: "cana", beto: "cana", caro: "tercio"})
    ana.page.locator('[data-key="serve"]').click()
    ana.page.locator("button.cap").wait_for()
    lost_bill(ana)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--site", default="http://localhost:8787")
    parser.add_argument("--width", type=int, default=390)
    parser.add_argument("--browser", choices=("chromium", "webkit"), default="chromium")
    parser.add_argument("--channel", help="a browser that is installed, as chrome")
    parser.add_argument("--out", type=Path, help="folder for the screenshots")
    args = parser.parse_args()
    out = args.out or Path(tempfile.mkdtemp(prefix="penultima-mishaps-"))
    out.mkdir(parents=True, exist_ok=True)
    problems = []
    with sync_playwright() as playwright:
        browser = getattr(playwright, args.browser).launch(channel=args.channel)
        names = ("Ana", "Beto", "Caro")
        phones = [Phone(browser, name, args.width, out, problems) for name in names]
        mishaps(args.site, *phones)
        browser.close()
    # Requests cut here on purpose, and the style WebKit's own screenshots put in.
    noise = r"net::ERR|Failed to load|Refused to apply a stylesheet"
    ours = [one for one in problems if not re.search(noise, one)]
    print(f"screens in {out}")
    print("\n".join(ours) or "no problems")
    return 1 if ours else 0


if __name__ == "__main__":
    sys.exit(main())
