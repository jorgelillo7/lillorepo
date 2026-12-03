"""Screenshot rooms at the reader's poses with headless Chrome: a PNG per room and pose.

    python3 shots.py --out DIR --room NAME=ROOM.json [--room ...] [--dolly LABEL ...]
                     [--tilt] [--viewport WIDTHxHEIGHT]

Starts the comparison page's Vite server, opens each room file (see README.md)
and saves DIR/NAME-<pose>.png for head-on, both edges of the bounds and a dolly
towards each LABEL; with `--tilt`, both edges again looking as far up and down
as the reader allows. Also writes DIR/anchors.json: every room's hotspot centres,
to compare where two worlds place the same hotspot. Needs Google Chrome with a
GPU (the splats do not draw without one) and `playwright`.
"""

import argparse
import json
import os
import re
import subprocess
import time
import urllib.request
from pathlib import Path
from urllib.parse import quote

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
PORT = 5320


def wait_for(url: str) -> None:
    for _ in range(80):
        try:
            with urllib.request.urlopen(url):
                return
        except OSError:
            time.sleep(0.25)
    raise RuntimeError(f"{url} did not start.")


def slug(label: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--room", action="append", required=True, metavar="NAME=ROOM.json"
    )
    parser.add_argument("--dolly", action="append", default=[], metavar="LABEL")
    parser.add_argument("--tilt", action="store_true")
    parser.add_argument("--viewport", default="1280x720", metavar="WIDTHxHEIGHT")
    args = parser.parse_args()
    rooms = {
        name: Path(path).resolve()
        for name, path in (r.split("=", 1) for r in args.room)
    }
    args.out.mkdir(parents=True, exist_ok=True)

    allow = os.environ.get("OWN3D_ALLOW", "").split(":") + [
        str(p.parent) for p in rooms.values()
    ]
    vite = subprocess.Popen(
        [str(HERE.parents[2] / "node_modules/.bin/vite"), str(HERE)],
        env={**os.environ, "OWN3D_ALLOW": ":".join(filter(None, allow))},
        stdout=subprocess.DEVNULL,
    )
    anchors = {}
    try:
        wait_for(f"http://localhost:{PORT}/compare.html")
        with sync_playwright() as p:
            browser = p.chromium.launch(
                channel="chrome",
                headless=True,
                args=["--enable-gpu", "--use-angle=metal"],
            )
            width, height = (int(n) for n in args.viewport.split("x"))
            viewport = {"width": width, "height": height}
            page = browser.new_page(viewport=viewport, device_scale_factor=1)
            errors: list[str] = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page_url = f"http://localhost:{PORT}/compare.html"
            for name, path in rooms.items():
                page.goto(f"{page_url}?bare&room={quote(f'/@fs{path}')}")
                page.wait_for_function("window.ready === true", timeout=120_000)
                anchors[name] = page.evaluate("window.anchors")
                poses = [("head", "", 0), ("right", "", 0), ("left", "", 0)]
                poses += [("dolly", label, 0) for label in args.dolly]
                if args.tilt:
                    poses += [(e, "", t) for e in ("right", "left") for t in (1, -1)]
                for pose, label, tilt in poses:
                    where = page.evaluate(
                        "([p, l, t]) => window.pose(p, l || undefined, t)",
                        [pose, label, tilt],
                    )
                    suffix = "-" + slug(label) if label else ""
                    suffix += {1: "-up", -1: "-down"}.get(tilt, "")
                    shot = args.out / f"{name}-{pose}{suffix}.png"
                    page.locator("canvas").screenshot(path=str(shot))
                    print(f"{shot}  ({where})")
            browser.close()
            if errors:
                raise RuntimeError("\n".join(errors))
    finally:
        vite.terminate()
    (args.out / "anchors.json").write_text(
        json.dumps(anchors, indent=1, ensure_ascii=False)
    )


if __name__ == "__main__":
    main()
