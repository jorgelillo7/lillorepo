"""Build a scene's room in one command, each painted view looked at before the next.

    python3 room.py SCENE [--series NAME] [--things "the bed, the chair"] [--pay]
                    [--accept VIEW ...] [--retry VIEW] [--note TEXT]
                    [--fov-y D] [--pitch D] [--crop X,Y] [--bounds RIGHT,LEFT]
                    [--outdoors] [--max-usd N] [--splats N] [--keep-depth]

Reads the scene from the series linked at `stories/NAME` (its picture, its
hotspots, and its camera from `3d/worlds.json` when a world was fitted to it
before; else `--fov-y` and `--pitch` say it) and works in the room's folder of
the worlds folder (folders.py). The steps, each skipped once done:

1. The scene's picture, trimmed: the view `front`.
2. Gemini paints, one at a time: `wide` around the picture, `left` and
   `right` turned 40° each way, `up` towards the ceiling, and `wide-empty`,
   the wide view without `--things` (left out when there are none).
3. Depth for every view, then the room (build.py), recorded in
   `own-worlds/worlds.json`.

A painted view is a candidate until someone has looked at it: Gemini sometimes
paints a corner, a door or a lamp the room does not have. After each one the
command shows `<view>-review.jpg` (what was sent beside what came back) and
asks; without a terminal it stops, and is run again with `--accept VIEW` to
keep it or `--retry VIEW` (and `--note`, a sentence for the prompt) to paint
it again. Nothing is painted without `--pay`: the request is printed instead.
Each call is about US$0.10 and is logged in the package's cost ledger
(`ledger.py`); a call that would take what it holds for the room past
`--max-usd` is refused.

`--outdoors` is for a scene under the open sky: give it on every run of that room.

Depth maps are deleted once the room is built, unless `--keep-depth`: they
are large and free to compute again.
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

import build
import cv2
import folders
import paint
from view import View

HERE = Path(__file__).resolve().parent
STORIES = HERE.parents[2] / "stories"
TRIM = 0.035
"""The fraction of its width trimmed off each edge of a picture with no fitted world."""
SIDE_TURN = 40.0
UP_TILT = 30.0


def scene_of(
    series: Path, scene_id: str, args: argparse.Namespace
) -> tuple[dict, Path, str]:
    """The scene as build.py wants it, its picture, and the chapter it is in."""
    found, chapter = None, ""
    for file in sorted(series.glob("*-scenes.json")):
        if not found:
            found = json.loads(file.read_text())["scenes"].get(scene_id)
            chapter = file.name.split("-")[0]
    if not found:
        raise SystemExit(f'No scene "{scene_id}" in {series}/*-scenes.json.')
    worlds = series / "3d/worlds.json"
    fitted = json.loads(worlds.read_text()).get(scene_id, {}) if worlds.exists() else {}
    picture = series / "art-originals" / Path(found["image"]).name
    if fitted.get("picture"):
        picture = series / "3d" / fitted["picture"]
    elif not picture.exists():
        picture = series / found["image"]
    height, width = cv2.imread(str(picture)).shape[:2]
    numbers = lambda text: [float(n) for n in text.split(",")]  # noqa: E731
    scene = {
        "aspect": found["aspect"],
        "hotspots": [
            {"label": h["label"], "rect": h["rect"]} for h in found["hotspots"]
        ],
        "crop": fitted.get("crop", [TRIM, round(TRIM * width / height, 5)]),
        **{
            key: fitted[key]
            for key in ("fovY", "pitch", "bounds", "dolly")
            if key in fitted
        },
    }
    if args.crop:
        scene["crop"] = numbers(args.crop)
    if args.bounds:
        scene["bounds"] = numbers(args.bounds)
    if args.fov_y is not None:
        scene["fovY"] = args.fov_y
    if args.pitch is not None:
        scene["pitch"] = args.pitch
    if "fovY" not in scene or "pitch" not in scene:
        raise SystemExit(
            f'"{scene_id}" has no fitted camera in 3d/worlds.json:'
            " give --fov-y and --pitch (a room's picture is usually 44–47° tall,"
            " looking 9–10° down)."
        )
    return scene, picture, chapter


def reviewed(views: Path) -> dict[str, str]:
    path = views / "review.json"
    return json.loads(path.read_text()) if path.exists() else {}


def mark(views: Path, name: str, state: str) -> None:
    states = {**reviewed(views), name: state}
    (views / "review.json").write_text(json.dumps(states, indent=1) + "\n")


def look(views: Path, name: str, scene_id: str) -> bool:
    """Ask whether a painted view is kept; exits when there is no one to ask."""
    sheet = views / f"{name}-review.jpg"
    if not sheet.exists():
        sheet = views / f"{name}.png"
    if not sys.stdin.isatty():
        raise SystemExit(
            f"\nLook at {sheet}\n(a review sheet shows what Gemini was given, left,"
            " and the view, right)."
            f" Then run again with:\n  --accept {name}   to keep it\n"
            f'  --retry {name} [--note "…"] --pay   to paint it again'
        )
    subprocess.run(["open", str(sheet)], check=False)
    answer = input(f"{scene_id}: keep the view «{name}»? [y]es / [r]etry / [q]uit: ")
    if answer.strip().lower().startswith("y"):
        return True
    if answer.strip().lower().startswith("r"):
        return False
    raise SystemExit("Stopped: the view is still a candidate.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("scene")
    parser.add_argument("--series", default="samantha")
    parser.add_argument("--things", default="")
    parser.add_argument("--pay", action="store_true")
    parser.add_argument("--accept", nargs="+", default=[], metavar="VIEW")
    parser.add_argument("--retry", metavar="VIEW")
    parser.add_argument("--note", default="")
    parser.add_argument("--fov-y", type=float)
    parser.add_argument("--pitch", type=float)
    parser.add_argument("--crop", metavar="X,Y")
    parser.add_argument("--bounds", metavar="RIGHT,LEFT")
    parser.add_argument("--outdoors", action="store_true")
    parser.add_argument("--max-usd", type=float, default=2.0)
    parser.add_argument("--splats", type=int, default=0)
    parser.add_argument("--keep-depth", action="store_true")
    args = parser.parse_args()

    series = STORIES / args.series
    if not series.exists():
        raise SystemExit(f"No {series}: link the series first (the package README).")
    scene, picture, chapter = scene_of(series, args.scene, args)
    room = folders.room_dir(args.scene)
    views = room / "views"
    bible = series / "art-bible.json"
    style = paint.style_of(bible if bible.exists() else None)
    paying = {
        "style": style,
        "pay": args.pay,
        "max_usd": args.max_usd,
        "story": args.series,
        "chapter": chapter,
    }

    front = views / "front.json"
    if not front.exists():
        import start

        start.start(picture, scene, views)
    for name in args.accept:
        mark(views, name, "accepted")
    if args.retry:
        mark(views, args.retry, "candidate")

    pitch = scene["pitch"]
    right, left = scene.get("bounds", [-SIDE_TURN, SIDE_TURN])
    file = lambda name: views / f"{name}.json"  # noqa: E731
    steps: list[tuple[str, dict]] = [
        ("wide", {"sources": [front], "yaw": 0, "pitch": pitch, "fov_y": 90}),
        (
            "left",
            {
                "sources": [front, file("wide")],
                "yaw": SIDE_TURN,
                "pitch": pitch,
                "fov_y": 90,
            },
        ),
        (
            "right",
            {
                "sources": [front, file("wide")],
                "yaw": -SIDE_TURN,
                "pitch": pitch,
                "fov_y": 90,
            },
        ),
        (
            "up",
            {
                "sources": [front, *(file(n) for n in ("wide", "left", "right"))],
                "yaw": round((right + left) / 2),
                "pitch": pitch + UP_TILT,
                "fov_y": 90,
                "ceiling": True,
            },
        ),
    ]
    if args.things:
        steps.append(("wide-empty", {}))

    for name, how in steps:
        while reviewed(views).get(name) != "accepted":
            picture_file = views / f"{name}.png"
            if args.retry == name or not picture_file.exists():
                note = args.note if args.retry == name else ""
                if name == "wide-empty":
                    done = paint.empty(file("wide"), args.things, note=note, **paying)
                else:
                    done = paint.widen(
                        name,
                        how["sources"],
                        how["yaw"],
                        how["pitch"],
                        how["fov_y"],
                        ceiling=how.get("ceiling", False),
                        outdoors=args.outdoors,
                        note=note,
                        **paying,
                    )
                if not done:
                    raise SystemExit(f"Stopped before painting «{name}»: add --pay.")
                args.retry = None
                mark(views, name, "candidate")
            if look(views, name, args.scene):
                mark(views, name, "accepted")
            else:
                args.retry = name

    order = [file(n) for n in ("front", "wide", "left", "right", "up")]
    import depth

    depth.run(order)
    entry = build.build(
        scene,
        args.scene,
        [View.read(p) for p in order],
        room,
        args.splats,
        outdoors=args.outdoors,
    )
    print(f"  recorded in {folders.record(args.scene, entry)}")
    if not args.keep_depth:
        for npz in views.glob("*.npz"):
            npz.unlink()


if __name__ == "__main__":
    main()
