"""The share card, favicon and touch icon of jorgelillo7.github.io, drawn from its own home.

  python3 scripts/site_share_images.py ~/Projects/jorgelillo7.github.io [--play OUT_DIR]

Writes `assets/og-card.png` (1200x630), `assets/favicon.png` (64) and
`assets/apple-touch-icon.png` (180) in the site's look: a cool paper page, Instrument Sans
condensed for the name, and the projects' icons carrying the colour. The icons are read from
the shelf of the Spanish home (`index.html`, in its order) and the role and focus lines from
its hero, so a new project needs only its card on the home and a rerun of this script.

With `--play OUT_DIR` it also writes the Play developer page's art to OUT_DIR, which Play
Console takes by hand (Perfil de desarrollador): `play-developer-icon.png` (512x512, opaque,
the monogram kept inside the circle Play crops it to) and `play-developer-header.jpg`
(4096x2304, under 1 MB), the Android apps and games of the shelf beside the name.

Needs Pillow and fontTools with brotli (the site's font is a variable woff2).
"""

import html
import re
import sys
import tempfile
from pathlib import Path

from fontTools.ttLib import TTFont
from fontTools.varLib import instancer
from PIL import Image, ImageDraw, ImageFont

PAGE, INK, INK2, MUTED, ACCENT = "#f4f6f7", "#15191c", "#3a4248", "#59626a", "#0d6577"
W, H, MARGIN = 1200, 630, 84


def instance(woff2: Path, width: int, weight: int, out: Path) -> str:
    """A static TTF of the variable font at this width and weight, for Pillow."""
    font = TTFont(woff2)
    font.flavor = None
    instancer.instantiateVariableFont(
        font, {"wdth": width, "wght": weight}, inplace=True
    )
    font.save(out)
    return str(out)


def android_icons(site: Path) -> list[Path]:
    """The shelf's Android apps and games, in the home's order."""
    page = (site / "index.html").read_text(encoding="utf-8")
    cards = re.findall(
        r'<li class="card project-card" data-kind="(apps|games)">\s*<img src="([^"]+)"',
        page,
    )
    return [site / src.lstrip("/") for _, src in cards]


def play_art(site: Path, cond: str, norm: str, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    # Icon: Play shows it in a circle, so the monogram stays well inside it.
    scale, px = 4, 512
    big = Image.new("RGB", (px * scale, px * scale), ACCENT)
    d = ImageDraw.Draw(big)
    d.text(
        (px * scale / 2, px * scale * 0.52),
        "JL",
        font=ImageFont.truetype(cond, int(px * scale * 0.46)),
        fill="#ffffff",
        anchor="mm",
    )
    big.resize((px, px), Image.LANCZOS).save(
        out / "play-developer-icon.png", optimize=True
    )
    # Header: the page colour, the name and the Android icons, centred so any crop keeps them.
    w, h = 4096, 2304
    header = Image.new("RGB", (w, h), PAGE)
    d = ImageDraw.Draw(header)
    name = read_home(site)[0]
    d.text(
        (w / 2, 700), name, font=ImageFont.truetype(cond, 300), fill=INK, anchor="mm"
    )
    d.text(
        (w / 2, 960),
        "Apps y juegos Android",
        font=ImageFont.truetype(norm, 120),
        fill=MUTED,
        anchor="mm",
    )
    icons = android_icons(site)
    size, gap = 300, 70
    x0 = (w - (len(icons) * size + (len(icons) - 1) * gap)) // 2
    for i, icon in enumerate(icons):
        img, mask = rounded(icon, size, round(size * 0.22))
        header.paste(img, (x0 + i * (size + gap), 1250), mask)
    header.save(out / "play-developer-header.jpg", quality=88, optimize=True)


def read_home(site: Path) -> tuple[str, str, str, list[Path]]:
    page = (site / "index.html").read_text(encoding="utf-8")
    name = html.unescape(re.search(r"<h1>(.*?)</h1>", page).group(1))
    role = html.unescape(re.search(r'<p class="role">(.*?)</p>', page).group(1))
    focus = [
        html.unescape(x)
        for x in re.findall(
            r"<li>(.*?)</li>", re.search(r'<ul class="focus">(.*?)</ul>', page).group(1)
        )
    ]
    shelf = re.search(
        r'<ul class="shelf">(.*?)</ul>\s*<div class="code"', page, re.S
    ).group(1)
    icons = [site / src.lstrip("/") for src in re.findall(r'<img src="([^"]+)"', shelf)]
    return name, role, " · ".join(focus), icons


def rounded(path: Path, size: int, radius: int) -> tuple[Image.Image, Image.Image]:
    img = Image.open(path).convert("RGB").resize((size, size), Image.LANCZOS)
    mask = Image.new("L", (size * 4, size * 4), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, size * 4 - 1, size * 4 - 1), radius * 4, fill=255
    )
    return img, mask.resize((size, size), Image.LANCZOS)


def share_card(site: Path, cond: str, norm: str) -> None:
    name, role, focus, icons = read_home(site)
    card = Image.new("RGB", (W, H), PAGE)
    d = ImageDraw.Draw(card)
    d.rectangle((0, 0, W, 10), fill=ACCENT)
    d.text((MARGIN - 4, 92), name, font=ImageFont.truetype(cond, 104), fill=INK)
    d.text((MARGIN, 222), role, font=ImageFont.truetype(norm, 38), fill=INK2)
    d.text((MARGIN, 276), focus, font=ImageFont.truetype(norm, 26), fill=MUTED)
    # Two rows below the text, however many projects there are; the address sits in the
    # bottom-right corner, so the second row stops short of it.
    gap, top, bottom = 24, 360, H - 30
    per_row = -(-len(icons) // 2)
    size = min(
        108,
        (bottom - top - gap) // 2,
        (W - 2 * MARGIN - 250 - (per_row - 1) * gap) // per_row,
    )
    for i, icon in enumerate(icons):
        row, col = divmod(i, per_row)
        img, mask = rounded(icon, size, round(size * 0.22))
        card.paste(img, (MARGIN + col * (size + gap), top + row * (size + gap)), mask)
    d.text(
        (W - 80, H - 54),
        "jorgelillo7.github.io",
        font=ImageFont.truetype(norm, 26),
        fill=ACCENT,
        anchor="rs",
    )
    card.save(site / "assets/og-card.png", optimize=True)


def monogram(cond: str, px: int, radius_frac: float) -> Image.Image:
    scale = 4
    big = Image.new("RGB", (px * scale, px * scale), PAGE)
    d = ImageDraw.Draw(big)
    d.rounded_rectangle(
        (0, 0, px * scale - 1, px * scale - 1),
        int(px * scale * radius_frac),
        fill=ACCENT,
    )
    font = ImageFont.truetype(cond, int(px * scale * 0.62))
    d.text(
        (px * scale / 2, px * scale * 0.52),
        "JL",
        font=font,
        fill="#ffffff",
        anchor="mm",
    )
    return big.resize((px, px), Image.LANCZOS)


def main() -> None:
    site = Path(sys.argv[1]).expanduser()
    play_out = (
        Path(sys.argv[sys.argv.index("--play") + 1]).expanduser()
        if "--play" in sys.argv
        else None
    )
    woff2 = site / "assets/fonts/instrument-sans-latin.woff2"
    with tempfile.TemporaryDirectory() as tmp:
        cond = instance(woff2, 75, 700, Path(tmp) / "cond.ttf")
        norm = instance(woff2, 100, 600, Path(tmp) / "norm.ttf")
        share_card(site, cond, norm)
        monogram(cond, 64, 0.22).save(site / "assets/favicon.png", optimize=True)
        # iOS rounds the corners itself, so the touch icon is a full square.
        monogram(cond, 180, 0).save(site / "assets/apple-touch-icon.png", optimize=True)
        if play_out:
            play_art(site, cond, norm, play_out)
    print("og-card.png, favicon.png and apple-touch-icon.png written")


if __name__ == "__main__":
    main()
