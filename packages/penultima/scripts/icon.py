#!/usr/bin/env python3
"""Draws the home-screen icons from the page's own drawings.

    python3 scripts/icon.py        (or `npm run icon`, from packages/penultima)

The icon is the bottle cap that calls a round with the caña on it, on the red of the
shout. Both shapes come from `web/icons.js` (`capPath` and the caña in `ART`), so the
icon follows the page's drawings. Writes `web/icon-512.png`, `web/icon-192.png`
(also the favicon) and `web/apple-touch-icon.png` (180 px), square and opaque, and
`web/badge-96.png`, the mug a notification shows in the status bar: white on nothing,
because Android keeps only its outline.

Needs Playwright, outside the lock like the repo's other browser scripts:
    pip3 install playwright && python3 -m playwright install chromium
"""

from pathlib import Path

from playwright.sync_api import sync_playwright

WEB = Path(__file__).resolve().parent.parent / "web"
SIZES = {"icon-512": 512, "icon-192": 192, "apple-touch-icon": 180}

# Runs in the page with `web/icons.js` in scope, its exports made plain declarations.
SVG = """
(() => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">\
<rect width="512" height="512" rx="0" fill="#c1272d"/>\
<g transform="translate(256 256) scale(2.18) translate(-100 -100)">\
<path d="${capPath()}" fill="#7c1016" transform="translate(0 7)"/>\
<path d="${capPath()}" fill="#ff9f1c"/>\
<circle cx="100" cy="100" r="75" fill="none" stroke="#ffc46b" stroke-width="4"/>\
<path d="M38 78a66 66 0 0 1 36-38" fill="none" stroke="#fff1d6" stroke-width="7" \
stroke-linecap="round"/>\
</g>\
<g transform="translate(256 256) rotate(-8) scale(4.7) translate(-31 -34)" \
stroke="#1a1210" stroke-width="3" stroke-linejoin="round" stroke-linecap="round" \
fill="none">${ART.cana[1]}</g>\
</svg>`)()
"""


BADGE = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><g fill="#fff">'
    '<path d="M17 27h30l-3 32H20z"/>'
    '<path d="M15 24c-5-7 2-15 9-11 3-8 15-8 18 0 7-4 14 4 8 11z"/>'
    '<path d="M47 31h5c6 0 6 18-2 18h-5l.5-5h3c4 0 3-8 1-8h-3z"/>'
    "</g></svg>"
)
BADGE_SIZE = 96
FILL = "<style>body{margin:0}svg{display:block;width:100vw}</style>"


def main() -> None:
    drawings = (WEB / "icons.js").read_text().replace("export ", "")
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        svg = page.evaluate(f"{{ {drawings}\n{SVG} }}")
        for name, size in SIZES.items():
            page.set_viewport_size({"width": size, "height": size})
            page.set_content(FILL + svg)
            page.screenshot(path=WEB / f"{name}.png")
            print(f"web/{name}.png ({size} px)")
        browser.close()
        # The full browser, not the headless shell: the two smooth a transparent edge
        # differently, and the committed badge is the full browser's.
        browser = p.chromium.launch(channel="chromium")
        page = browser.new_page(viewport={"width": BADGE_SIZE, "height": BADGE_SIZE})
        page.set_content(FILL + BADGE)
        page.screenshot(path=WEB / "badge-96.png", omit_background=True)
        print(f"web/badge-96.png ({BADGE_SIZE} px)")
        browser.close()


if __name__ == "__main__":
    main()
