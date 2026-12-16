"""Monocular depth for views, with MoGe-2 (MIT code; CC BY-NC-SA 4.0 weights).

    python3 depth.py VIEW.json [VIEW.json ...] [--model NAME] [--max-side N] [--force]

For each view (view.py), and its `behind` picture if it has one, writes
`<picture>.npz` beside the picture and records it in the view: `depth` (metres
along the optical axis, float32, the picture's size; inf where the model found
no surface) and `fov_y_model`, the field of view the model would have guessed.
The depth is computed for the view's own field of view, so a point of the
picture unprojects along its own ray. A picture that already has depth is
skipped unless `--force`.
"""

import argparse
import time
from pathlib import Path

import cv2
import numpy as np
import torch
from moge.model.v2 import MoGeModel
from view import View

DEFAULT_MODEL = "microsoft/moge-2-vitb-normal"


def estimate(
    model: MoGeModel, picture: np.ndarray, fov_y: float, max_side: int
) -> dict[str, np.ndarray]:
    """Depth of an RGB picture seen with `fov_y` degrees, and the model's own guess."""
    h, w = picture.shape[:2]
    scale = min(1.0, max_side / max(h, w))
    small = cv2.resize(
        picture, (round(w * scale), round(h * scale)), interpolation=cv2.INTER_AREA
    )
    fov_x = np.degrees(2 * np.arctan(np.tan(np.radians(fov_y) / 2) * w / h))
    image = torch.from_numpy(small).permute(2, 0, 1).float() / 255
    with torch.inference_mode():
        fitted = model.infer(image, fov_x=float(fov_x), use_fp16=False)
        free = model.infer(image, use_fp16=False)
    depth = fitted["depth"].numpy().astype(np.float32)
    depth[~fitted["mask"].numpy()] = np.inf
    # Intrinsics are normalised by the picture's size: fy is focal length / height.
    fov_y_model = np.degrees(2 * np.arctan(0.5 / float(free["intrinsics"][1, 1])))
    return {
        "depth": cv2.resize(depth, (w, h), interpolation=cv2.INTER_NEAREST),
        "fov_y_model": np.float32(fov_y_model),
    }


def run(
    views: list[Path],
    model_name: str = DEFAULT_MODEL,
    max_side: int = 1400,
    force: bool = False,
) -> None:
    """Compute and record the depth of each view with none (or of all, with `force`)."""
    model = None
    for path in views:
        view = View.read(path)
        for target in filter(None, (view, view.behind)):
            out = target.picture.with_suffix(".npz")
            if not out.exists() or force:
                model = model or MoGeModel.from_pretrained(model_name).eval()
                start = time.monotonic()
                result = estimate(model, target.colour(), view.fov_y, max_side)
                np.savez_compressed(out, **result)
                finite = result["depth"][np.isfinite(result["depth"])]
                print(
                    f"{out.name}: depth {finite.min():.2f}–{finite.max():.2f} m,"
                    f" model's own fovY {result['fov_y_model']:.1f}°"
                    f" (used {view.fov_y:.1f}°), {time.monotonic() - start:.0f} s"
                )
            target.depth = out
        view.write()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("views", type=Path, nargs="+")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--max-side", type=int, default=1400)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    run(args.views, args.model, args.max_side, args.force)


if __name__ == "__main__":
    main()
