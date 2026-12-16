"""Paint what a room's pictures do not show, with Gemini.

A view that looks elsewhere, or a view without its furniture:

    python3 paint.py widen NAME --yaw D --pitch D --fov-y D VIEW.json [VIEW.json ...]
                           [--size N] [--ceiling] [--outdoors] [--note TEXT]
                           [--style FILE] [--pay]
    python3 paint.py empty VIEW.json --things "the bed, the chair, the desk"
                           [--note TEXT] [--style FILE] [--pay]

Both print the request and its cost and stop there; add `--pay` to make the
call, paid with the package's Gemini key from the Keychain (`ledger.py`).

`widen` lays the given views (view.py), in order of trust, into a new square
view from the same spot looking along `--yaw`/`--pitch`, leaves the rest flat
green and asks Gemini to finish it. The known pixels are put back over the
answer, so only the new part is Gemini's. Writes NAME.png and NAME.json beside
the first view. It reports how far the answer's known part moved from where
it was sent: a large number means Gemini repainted the view instead of
finishing it, and the take should be thrown away. `--ceiling` is for a view
turned up: the unknown part goes as a blur of the ceiling around it, because
from flat green Gemini paints the room a second time above itself. `--outdoors`
asks for ground, walls and open sky instead of a room.

`empty` asks for the view's picture with `--things` removed and records it as
the view's `behind`.

Both also write `<name>-review.jpg`, what was sent beside what came back: look
at it before building on the view. Gemini sometimes paints a corner, a door
or a lamp the room does not have (room.py asks after each one).

Every paid call is appended to the package's cost ledger (`ledger.py`:
`costs/ledger.jsonl` in the worlds folder) with Gemini's token counts, under
`--story`, `--chapter` and the room the views' folder is in; a call that would
take what the ledger holds for that room past `--max-usd` is refused.
`--style` names a JSON file whose `style` text is added to the prompt (the
series' art bible).
"""

import argparse
import base64
import json
import time
import urllib.request
from pathlib import Path

import cv2
import folders
import ledger
import numpy as np
from scipy import ndimage
from view import View, bilinear

MODEL = "gemini-3.1-flash-image"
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

CEILING = """This picture looks up at the ceiling of a small room. \
Its lower part is finished. \
The smooth, blurred, featureless area in its upper part is unfinished: \
it is the same flat plaster ceiling, directly overhead. \
Repaint only that blurred area as the sharp, detailed continuation \
of the ceiling already painted: the same cracked, stained plaster and the same light. \
Keep the finished part EXACTLY as it is, pixel for pixel: \
same camera, same framing, same objects in the same places. \
Add NOTHING: no wall, cornice, door, window, lamp, beam or object in the blurred area; \
it is bare ceiling from edge to edge. No border, no frame, no vignette."""

WIDEN_OUTDOORS = """This picture is an unfinished wide-angle view of a place OUTDOORS, \
seen from the middle of it. \
The flat pure green (#00FF00) area is not part of the place: \
it is the part that has not been painted yet. \
Finish the picture: replace every green pixel with what the place looks like there, \
continuing the ground, the walls or fences, the plants along them and the open sky, \
their cracks, stains, light and perspective seamlessly from the painted part. \
Keep the painted part EXACTLY as it is, pixel for pixel: \
same camera, same framing, same objects in the same places. \
Anything cut by the green edge continues naturally: \
a wall or a fence goes on straight, at the same height, \
until it leaves the picture, with no gap, end or opening. \
The new sky has the same colour, brightness and clouds as the sky already painted. \
Add NOTHING the painted part does not show: \
no ceiling, roof, building, door, lamp, person, sign or object. \
No border, no frame, no vignette, and no green left anywhere."""

SKY = """This picture looks up at the open sky, OUTDOORS. \
Its lower part is finished. \
The smooth, blurred, featureless area in its upper part is unfinished: \
it is the same sky, directly overhead. \
Repaint only that blurred area as the natural continuation \
of the sky already painted: the same clouds, colour and brightness. \
Keep the finished part EXACTLY as it is, pixel for pixel: \
same camera, same framing, same objects in the same places. \
Add NOTHING: no ceiling, roof, wall, tree, wire, bird, sun or moon; \
it is bare sky from edge to edge. No border, no frame, no vignette."""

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


def room_of(folder: Path, story: str, chapter: str | None) -> dict:
    """What the ledger files a call under; the room is the views' folder's."""
    return {"story": story, "chapter": chapter, "scene": folder.resolve().parent.name}


def ask(
    prompt: str,
    picture: np.ndarray,
    aspect: str,
    room: dict,
    label: str,
    max_usd: float,
) -> np.ndarray:
    """One paid Gemini edit of `picture`; returns the answer and logs the call.

    Both pictures are RGB bytes. `room` is the call's story, chapter and scene.
    """
    log = ledger.path_in(folders.worlds_dir())
    spent = ledger.spent(log, room["story"], room["scene"])
    if spent + ledger.picture_usd(MODEL) > max_usd:
        raise SystemExit(
            f"Refused: US${spent:.2f} spent,"
            f" and this call would pass the US${max_usd:.2f} cap."
        )
    key, project = ledger.gemini_key()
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
    row = ledger.gemini_row(
        MODEL,
        data.get("usageMetadata") or {},
        **room,
        project=project,
        request_id=data.get("responseId"),
        note=label,
    )
    ledger.append(log, row)
    if image is None:
        raise SystemExit(f"No image in the answer: {json.dumps(data)[:400]}")
    print(
        f"  {label}: {seconds:.0f} s, US${row['usd']:.4f};"
        f" US${spent + row['usd']:.2f} spent on this room, in {log}"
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


def blurred(laid: np.ndarray, known: np.ndarray) -> np.ndarray:
    """The picture with its unknown part as a blur of the nearest known colours.

    Asked to finish a view turned up from flat green, Gemini paints a second
    room above the first; a ceiling-coloured blur it sharpens into ceiling.
    """
    _, (row, col) = ndimage.distance_transform_edt(known < 1, return_indices=True)
    soft = cv2.GaussianBlur(laid[row, col], (0, 0), laid.shape[0] / 30)
    return np.where(known[..., None] > 0, laid, soft).astype(np.uint8)


def toned(answer: np.ndarray, laid: np.ndarray, known: np.ndarray) -> np.ndarray:
    """The answer, its tone shifted near the known part to meet it without a step.

    Gemini gives the known part back a little lighter or darker and carries that
    into what it paints. The shift is measured on the known part, and fades out
    away from it.
    """
    small = (256, 256)
    weight = cv2.resize(known, small, interpolation=cv2.INTER_AREA)
    off = (laid.astype(np.float32) - answer) * known[..., None]
    off = cv2.resize(off, small, interpolation=cv2.INTER_AREA)
    sigma = small[0] / 16
    near = cv2.GaussianBlur(weight, (0, 0), sigma)[..., None]
    shift = cv2.GaussianBlur(off, (0, 0), sigma) / (near + 0.03)
    shift = cv2.resize(shift, answer.shape[1::-1], interpolation=cv2.INTER_CUBIC)
    return np.clip(answer + shift, 0, 255)


def review_sheet(path: Path, sent: np.ndarray, painted: np.ndarray) -> None:
    """What was sent beside what came back, small: one look shows what Gemini added."""
    side = 1024
    small = [
        cv2.resize(p, (side, side), interpolation=cv2.INTER_AREA)
        for p in (sent, painted)
    ]
    sheet = cv2.cvtColor(np.hstack(small), cv2.COLOR_RGB2BGR)
    cv2.imwrite(str(path), sheet, [cv2.IMWRITE_JPEG_QUALITY, 85])


def widen(
    name: str,
    sources: list[Path],
    yaw: float,
    pitch: float,
    fov_y: float,
    *,
    size: int = 2048,
    ceiling: bool = False,
    outdoors: bool = False,
    note: str = "",
    style: str = "",
    pay: bool = False,
    max_usd: float = 2.0,
    story: str = "samantha",
    chapter: str | None = None,
) -> bool:
    """Paint the view `name` around the views in `sources`; False when nothing is spent.

    Writes NAME.png and NAME.json beside the first source, NAME-sent.png (what
    Gemini was given) and NAME-review.jpg (that beside the result). With
    `ceiling`, for a view turned up, the unknown part is sent as a blur of the
    ceiling around it and not as green. `outdoors` asks for a place under the
    open sky instead of a room.
    """
    views = [View.read(p) for p in sources]
    folder = sources[0].parent
    target = View(folder / f"{name}.json", folder / f"{name}.png", yaw, pitch, fov_y)
    laid, covered = lay(views, target, size)
    known = (covered > 0.999).astype(np.float32)
    sent = np.where(known[..., None] > 0, laid, GREEN).astype(np.uint8)
    if ceiling:
        sent = blurred(laid, known)
    save(folder / f"{name}-sent.png", sent)
    if outdoors:
        request = SKY if ceiling else WIDEN_OUTDOORS
    else:
        request = CEILING if ceiling else WIDEN
    prompt = "\n\n".join(filter(None, [request, note, style]))
    print(
        f"{name}: {known.mean():.0%} known, {MODEL},"
        f" about US${ledger.picture_usd(MODEL):.2f}\n\n{prompt}\n"
    )
    if not pay:
        sent_file = folder / f"{name}-sent.png"
        print(f"Nothing spent: look at {sent_file} and add --pay.")
        return False
    answer = cv2.resize(
        ask(
            prompt,
            sent,
            "1:1",
            room_of(folder, story, chapter),
            f"widen {name}",
            max_usd,
        ),
        (size, size),
        interpolation=cv2.INTER_AREA,
    )
    save(folder / f"{name}-answer.png", answer)
    shift, difference = moved(sent, answer, known)
    print(f"  the known part moved {shift:.1f} px and differs by {difference:.1f}/255")
    inner = cv2.erode(known, np.ones((2 * FEATHER + 1, 2 * FEATHER + 1), np.uint8))
    keep = cv2.GaussianBlur(inner, (0, 0), FEATHER / 2)[..., None]
    painted = (keep * laid + (1 - keep) * toned(answer, laid, known)).astype(np.uint8)
    save(target.picture, painted)
    review_sheet(folder / f"{name}-review.jpg", sent, painted)
    target.write()
    print(f"✓ {target.path}")
    return True


def empty(
    source: Path,
    things: str,
    *,
    note: str = "",
    style: str = "",
    pay: bool = False,
    max_usd: float = 2.0,
    story: str = "samantha",
    chapter: str | None = None,
) -> bool:
    """Paint the view in `source` without `things`; False when nothing was spent.

    Writes <picture>-empty.png, records it as the view's `behind`, and writes
    <picture>-empty-review.jpg (the view beside it).
    """
    view = View.read(source)
    picture = view.colour()
    h, w = picture.shape[:2]
    prompt = "\n\n".join(filter(None, [EMPTY.format(things=things), note, style]))
    out = view.picture.with_name(f"{view.picture.stem}-empty.png")
    about = ledger.picture_usd(MODEL)
    print(f"{out.name}: {MODEL}, about US${about:.2f}\n\n{prompt}\n")
    if not pay:
        print("Nothing spent: add --pay.")
        return False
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
    room = room_of(view.path.parent, story, chapter)
    label = f"empty {view.picture.stem}"
    answer = ask(prompt, sent, aspect or "1:1", room, label, max_usd)
    answer = cv2.resize(
        answer, (sent.shape[1], sent.shape[0]), interpolation=cv2.INTER_AREA
    )
    if aspect is None:
        answer = answer[top : top + h, left : left + w]
    save(out, answer)
    review_sheet(out.with_name(f"{out.stem}-review.jpg"), picture, answer)
    view.behind = View(view.path, out, view.yaw, view.pitch, view.fov_y)
    view.write()
    print(f"✓ {out}")
    return True


def style_of(path: Path | None) -> str:
    """The style line of a series' art bible, for a prompt."""
    return f"Style: {json.loads(path.read_text())['style']}" if path else ""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("widen", "empty"):
        command = commands.add_parser(name)
        command.add_argument("--pay", action="store_true")
        command.add_argument("--max-usd", type=float, default=2.0)
        command.add_argument("--note", default="")
        command.add_argument("--style", type=Path)
        command.add_argument("--story", default="samantha")
        command.add_argument("--chapter")
        if name == "widen":
            command.add_argument("name")
            command.add_argument("views", type=Path, nargs="+")
            command.add_argument("--yaw", type=float, required=True)
            command.add_argument("--pitch", type=float, required=True)
            command.add_argument("--fov-y", type=float, required=True)
            command.add_argument("--size", type=int, default=2048)
            command.add_argument("--ceiling", action="store_true")
            command.add_argument("--outdoors", action="store_true")
        else:
            command.add_argument("view", type=Path)
            command.add_argument("--things", required=True)
    args = parser.parse_args()
    common = {
        "note": args.note,
        "style": style_of(args.style),
        "pay": args.pay,
        "max_usd": args.max_usd,
        "story": args.story,
        "chapter": args.chapter,
    }
    if args.command == "widen":
        widen(
            args.name,
            args.views,
            args.yaw,
            args.pitch,
            args.fov_y,
            size=args.size,
            ceiling=args.ceiling,
            outdoors=args.outdoors,
            **common,
        )
    else:
        empty(args.view, args.things, **common)


if __name__ == "__main__":
    main()
