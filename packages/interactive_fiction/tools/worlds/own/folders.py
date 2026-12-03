"""Where a built room's files are kept: the worlds folder, outside the repository.

The worlds folder is the environment variable IF_WORLDS_DIR or, without it,
`…/game-assets/interactive-fiction` in the Google Drive synced on this Mac, as
for the stories build (`scripts/worlds.ts`). A room built here goes to
`own-worlds/<scene>/` inside it, with its views in `views/`; `own-worlds/worlds.json`
lists every built room as the stories build reads it.
"""

import json
import os
from pathlib import Path

DRIVE_FOLDER = "Mi unidad/Proyectos personales/backups/game-assets/interactive-fiction"
OWN_WORLDS = "own-worlds"


def worlds_dir() -> Path:
    """The worlds folder; exits when there is none."""
    if os.environ.get("IF_WORLDS_DIR"):
        return Path(os.environ["IF_WORLDS_DIR"])
    drives = (Path.home() / "Library/CloudStorage").glob(
        f"GoogleDrive-*/{DRIVE_FOLDER}"
    )
    found = sorted(d for d in drives if d.is_dir())
    if not found:
        raise SystemExit("Set IF_WORLDS_DIR: no synced Drive folder found.")
    return found[0]


def room_dir(scene: str) -> Path:
    """The folder of one built room."""
    return worlds_dir() / OWN_WORLDS / scene


def record(scene: str, entry: dict) -> Path:
    """Write a room's entry into `own-worlds/worlds.json`, keeping the other rooms'.

    What a hand added to the room's entry before (a cut-out, say) is kept too.
    """
    path = worlds_dir() / OWN_WORLDS / "worlds.json"
    worlds = json.loads(path.read_text()) if path.exists() else {}
    worlds[scene] = {**worlds.get(scene, {}), **entry}
    path.write_text(json.dumps(worlds, indent=1, ensure_ascii=False) + "\n")
    return path
