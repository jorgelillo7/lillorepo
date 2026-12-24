#!/usr/bin/env python3
"""Screenshot or check every page of the Biwenger web on invented data.

    python3 scripts/biwenger_web_fixture.py &          # the site, on :8765
    python3 scripts/biwenger_web_shots.py OUT_DIR      # every page and state
    python3 scripts/biwenger_web_shots.py --readme     # the four README images
    python3 scripts/biwenger_web_shots.py --check      # layout and console check

`OUT_DIR` gets `<page>_<width>_<scheme>.png` at 390 and 1440 px, light and
dark (`--widths`, `--schemes`, `--only page,page`, `--nojs`). `--readme`
rewrites `packages/biwenger_tools/web/docs/*.png`. `--check` loads the pages at
nine widths in both schemes and exits 1 on a sideways scroll, an app-bar
control outside the screen, a page without the eight navigation links, or a
console error. Requests that leave the fixture server are answered with a grey
placeholder image or blocked, so nothing here can show league data.

Needs Playwright and Pillow, outside the lock on purpose:
    pip3 install playwright pillow && python3 -m playwright install chromium
"""

import argparse
import io
import sys
from pathlib import Path

from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

DOCS = Path(__file__).resolve().parents[1] / "packages/biwenger_tools/web/docs"

# name, path, action
PAGES = [
    ("comunicados", "/26-27/", None),
    ("comunicados-search", "/26-27/", "search"),
    ("prensa", "/26-27/prensa", None),
    ("mercado", "/26-27/mercado", None),
    ("mercado-recibidos", "/26-27/mercado", "recibidos"),
    ("competiciones", "/26-27/competiciones", None),
    ("competiciones-copa", "/26-27/competiciones", "copa"),
    ("participacion", "/26-27/participacion", None),
    ("palmares", "/palmares", None),
    ("reglamento", "/reglamento", None),
    ("calendario", "/calendario", None),
    ("admin-login", "/admin", None),
    ("admin-panel", "/admin", "login"),
    ("menu-open", "/26-27/", "menu"),
    ("empty-comunicados", "/24-25/", None),
    ("empty-mercado", "/24-25/mercado", None),
    ("empty-participacion", "/24-25/participacion", None),
    ("error-comunicados", "/25-26/", None),
    ("error-mercado", "/25-26/mercado", None),
    ("offline", "/static/offline.html", None),
    ("not-found", "/no-such-page/", None),
]
README = {
    "comunicados": "01-home",
    "palmares": "02-palmares",
    "competiciones": "03-competiciones",
    "mercado": "04-mercado",
}
CHECK_WIDTHS = (320, 360, 390, 430, 768, 1024, 1216, 1280, 1440)
MEASURE = """() => ({
  scrollWidth: document.documentElement.scrollWidth,
  tools: Math.max(0, ...[...document.querySelectorAll('.app-bar .bar-button')]
    .map((e) => e.getBoundingClientRect().right)),
  links: document.querySelectorAll('.site-nav a.nav-item').length,
})"""


def placeholder() -> bytes:
    img = Image.new("RGB", (600, 800), "#cbd5e1")
    draw = ImageDraw.Draw(img)
    draw.rectangle((40, 40, 560, 160), fill="#94a3b8")
    for y in range(220, 760, 60):
        draw.rectangle((40, y, 560, y + 24), fill="#e2e8f0")
    out = io.BytesIO()
    img.save(out, "JPEG")
    return out.getvalue()


def act(page, action: str | None, width: int) -> None:
    """Put the page in the state its screenshot is named after."""
    if action == "search":
        page.fill("#search-input", "mercado")
        page.wait_for_timeout(900)
    elif action == "menu":
        target = "nav-more" if width < 1216 else "season-menu"
        page.click(f"[popovertarget={target}]")
    elif action == "login":
        page.fill("input[type=password]", "fixture")
        page.click("form button[type=submit]")
        page.wait_for_load_state("networkidle")
    elif action == "recibidos":
        page.click("#justicia-orden button:last-child")
    elif action == "copa":
        page.click("#btn-copa-santa-claus")


def context(browser, base: str, width: int, scheme: str, nojs: bool = False):
    jpg = placeholder()
    ctx = browser.new_context(
        viewport={"width": width, "height": 844 if width < 800 else 900},
        device_scale_factor=2 if width < 800 else 1,
        is_mobile=width < 800,
        has_touch=width < 800,
        color_scheme=scheme,
        service_workers="block",
        java_script_enabled=not nojs,
    )

    def route(r):
        if r.request.url.startswith(base):
            return r.continue_()
        if r.request.resource_type == "image":
            return r.fulfill(body=jpg, content_type="image/jpeg")
        return r.abort()

    ctx.route("**/*", route)
    return ctx


def shoot(browser, base: str, args) -> int:
    args.out.mkdir(parents=True, exist_ok=True)
    only = set(filter(None, args.only.split(",")))
    failed = 0
    for width in (int(w) for w in args.widths.split(",")):
        for scheme in args.schemes.split(","):
            ctx = context(browser, base, width, scheme, args.nojs)
            page = ctx.new_page()
            for name, path, action in PAGES:
                if only and name not in only:
                    continue
                if name == "admin-login":
                    ctx.clear_cookies()
                suffix = "_nojs" if args.nojs else ""
                try:
                    page.goto(base + path, wait_until="networkidle")
                    if not args.nojs or action == "login":
                        act(page, action, width)
                    page.wait_for_timeout(250)
                    page.screenshot(
                        path=str(args.out / f"{name}_{width}_{scheme}{suffix}.png"),
                        full_page=action != "menu",
                    )
                except Exception as error:  # one broken page must not hide the rest
                    failed += 1
                    print(f"FAIL {name} {width} {scheme}: {str(error)[:200]}")
            ctx.close()
    return 1 if failed else 0


def readme(browser, base: str) -> int:
    ctx = context(browser, base, 1440, "light")
    page = ctx.new_page()
    paths = {name: path for name, path, action in PAGES if action is None}
    for name, target in README.items():
        page.goto(base + paths[name], wait_until="networkidle")
        shot = Image.open(io.BytesIO(page.screenshot())).convert("RGB")
        shot.crop((120, 0, 1320, 900)).save(DOCS / f"{target}.png", optimize=True)
        print(f"wrote {DOCS / target}.png")
    ctx.close()
    return 0


def check(browser, base: str) -> int:
    problems = 0
    paths = sorted({path for _, path, _ in PAGES} - {"/static/offline.html"})
    for width in CHECK_WIDTHS:
        for scheme in ("light", "dark"):
            ctx = context(browser, base, width, scheme)
            page = ctx.new_page()
            errors: list[str] = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on(
                "console",
                lambda m: errors.append(m.text) if m.type == "error" else None,
            )
            for path in paths:
                page.goto(base + path, wait_until="load")
                m = page.evaluate(MEASURE)
                if (
                    m["scrollWidth"] > width
                    or m["tools"] > width - 8
                    or m["links"] != 8
                ):
                    problems += 1
                    print(f"FAIL {width} {scheme} {path} {m}")
            # The 404 page logs its own status; anything else is a defect.
            errors = [e for e in errors if "404" not in e]
            if errors:
                problems += 1
                print(f"console {width} {scheme}: {sorted(set(errors))}")
            ctx.close()
    print(f"problems: {problems}")
    return 1 if problems else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("out", type=Path, nargs="?")
    parser.add_argument("--readme", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--port", default="8765")
    parser.add_argument("--only", default="")
    parser.add_argument("--schemes", default="light,dark")
    parser.add_argument("--widths", default="390,1440")
    parser.add_argument("--nojs", action="store_true")
    args = parser.parse_args()
    if not (args.out or args.readme or args.check):
        parser.error("give OUT_DIR, --readme or --check")
    base = f"http://127.0.0.1:{args.port}"
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        if args.check:
            return check(browser, base)
        if args.readme:
            return readme(browser, base)
        return shoot(browser, base, args)


if __name__ == "__main__":
    sys.exit(main())
