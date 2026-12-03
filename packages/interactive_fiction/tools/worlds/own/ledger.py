"""The cost ledger, as the package's `scripts/ledger.ts` writes it.

One JSON line per paid call in `costs/ledger.jsonl` in the worlds folder,
priced from the package's `prices.json`. Standard library only, so it runs
without the room builder's venv.
"""

import getpass
import json
import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path

PRICES = Path(__file__).resolve().parents[3] / "prices.json"
TOOL = "room.py"
GEMINI_PROJECT = "lillo-historias"
KEYCHAIN_SERVICE = "lillo-gemini-historias"


def gemini_key() -> tuple[str, str]:
    """The paid Gemini key and the Google Cloud project it bills to.

    The package's own, from the macOS Keychain, unless GEMINI_API_KEY names
    another, which must come with GEMINI_PROJECT. Exits when there is none.
    The key is returned to send, and never printed or written.
    """
    key = os.environ.get("GEMINI_API_KEY")
    if key:
        project = os.environ.get("GEMINI_PROJECT")
        if not project:
            raise SystemExit(
                "GEMINI_API_KEY is set without GEMINI_PROJECT: name the Google Cloud"
                " project that key bills to, or unset it to use the Keychain key."
            )
        return key, project
    found = subprocess.run(
        [
            "security",
            "find-generic-password",
            *("-s", KEYCHAIN_SERVICE, "-a", getpass.getuser(), "-w"),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if found.returncode or not found.stdout.strip():
        raise SystemExit(
            f'No Gemini key: none in the Keychain under "{KEYCHAIN_SERVICE}",'
            " and GEMINI_API_KEY is not set."
        )
    return found.stdout.strip(), GEMINI_PROJECT


def price_of(model: str) -> dict:
    """The model's entry in `prices.json`; exits when it has none."""
    price = json.loads(PRICES.read_text()).get(model)
    if not price or price["provider"] != "google":
        raise SystemExit(f'No Gemini price for "{model}" in {PRICES}.')
    return price


def picture_usd(model: str, size: str = "2K") -> float:
    """What one picture costs before its input and thinking tokens."""
    price = price_of(model)
    return (
        price["imageTokens"][size] * price["usdPerMillionTokens"]["outputImage"] / 1e6
    )


def gemini_row(
    model: str,
    usage: dict,
    *,
    story: str,
    chapter: str | None,
    scene: str | None,
    project: str,
    request_id: str | None,
    note: str = "",
) -> dict:
    """The row of one Gemini call, from the answer's `usageMetadata`."""
    per_million = price_of(model)["usdPerMillionTokens"]
    image = sum(
        d["tokenCount"]
        for d in usage.get("candidatesTokensDetails", [])
        if d["modality"] == "IMAGE"
    )
    text = max(0, usage.get("candidatesTokenCount", 0) - image)
    text += usage.get("thoughtsTokenCount", 0)
    tokens = usage.get("promptTokenCount", 0)
    usd = (
        tokens * per_million["input"]
        + image * per_million["outputImage"]
        + text * per_million["outputText"]
    ) / 1e6
    row = {
        "time": datetime.now(UTC)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z"),
        "story": story,
        "chapter": chapter,
        "scene": scene,
        "tool": TOOL,
        "project": project,
        "provider": "google",
        "model": model,
        "input": {"tokens": tokens},
        "output": {
            "imageTokens": image,
            "textTokens": text,
            "images": 1 if image else 0,
        },
        "prices": per_million,
        "usd": round(usd, 6),
        "basis": "measured",
        "requestId": request_id,
    }
    return {**row, "note": note} if note else row


def path_in(worlds: Path) -> Path:
    """The ledger of a worlds folder."""
    return worlds / "costs" / "ledger.jsonl"


def append(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as log:
        log.write(json.dumps(row, ensure_ascii=False) + "\n")


def spent(path: Path, story: str, scene: str) -> float:
    """What this tool has spent on one room, in US$."""
    if not path.exists():
        return 0.0
    rows = (json.loads(line) for line in path.read_text().splitlines() if line.strip())
    return sum(
        row["usd"]
        for row in rows
        if row["tool"] == TOOL and row["story"] == story and row["scene"] == scene
    )
