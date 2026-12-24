"""Icons of the repo's webs and bots, cut from the Gemini masters in scripts/web_icons/.

Each master is a glossy cartoon subject keyed out to transparency (its prompt is in
scripts/web_icons/prompts.py, with the command that redraws it). This script lays it on its
app's coloured background (a radial gradient, a soft shadow under the subject, a gloss band
on top) and writes every size an app serves, so no icon is edited by hand.

  python3 scripts/generate_web_icons.py be-water-web | biwenger-web | chucknorris-web
      static/icon-192, icon-512, apple-touch-icon (180) and icon-maskable-512.
  python3 scripts/generate_web_icons.py wishlist-web
      web/icon-192, icon-512, apple-touch-icon (180), and the admin set: admin-icon-192,
      admin-icon-512, admin-touch-icon (180).
  python3 scripts/generate_web_icons.py interactive-fiction
      public/apple-touch-icon.png (180), icon-192, icon-512 and icon-maskable-512 (the ones
      public/manifest.webmanifest lists), and the 48 px favicon written into index.html as a
      data: URL, which the reader's CSP allows.
  python3 scripts/generate_web_icons.py site <out_dir>
      <out_dir>/{be-water,biwenger-tools,chucknorris-bot,interactive-fiction}{,-512}.png, 192 and
      512 px: the "Webs y bots" cards of jorgelillo7.github.io (assets/apps/); the 512 px
      ChuckBot is the bot's Telegram picture.

Every icon is opaque (apple-touch-icon must be) and saved as a 256-colour PNG. The maskable one shrinks the subject until all
of it sits inside the safe zone, a centred circle of 40 % of the width.

Needs Pillow.
"""

import base64
import io
import math
import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

REPO = Path(__file__).resolve().parent.parent
MASTERS = REPO / "scripts" / "web_icons" / "masters"
WORK = 1024  # every icon is composed at this size, then reduced with LANCZOS
OPAQUE = 24  # alpha below this is keying fringe, not subject

# Background (centre colour, edge colour) of each icon, and how much of the side the subject spans.
LOOKS = {
    "be-water": ("#1f63c4", "#071b4a", 0.80),
    "biwenger-tools": ("#3fbf68", "#0b4d25", 0.80),
    "chucknorris-bot": ("#e8483a", "#6e0e0e", 0.84),
    "interactive-fiction": ("#6b47c2", "#160b3a", 0.84),
    "wishlist": ("#e5493b", "#7c140f", 0.78),
    "wishlist-admin": ("#3f9f6e", "#123f2b", 0.78),
}
# The farthest subject pixel of a maskable icon, as a fraction of the side: a little inside the
# 0.40 safe circle, so the gloss and outline survive any mask.
MASKABLE_REACH = 0.37

PWA_STATIC = {
    "biwenger-web": (
        "biwenger-tools",
        REPO / "packages" / "biwenger_tools" / "web" / "static",
    ),
    "be-water-web": ("be-water", REPO / "packages" / "be_water" / "web" / "static"),
    "chucknorris-web": (
        "chucknorris-bot",
        REPO / "packages" / "chucknorris_bot" / "bot" / "static",
    ),
}
WISHLIST_WEB = REPO / "packages" / "wishlist" / "web"
FICTION = REPO / "packages" / "interactive_fiction"


def rgb(hex_colour):
    return tuple(int(hex_colour[i : i + 2], 16) for i in (1, 3, 5))


def solid(image):
    return image.getchannel("A").point(lambda a: 255 if a > OPAQUE else 0)


def master(name):
    """The master trimmed to its subject."""
    image = Image.open(MASTERS / f"{name}.png").convert("RGBA")
    return image.crop(solid(image).getbbox())


def blurred_shadow(image, opacity, radius):
    shadow = Image.new("RGBA", image.size, (0, 0, 0, 0))
    shadow.putalpha(image.getchannel("A").point(lambda a: int(a * opacity)))
    return shadow.filter(ImageFilter.GaussianBlur(radius))


def subject(name):
    """What an icon shows: its master, or for the admin list the same gift with a key on it."""
    if name != "wishlist-admin":
        return master(name)
    gift, key = master("wishlist"), master("wishlist-admin-key")
    side = max(gift.size)
    out = Image.new("RGBA", (int(side * 1.18), int(side * 1.12)), (0, 0, 0, 0))
    out.alpha_composite(gift, (0, 0))
    key.thumbnail((int(side * 0.62), int(side * 0.62)), Image.LANCZOS)
    x, y = out.width - key.width, out.height - key.height
    out.alpha_composite(
        blurred_shadow(key, 0.5, side // 60), (x + side // 80, y + side // 50)
    )
    out.alpha_composite(key, (x, y))
    return out


def background(centre, edge):
    """Radial gradient lit from slightly above the middle, with a gloss band across the top."""
    small, a, b = 256, rgb(centre), rgb(edge)
    img = Image.new("RGB", (small, small))
    px = img.load()
    cx, cy, reach = small * 0.5, small * 0.38, small * 0.78
    for y in range(small):
        for x in range(small):
            t = min(1.0, math.hypot(x - cx, y - cy) / reach) ** 1.4
            px[x, y] = tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))
    img = img.resize((WORK, WORK), Image.BICUBIC).convert("RGBA")
    gloss = Image.new("L", (WORK, WORK), 0)
    ImageDraw.Draw(gloss).ellipse(
        [-WORK * 0.35, -WORK * 0.78, WORK * 1.35, WORK * 0.42], fill=34
    )
    white = Image.new("RGBA", (WORK, WORK), (255, 255, 255, 0))
    white.putalpha(gloss.filter(ImageFilter.GaussianBlur(WORK // 40)))
    img.alpha_composite(white)
    return img


def compose(name, maskable=False):
    """The opaque icon at WORK px."""
    centre, edge, span = LOOKS[name]
    art = subject(name)
    if maskable:
        mask, (w, h) = solid(art), art.size
        reach = max(
            math.hypot(x - w / 2, y - h / 2)
            for y in range(0, h, 4)
            for x in range(0, w, 4)
            if mask.getpixel((x, y))
        )
        scale = MASKABLE_REACH * WORK / reach
    else:
        scale = span * WORK / max(art.size)
    art = art.resize(
        (round(art.width * scale), round(art.height * scale)), Image.LANCZOS
    )
    icon = background(centre, edge)
    x, y = (WORK - art.width) // 2, (WORK - art.height) // 2
    icon.alpha_composite(blurred_shadow(art, 0.45, WORK // 70), (x, y + WORK // 40))
    icon.alpha_composite(art, (x, y))
    return icon.convert("RGB")


def reduce(icon, size):
    """The icon at `size` px as a dithered 256-colour PNG: a third of the bytes, no visible loss."""
    return icon.resize((size, size), Image.LANCZOS).quantize(
        256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.FLOYDSTEINBERG
    )


def save(icon, size, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    reduce(icon, size).save(path, optimize=True)
    print("wrote", path.relative_to(REPO) if path.is_relative_to(REPO) else path)


def pwa(target):
    name, static = PWA_STATIC[target]
    icon = compose(name)
    save(icon, 192, static / "icon-192.png")
    save(icon, 512, static / "icon-512.png")
    save(icon, 180, static / "apple-touch-icon.png")
    save(compose(name, maskable=True), 512, static / "icon-maskable-512.png")


def wishlist():
    for name, prefix, touch in (
        ("wishlist", "icon", "apple-touch-icon"),
        ("wishlist-admin", "admin-icon", "admin-touch-icon"),
    ):
        icon = compose(name)
        save(icon, 192, WISHLIST_WEB / f"{prefix}-192.png")
        save(icon, 512, WISHLIST_WEB / f"{prefix}-512.png")
        save(icon, 180, WISHLIST_WEB / f"{touch}.png")


def interactive_fiction():
    icon = compose("interactive-fiction")
    save(icon, 180, FICTION / "public" / "apple-touch-icon.png")
    save(icon, 192, FICTION / "public" / "icon-192.png")
    save(icon, 512, FICTION / "public" / "icon-512.png")
    save(
        compose("interactive-fiction", maskable=True),
        512,
        FICTION / "public" / "icon-maskable-512.png",
    )
    buffer = io.BytesIO()
    reduce(icon, 48).save(buffer, "PNG", optimize=True)
    url = "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()
    page = FICTION / "index.html"
    link = f'<link rel="icon" type="image/png" sizes="48x48" href="{url}" />'
    html, count = re.subn(r'<link rel="icon"[^>]*/>', lambda _: link, page.read_text())
    if count != 1:
        sys.exit(f"{page}: expected one icon link, found {count}")
    page.write_text(html)
    print("wrote", page.relative_to(REPO), f"(favicon, {len(url)} characters)")


def site(out):
    for name in (
        "be-water",
        "biwenger-tools",
        "chucknorris-bot",
        "interactive-fiction",
    ):
        icon = compose(name)
        save(icon, 512, out / f"{name}-512.png")
        save(icon, 192, out / f"{name}.png")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["site"] and len(args) == 2:
        site(Path(args[1]))
    elif args == ["wishlist-web"]:
        wishlist()
    elif args == ["interactive-fiction"]:
        interactive_fiction()
    elif len(args) == 1 and args[0] in PWA_STATIC:
        pwa(args[0])
    else:
        sys.exit(__doc__)
