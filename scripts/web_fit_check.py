#!/usr/bin/env python3
"""Does a page's header fit every phone width, without anything reaching the edge?

    python3 scripts/web_fit_check.py URL [--selector SELECTOR] [--dark] [--margin 16]

Loads URL at 320, 360, 375, 390, 393, 402, 414 and 430 px (phone emulation) and
measures every visible link, button, input and Google sign-in button of the
header: the first <nav> and the <header> round it, or `--selector`. A width
passes when:

- the right edge of those controls stays `--margin` px inside the screen;
- the items of a bottom tab bar (a fixed bar from one screen edge to the other,
  where a site's <nav> sits on a phone) stay inside the screen. They are held
  to the screen and not to the margin, because the bar reaches the edges by
  design;
- the page never scrolls sideways.

Exits 1 when any width fails. Run it after adding anything to a header: a theme
button and Google's sign-in each pushed be_water's off the screen.

Needs Playwright, outside the lock on purpose:
    pip3 install playwright && python3 -m playwright install chromium
"""

import argparse
import sys

from playwright.sync_api import sync_playwright

WIDTHS = (320, 360, 375, 390, 393, 402, 414, 430)
MEASURE = """(selector) => {
  const nav = document.querySelector('nav');
  const root = selector ? document.querySelector(selector) : (nav?.closest('header') ?? nav);
  if (!root) return null;
  const screen = { width: document.documentElement.clientWidth, height: window.innerHeight };
  const inBottomBar = (el) => {
    for (let e = el; e && e !== document.documentElement; e = e.parentElement) {
      if (getComputedStyle(e).position !== 'fixed') continue;
      const r = e.getBoundingClientRect();
      return r.left <= 0 && r.right >= screen.width && r.bottom >= screen.height - 1 && r.top > screen.height / 2;
    }
    return false;
  };
  const items = [...root.querySelectorAll('a, button, input, .g_id_signin')]
    .filter((e) => e.getClientRects().length)
    .map((e) => ({ rect: e.getBoundingClientRect(), bar: inBottomBar(e) }));
  const edges = (list) => list.length ? {
    left: Math.round(Math.min(...list.map((i) => i.rect.left))),
    right: Math.round(Math.max(...list.map((i) => i.rect.right))),
  } : null;
  return {
    header: edges(items.filter((i) => !i.bar)),
    bar: edges(items.filter((i) => i.bar)),
    scrollWidth: document.documentElement.scrollWidth,
  };
}"""


def problems(measured: dict, width: int, margin: int) -> list[str]:
    """What is wrong at this width, from what `MEASURE` returned; empty when it fits."""
    found = []
    header, bar = measured["header"], measured["bar"]
    if header and header["right"] > width - margin:
        found.append(f"header reaches {header['right']}, past {width - margin}")
    if bar and (bar["left"] < 0 or bar["right"] > width):
        found.append(f"tab bar spans {bar['left']}..{bar['right']}, outside the screen")
    if measured["scrollWidth"] > width:
        found.append(f"page scrolls sideways ({measured['scrollWidth']})")
    return found


def check(url: str, selector: str | None, dark: bool, margin: int) -> bool:
    """True when the header fits at every width."""
    ok = True
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        for width in WIDTHS:
            page = browser.new_page(
                viewport={"width": width, "height": 800},
                device_scale_factor=2,
                is_mobile=True,
                color_scheme="dark" if dark else "light",
            )
            page.goto(url, wait_until="networkidle")
            page.wait_for_timeout(
                2000
            )  # third-party buttons (Google) render after load
            measured = page.evaluate(MEASURE, selector)
            page.close()
            if measured is None:
                print(f"no element matches {selector or 'nav'!r}")
                return False
            found = problems(measured, width, margin)
            ok &= not found
            header, bar = measured["header"], measured["bar"]
            header_edge = header["right"] if header else "-"
            bar_span = f"{bar['left']}..{bar['right']}" if bar else "-"
            print(
                f"{width:>4}px  {'OVERFLOW' if found else 'fits    '}  header={header_edge}"
                f"  tabbar={bar_span}  scrollWidth={measured['scrollWidth']}"
            )
            for line in found:
                print(f"        {line}")
        browser.close()
    return ok


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("url")
    parser.add_argument(
        "--selector",
        help="measure inside this element (default: the first <nav> and the <header> round it)",
    )
    parser.add_argument("--dark", action="store_true")
    parser.add_argument("--margin", type=int, default=16)
    args = parser.parse_args()
    return 0 if check(args.url, args.selector, args.dark, args.margin) else 1


if __name__ == "__main__":
    sys.exit(main())
