"""Start a room from a scene's picture: trim its dark frame and write the first view.

    python3 start.py PICTURE --scene SCENE.json --out DIR [--inset FRACTION]

SCENE.json holds the scene's `fovY`, `pitch` and `crop` (the fractions of the
width and height trimmed from each side, as worlds.json has them). Writes
DIR/front.png and DIR/front.json (view.py). `--inset` is how much more of the
picture's edge, as a fraction of its width, the room should not trust: the
series' vignette darkens the edge past the trimmed frame. Keep it thin: what
it covers (a lamp's cord at the top) is painted again by Gemini, differently.
"""

import argparse
import json
from pathlib import Path

import cv2
from view import View


def start(source: Path, scene: dict, out: Path, inset: float = 0.008) -> Path:
    """Write `out`/front.png and front.json from a scene's picture; returns the view."""
    picture = cv2.imread(str(source))
    h, w = picture.shape[:2]
    mx, my = round(w * scene["crop"][0]), round(h * scene["crop"][1])
    out.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out / "front.png"), picture[my : h - my, mx : w - mx])
    view = View(
        out / "front.json", out / "front.png", 0.0, scene["pitch"], scene["fovY"], inset
    )
    view.write()
    print(
        f"{view.path}: {w - 2 * mx}×{h - 2 * my},"
        f" fovY {scene['fovY']}°, pitch {scene['pitch']}°"
    )
    return view.path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("picture", type=Path)
    parser.add_argument("--scene", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--inset", type=float, default=0.008)
    args = parser.parse_args()
    start(args.picture, json.loads(args.scene.read_text()), args.out, args.inset)


if __name__ == "__main__":
    main()
