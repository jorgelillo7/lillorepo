"""Schedule `snipe_bid.py` on this Mac with launchd, or cancel it.

    python3 packages/biwenger_tools/scripts/schedule_bid.py \\
        --player 30477 --amount 30300000 --at "2026-12-06 06:55"   # dry run
    ... --apply                     # writes the launchd job and loads it
    ... --cancel --player 30477     # unloads it and deletes its file

The job runs `snipe_bid.py --apply` once, at the given Madrid time, with
`venv-scripts/` at the repo root: a venv built from `requirements_lock.txt` on
Python 3.14, gitignored, made here if it is missing. Each job is named after its
player (`com.lillorepo.bid.<id>`), logs to `~/Library/Logs/bid-<id>.log`, and is
guarded by its date, so a calendar trigger that fires again a year later does
nothing. The Mac must be awake at that time, lid open; this script keeps it so
with `caffeinate` until five minutes after.

Stdlib only, so it runs on the Mac's own `python3`.
"""

import argparse
import os
import plistlib
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
VENV = REPO / "venv-scripts"
PYTHON = VENV / "bin" / "python"
SNIPE = REPO / "packages" / "biwenger_tools" / "scripts" / "snipe_bid.py"
AGENTS = Path.home() / "Library" / "LaunchAgents"
LOGS = Path.home() / "Library" / "Logs"


def label(player: int) -> str:
    return f"com.lillorepo.bid.{player}"


def job(player: int, amount: int, at: datetime) -> dict:
    """The launchd job: `snipe_bid.py --apply` once at `at` (local time)."""
    return {
        "Label": label(player),
        "WorkingDirectory": str(REPO),
        "EnvironmentVariables": {"PYTHONPATH": str(REPO)},
        "ProgramArguments": [
            str(PYTHON),
            str(SNIPE),
            "--player",
            str(player),
            "--amount",
            str(amount),
            "--date",
            at.date().isoformat(),
            "--apply",
        ],
        "StartCalendarInterval": {
            "Month": at.month,
            "Day": at.day,
            "Hour": at.hour,
            "Minute": at.minute,
        },
        "StandardOutPath": str(LOGS / f"bid-{player}.log"),
        "StandardErrorPath": str(LOGS / f"bid-{player}.log"),
    }


def _domain() -> str:
    return f"gui/{os.getuid()}"


def _ensure_venv() -> None:
    if PYTHON.exists():
        return
    print(f"Creando {VENV} desde requirements_lock.txt…")
    subprocess.run(["python3.14", "-m", "venv", str(VENV)], check=True)
    subprocess.run(
        [
            str(PYTHON),
            "-m",
            "pip",
            "install",
            "-q",
            "-r",
            str(REPO / "requirements_lock.txt"),
        ],
        check=True,
    )


def cancel(player: int) -> int:
    path = AGENTS / f"{label(player)}.plist"
    subprocess.run(
        ["launchctl", "bootout", f"{_domain()}/{label(player)}"], check=False
    )
    path.unlink(missing_ok=True)
    print(f"Cancelada la puja programada por {player}.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--player", type=int, required=True)
    parser.add_argument("--amount", type=int)
    parser.add_argument("--at", help='local time, "YYYY-MM-DD HH:MM"')
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--cancel", action="store_true")
    args = parser.parse_args()

    if args.cancel:
        return cancel(args.player)
    if args.amount is None or args.at is None:
        parser.error("--amount and --at are required to schedule")
    at = datetime.strptime(args.at, "%Y-%m-%d %H:%M")
    if at <= datetime.now():
        parser.error(f"{args.at} is already past")

    print(f"Puja de {args.amount:,} € por {args.player} el {at:%d/%m a las %H:%M}.")
    if not args.apply:
        print("Ensayo: nada programado. Repite con --apply.")
        return 0

    _ensure_venv()
    AGENTS.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    path = AGENTS / f"{label(args.player)}.plist"
    subprocess.run(
        ["launchctl", "bootout", f"{_domain()}/{label(args.player)}"],
        check=False,
        capture_output=True,
    )
    path.write_bytes(plistlib.dumps(job(args.player, args.amount, at)))
    subprocess.run(["launchctl", "bootstrap", _domain(), str(path)], check=True)
    awake = int((at + timedelta(minutes=5) - datetime.now()).total_seconds())
    subprocess.Popen(["caffeinate", "-ims", "-t", str(awake)], start_new_session=True)
    print(f"Programada. Registro: {LOGS / f'bid-{args.player}.log'}")
    print(
        f"Cancelar: python3 {Path(__file__).relative_to(REPO)}"
        f" --cancel --player {args.player}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
