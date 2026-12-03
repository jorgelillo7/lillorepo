"""Paint what a room's pictures do not show, with Gemini.

A view that looks elsewhere, or a view without its furniture:

    python3 paint.py widen NAME --yaw D --pitch D --fov-y D VIEW.json [VIEW.json ...]
                           [--size N] [--note TEXT] [--style FILE] [--pay]
    python3 paint.py empty VIEW.json --things "the bed, the chair, the desk"
                           [--note TEXT] [--style FILE] [--pay]

Both print the request and its cost and stop there; add `--pay` to make the
call. Needs GEMINI_API_KEY for a paid call (about US$0.12 each).

`widen` lays the given views (view.py), in order of trust, into a new square
view from the same spot looking along `--yaw`/`--pitch`, leaves the rest flat
green and asks Gemini to finish it. The known pixels are put back over the
answer, so only the new part is Gemini's. Writes NAME.png and NAME.json beside
the first view. It reports how far the answer's known part moved from where
it was sent: a large number means Gemini repainted the view instead of
finishing it, and the take should be thrown away.

`empty` asks for the view's picture with `--things` removed and records it as
the view's `behind`.

Every paid call is appended to `ledger.jsonl` beside the views, with Gemini's
token counts; a call that would take the ledger past `--max-usd` is refused.
`--style` names a JSON file whose `style` text is added to the prompt (the
series' art bible).
"""

import argparse
import base64
import json
import os
import time
import urllib.request
from pathlib import Path

import cv2
import numpy as np
from view import View, bilinear

MODEL = "gemini-3.1-flash-image"
USD_PER_CALL = 0.12
GREEN = np.array([0, 255, 0], np.uint8)
FEATHER = 24
"""Pixels over which the known part fades into the painted part."""

WIDEN = """This picture is an unfinished wide-angle view of the inside of a room, \
seen from the middle of the room. \
The flat pure green (#00FF00) area is not part of the room: \
it is the part that has not been painted yet. \
Finish the picture: replace every green pixel with what the room looks like there, \
continuing the walls, the floor, the ceiling, their edges, tiles, cracks, stains, \
light and perspective seamlessly from the painted part. \
Keep the painted part EXACTLY as it is, pixel for pixel: \
same camera, same framing, same objects in the same places. \
Anything cut by the green edge continues naturally. \
Add NOTHING the painted part does not show: \
no new door, window, furniture, lamp, person, sign or object — \
only the bare walls, floor and ceiling of this same small room. \
No border, no frame, no vignette, and no green left anywhere."""

EMPTY = """Edit the attached picture: remove {things}, \
and everything on or under them, shadows included. \
Where they were, show the empty room exactly as it would look: \
the bare floor and the walls behind, \
continuing their edges, tiles, stains and light. \
Change NOTHING else: same camera, same framing, same walls, doors, windows and lamp, \
pixel for pixel wherever the removed things were not. No border, no frame."""


def lay(views: list[View], target: View, size: int) -> tuple[np.ndarray, np.ndarray]:
    """The views as `target` sees them, and how much of each pixel they cover (0–1)."""
    us, vs = np.meshgrid(
        np.arange(size, dtype=np.float64), np.arange(size, dtype=np.float64)
    )
    directions = target.directions(us, vs, (size, size))
    colour = np.zeros((size, size, 3), np.float32)
    left = np.ones((size, size), np.float32)
    for view in views:
        picture = view.colour()
        h, w = picture.shape[:2]
        u, v, inside = view.project(directions, (w, h))
        share = left * np.where(inside, view.trust(u, v, (w, h)), 0).astype(np.float32)
        colour += share[..., None] * bilinear(picture, u, v)
        left -= share
    covered = 1 - left
    return (colour / np.maximum(covered, 1e-6)[..., None]).astype(np.uint8), covered


def ask(
    prompt: str,
    picture: np.ndarray,
    aspect: str,
    ledger: Path,
    label: str,
    max_usd: float,
) -> np.ndarray:
    """One paid Gemini edit of `picture`; returns the answer and logs the call.

    Both pictures are RGB bytes.
    """
    spent = (
        sum(json.loads(line)["usd"] for line in ledger.read_text().splitlines())
        if ledger.exists()
        else 0.0
    )
    if spent + USD_PER_CALL > max_usd:
        raise SystemExit(
            f"Refused: US${spent:.2f} spent,"
            f" and this call would pass the US${max_usd:.2f} cap."
        )
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise SystemExit("Set GEMINI_API_KEY.")
    jpeg = cv2.imencode(
        ".jpg", cv2.cvtColor(picture, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 95]
    )[1].tobytes()
    body = {
        "contents": [
            {
                "parts": [
                    {
                        "inlineData": {
                            "mimeType": "image/jpeg",
                            "data": base64.b64encode(jpeg).decode(),
                        }
                    },
                    {"text": prompt},
                ]
            }
        ],
        "generationConfig": {
            "responseModalities": ["IMAGE"],
            "imageConfig": {"aspectRatio": aspect, "imageSize": "2K"},
        },
    }
    request = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent",
        data=json.dumps(body).encode(),
        headers={"x-goog-api-key": key, "Content-Type": "application/json"},
    )
    start = time.monotonic()
    with urllib.request.urlopen(request, timeout=300) as response:
        data = json.load(response)
    seconds = time.monotonic() - start
    parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
    image = next((p["inlineData"]["data"] for p in parts if "inlineData" in p), None)
    with ledger.open("a") as log:
        log.write(
            json.dumps(
                {
                    "call": label,
                    "model": MODEL,
                    "usd": USD_PER_CALL,
                    "seconds": round(seconds),
                    "image": image is not None,
                    "usage": data.get("usageMetadata"),
                }
            )
            + "\n"
        )
    if image is None:
        raise SystemExit(f"No image in the answer: {json.dumps(data)[:400]}")
    print(
        f"  {label}: {seconds:.0f} s, about US${USD_PER_CALL:.2f};"
        f" US${spent + USD_PER_CALL:.2f} spent in {ledger}"
    )
    return cv2.cvtColor(
        cv2.imdecode(
            np.frombuffer(base64.b64decode(image), np.uint8), cv2.IMREAD_COLOR
        ),
        cv2.COLOR_BGR2RGB,
    )


def moved(
    sent: np.ndarray, answer: np.ndarray, known: np.ndarray
) -> tuple[float, float]:
    """How far the answer's known part is from what was sent.

    The shift in pixels, and the mean difference of its colours (0–255).
    """
    grey = lambda a: cv2.cvtColor(a, cv2.COLOR_RGB2GRAY).astype(np.float32) * known  # noqa: E731
    (dx, dy), _ = cv2.phaseCorrelate(grey(sent), grey(answer))
    difference = np.abs(sent.astype(np.float32) - answer.astype(np.float32)).mean(
        axis=-1
    )
    return float(np.hypot(dx, dy)), float(difference[known > 0].mean())


def save(path: Path, picture: np.ndarray) -> None:
    cv2.imwrite(str(path), cv2.cvtColor(picture, cv2.COLOR_RGB2BGR))


def widen(args: argparse.Namespace, style: str) -> None:
    views = [View.read(p) for p in args.views]
    folder = args.views[0].parent
    target = View(
        folder / f"{args.name}.json",
        folder / f"{args.name}.png",
        args.yaw,
        args.pitch,
        args.fov_y,
    )
    laid, covered = lay(views, target, args.size)
    known = (covered > 0.999).astype(np.float32)
    sent = np.where(known[..., None] > 0, laid, GREEN).astype(np.uint8)
    save(folder / f"{args.name}-sent.png", sent)
    prompt = "\n\n".join(filter(None, [WIDEN, args.note, style]))
    print(
        f"{args.name}: {known.mean():.0%} known, {MODEL},"
        f" about US${USD_PER_CALL:.2f}\n\n{prompt}\n"
    )
    if not args.pay:
        sent_file = folder / f"{args.name}-sent.png"
        print(f"Nothing spent: look at {sent_file} and add --pay.")
        return
    answer = cv2.resize(
        ask(
            prompt,
            sent,
            "1:1",
            folder / "ledger.jsonl",
            f"widen {args.name}",
            args.max_usd,
        ),
        (args.size, args.size),
        interpolation=cv2.INTER_AREA,
    )
    save(folder / f"{args.name}-answer.png", answer)
    shift, difference = moved(sent, answer, known)
    print(f"  the known part moved {shift:.1f} px and differs by {difference:.1f}/255")
    inner = cv2.erode(known, np.ones((2 * FEATHER + 1, 2 * FEATHER + 1), np.uint8))
    keep = cv2.GaussianBlur(inner, (0, 0), FEATHER / 2)[..., None]
    save(target.picture, (keep * laid + (1 - keep) * answer).astype(np.uint8))
    target.write()
    print(f"✓ {target.path}")


def empty(args: argparse.Namespace, style: str) -> None:
    view = View.read(args.view)
    picture = view.colour()
    h, w = picture.shape[:2]
    prompt = "\n\n".join(
        filter(None, [EMPTY.format(things=args.things), args.note, style])
    )
    out = view.picture.with_name(f"{view.picture.stem}-empty.png")
    print(f"{out.name}: {MODEL}, about US${USD_PER_CALL:.2f}\n\n{prompt}\n")
    if not args.pay:
        print("Nothing spent: add --pay.")
        return
    # Gemini paints fixed shapes: a picture of another shape goes inside a square.
    aspect = next(
        (
            name
            for name, ratio in (("1:1", 1.0), ("16:9", 16 / 9))
            if abs(w / h - ratio) < 0.02
        ),
        None,
    )
    side = max(w, h)
    top, left = (side - h) // 2, (side - w) // 2
    sent = picture
    if aspect is None:
        sent = np.zeros((side, side, 3), np.uint8)
        sent[top : top + h, left : left + w] = picture
    answer = ask(
        prompt,
        sent,
        aspect or "1:1",
        view.path.parent / "ledger.jsonl",
        f"empty {view.picture.stem}",
        args.max_usd,
    )
    answer = cv2.resize(
        answer, (sent.shape[1], sent.shape[0]), interpolation=cv2.INTER_AREA
    )
    if aspect is None:
        answer = answer[top : top + h, left : left + w]
    save(out, answer)
    view.behind = View(view.path, out, view.yaw, view.pitch, view.fov_y)
    view.write()
    print(f"✓ {out}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("widen", "empty"):
        command = commands.add_parser(name)
        command.add_argument("--pay", action="store_true")
        command.add_argument("--max-usd", type=float, default=2.0)
        command.add_argument("--note", default="")
        command.add_argument("--style", type=Path)
        if name == "widen":
            command.add_argument("name")
            command.add_argument("views", type=Path, nargs="+")
            command.add_argument("--yaw", type=float, required=True)
            command.add_argument("--pitch", type=float, required=True)
            command.add_argument("--fov-y", type=float, required=True)
            command.add_argument("--size", type=int, default=2048)
        else:
            command.add_argument("view", type=Path)
            command.add_argument("--things", required=True)
    args = parser.parse_args()
    style = (
        f"Style: {json.loads(args.style.read_text())['style']}" if args.style else ""
    )
    (widen if args.command == "widen" else empty)(args, style)


if __name__ == "__main__":
    main()
