#!/usr/bin/env python3
"""Screenshot or check the pages of a site running locally, in light and dark.

    python3 scripts/web_shots.py BASE_URL OUT_DIR name=/path [name=/path ...]
        [--widths 390,1440] [--schemes light,dark] [--full] [--check]
        [--before /fixture/entrar/nadia] [--auth user:password]

Writes `<name>_<width>_<scheme>.png` to OUT_DIR. `--before PATH` is loaded once
first in the same browser context (a fixture's sign-in route, for instance).
`--auth USER:PASSWORD` answers HTTP Basic auth (Wishlist's `/admin` under
`npm run dev`, with the credentials in its `.dev.vars`).
`--check` loads every page at 320, 360, 390, 768 and 1440 px in both schemes
instead, and exits 1 on a sideways scroll, a console error or an uncaught page
error. Requests that leave BASE_URL are blocked, so nothing here reaches a real
service. Built for the fixture servers (`scripts/*_web_fixture.py`) and for
`npm run dev`.

Needs Playwright, outside the lock on purpose:
    pip3 install playwright && python3 -m playwright install chromium
"""

import argparse
import sys
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

CHECK_WIDTHS = [320, 360, 390, 768, 1440]


def _page(browser, base, scheme, width, before, auth=None):
    context = browser.new_context(
        http_credentials=dict(zip(("username", "password"), auth.split(":", 1)))
        if auth
        else None,
        viewport={"width": width, "height": 900},
        color_scheme=scheme,
        device_scale_factor=2 if width < 800 else 1,
        is_mobile=width < 800,
        has_touch=width < 800,
    )
    origin = urlparse(base).netloc
    context.route(
        "**/*",
        lambda route: (
            route.continue_()
            if urlparse(route.request.url).netloc in (origin, "")
            or route.request.url.startswith("data:")
            else route.abort()
        ),
    )
    page = context.new_page()
    if before:
        page.goto(base + before)
    return context, page


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("base")
    parser.add_argument("out", type=Path)
    parser.add_argument("pages", nargs="+", help="name=/path")
    parser.add_argument("--widths", default="390,1440")
    parser.add_argument("--schemes", default="light,dark")
    parser.add_argument(
        "--full", action="store_true", help="whole page, not one screen"
    )
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--before")
    parser.add_argument("--auth", help="USER:PASSWORD for HTTP Basic auth")
    args = parser.parse_args()
    base = args.base.rstrip("/")
    pages = [p.split("=", 1) for p in args.pages]
    widths = CHECK_WIDTHS if args.check else [int(w) for w in args.widths.split(",")]
    schemes = args.schemes.split(",")
    args.out.mkdir(parents=True, exist_ok=True)
    failures = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for scheme in schemes:
            for width in widths:
                context, page = _page(
                    browser, base, scheme, width, args.before, args.auth
                )
                errors: list[str] = []
                page.on(
                    "console",
                    lambda m: errors.append(m.text) if m.type == "error" else None,
                )
                page.on("pageerror", lambda exc: errors.append(str(exc)))
                for name, path in pages:
                    errors.clear()
                    response = page.goto(base + path, wait_until="networkidle")
                    page.wait_for_timeout(150)
                    if args.check:
                        scroll = page.evaluate("document.documentElement.scrollWidth")
                        if scroll > width:
                            failures.append(
                                f"{name} {width} {scheme}: scrolls sideways ({scroll}px)"
                            )
                        # Requests this script blocks on purpose log as errors, and
                        # so does the status of a page that is a 404 by design.
                        expected = (
                            f"status of {response.status}"
                            if response and response.status >= 400
                            else None
                        )
                        real = [
                            e
                            for e in errors
                            if "ERR_FAILED" not in e
                            and not (expected and expected in e)
                        ]
                        failures += [f"{name} {width} {scheme}: {e}" for e in real]
                    else:
                        page.screenshot(
                            path=str(args.out / f"{name}_{width}_{scheme}.png"),
                            full_page=args.full,
                        )
                context.close()
        browser.close()
    for failure in failures:
        print(failure)
    if args.check:
        print("OK" if not failures else f"{len(failures)} problems")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
