"""One PNG with every room of manifest.json and its name, for the author to review.

    python3 contact_sheet.py <out.png> [pictures-folder]

The pictures folder defaults to chapter3-art/ in the synced Drive. Needs Pillow.
"""

import glob
import json
import os
import sys

from PIL import Image, ImageDraw, ImageFont

COLUMNS, THUMB_WIDTH, GAP, LABEL = 2, 1280, 32, 76
DRIVE = (
    "~/Library/CloudStorage/GoogleDrive-*/Mi unidad/Proyectos personales"
    "/backups/game-assets/interactive-fiction/chapter3-art"
)


def font(size: int) -> ImageFont.ImageFont:
    for path in (
        "/System/Library/Fonts/Helvetica.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ):
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def main() -> None:
    out = sys.argv[1]
    folder = (
        sys.argv[2] if len(sys.argv) > 2 else glob.glob(os.path.expanduser(DRIVE))[0]
    )
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "manifest.json"), encoding="utf-8") as f:
        rooms = json.load(f)["rooms"]

    thumb_height = THUMB_WIDTH * 9 // 16
    rows = -(-len(rooms) // COLUMNS)
    sheet = Image.new(
        "RGB",
        (
            GAP + COLUMNS * (THUMB_WIDTH + GAP),
            GAP + rows * (thumb_height + LABEL + GAP),
        ),
        "#16181a",
    )
    draw = ImageDraw.Draw(sheet)
    for i, room in enumerate(rooms):
        x = GAP + (i % COLUMNS) * (THUMB_WIDTH + GAP)
        y = GAP + (i // COLUMNS) * (thumb_height + LABEL + GAP)
        with Image.open(os.path.join(folder, room["file"])) as picture:
            sheet.paste(
                picture.convert("RGB").resize(
                    (THUMB_WIDTH, thumb_height), Image.LANCZOS
                ),
                (x, y),
            )
        draw.text(
            (x, y + thumb_height + 8),
            f"{i + 1}. {room['title']}",
            fill="#f2f2f2",
            font=font(34),
        )
        draw.text(
            (x, y + thumb_height + 48),
            f"{room['file']}  ·  {', '.join(room['canon'])}",
            fill="#9aa0a6",
            font=font(20),
        )
    sheet.save(out, optimize=True)
    print(f"{out}: {len(rooms)} rooms, {sheet.width}x{sheet.height}")


if __name__ == "__main__":
    main()
