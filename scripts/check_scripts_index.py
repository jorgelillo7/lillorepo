"""Every `scripts/` folder has a README.md that names each of its scripts.

    python3 scripts/check_scripts_index.py

For each git-tracked folder named `scripts`, the README.md beside the scripts must
name every script in it (as `` `name.ext` ``), and every script name in its tables'
first column must still exist. A script nobody lists is one nobody finds; a row for
a deleted script sends a reader to nothing. Exits 1 on either, naming each.

Skipped: scripts inside a skill (`.claude/skills/…`, `system/skills/…`; the skill's
SKILL.md is their index), `tests/` folders, `node_modules`, and test files
(`test_*`, `conftest.py`, `__init__.py`). Subfolders of a `scripts/` folder are its
own data, not scripts. Stdlib only, the same file in every repo that uses it.
"""

import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path, PurePosixPath

SCRIPT_SUFFIXES = {".py", ".sh", ".ts", ".mjs", ".js", ".gd"}
SKIPPED_PARTS = {"node_modules", "tests", "test"}
SKIPPED_PREFIXES = (".claude/skills/", "system/skills/")
SKIPPED_SKILL_PART = "/.claude/skills/"
NOT_SCRIPTS = re.compile(r"^(test_.*|conftest\.py|__init__\.py)$")
ROW_NAME = re.compile(r"^\|\s*`([^`]+)`")


def _tracked() -> list[str]:
    out = subprocess.run(
        ["git", "ls-files"], capture_output=True, text=True, check=True
    ).stdout
    return out.splitlines()


def scripts_by_folder(paths: list[str]) -> dict[str, set[str]]:
    """`{scripts folder: {script file names}}` for every indexed `scripts/` folder."""
    folders: dict[str, set[str]] = defaultdict(set)
    for path in paths:
        p = PurePosixPath(path)
        if p.parent.name != "scripts" or p.suffix not in SCRIPT_SUFFIXES:
            continue
        if path.startswith(SKIPPED_PREFIXES) or SKIPPED_SKILL_PART in f"/{path}":
            continue
        if SKIPPED_PARTS & set(p.parts) or NOT_SCRIPTS.match(p.name):
            continue
        folders[str(p.parent)].add(p.name)
    return folders


def problems(folder: str, scripts: set[str], readme: str | None) -> list[str]:
    """What is wrong with one folder's index, as lines to print."""
    if readme is None:
        return [f"{folder}/README.md is missing (it indexes {len(scripts)} scripts)"]
    found = []
    for name in sorted(scripts):
        if f"`{name}`" not in readme:
            found.append(f"{folder}/{name} is not in {folder}/README.md")
    listed = {
        m.group(1)
        for line in readme.splitlines()
        if (m := ROW_NAME.match(line.strip()))
        and PurePosixPath(m.group(1)).suffix in SCRIPT_SUFFIXES
        and "/" not in m.group(1)
    }
    for name in sorted(listed - scripts):
        found.append(f"{folder}/README.md lists {name}, which is not in {folder}/")
    return found


def main() -> int:
    found = []
    for folder, scripts in sorted(scripts_by_folder(_tracked()).items()):
        readme_path = Path(folder, "README.md")
        readme = readme_path.read_text() if readme_path.is_file() else None
        found += problems(folder, scripts, readme)
    if found:
        print("Scripts the index does not match:\n")
        print("\n".join(f"  - {line}" for line in found))
        print("\nAdd a row for each new script, and drop the rows of removed ones.")
        return 1
    print("==> scripts index OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
