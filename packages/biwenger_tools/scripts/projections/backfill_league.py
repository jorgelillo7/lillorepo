"""Backfill every closed round's per-manager totals and lineups into the ledger.

    PYTHONPATH=. <venv>/bin/python \\
        packages/biwenger_tools/scripts/projections/backfill_league.py
                                # dry run: reads, saves each payload, prints
    ... --apply                 # writes from the saved payloads, no login

`<venv>` is one built from `requirements_lock.txt` on Python 3.14, never the
system `python3` (see `CLAUDE.md`).

Reads `get_round_league` once per round that holds a real outcome but lacks
`league_lineups` or `actual.league_points` (`projection_ledger.backfill_targets`),
sequentially, a second apart, on the authenticated host. Each payload is saved
under `--dir`, and `--apply` writes only from those files, so what lands is what
the dry run showed; it reads only the public round list. It writes by field
path: `league_lineups`, `actual.league_points` where missing (a stored one is
never replaced), and `schema_version` on every document. Before writing it saves
every document under `--dir/before/`; after each round it reads the document back
and stops at the first change outside those three fields. ADC for Firestore;
Biwenger credentials from `.env` for the dry run.
"""

import argparse
import json
import sys
import time
from pathlib import Path

from packages.biwenger_tools.api import config
from packages.biwenger_tools.api.logic import projection_ledger, projection_ledger_store
from packages.biwenger_tools.api.logic.orchestration import build_biwenger_session
from packages.biwenger_tools.sdk.biwenger import fetch_round

DEFAULT_DIR = Path(__file__).parent / ".cache" / "league_rounds"
READ_DELAY = 1.0


WRITTEN = {"league_lineups", "schema_version"}


def _season_rounds() -> list:
    return (fetch_round().get("season") or {}).get("rounds") or []


def _unexpected_change(before: dict, after: dict) -> list[str]:
    """Fields that differ between two readings of a document other than the
    ones this script writes; `actual` is compared without `league_points`."""
    keys = (set(before) | set(after)) - WRITTEN - {"actual"}
    changed = sorted(k for k in keys if before.get(k) != after.get(k))
    rest = [
        {k: v for k, v in (doc.get("actual") or {}).items() if k != "league_points"}
        for doc in (before, after)
    ]
    if rest[0] != rest[1]:
        changed.append("actual")
    return changed


def _points_diff(stored: list | None, read: list) -> str:
    """How the stored `league_points` compare with the payload's."""
    if stored is None:
        return "se añaden"
    before = {row["id"]: row["points"] for row in stored}
    after = {row["id"]: row["points"] for row in read}
    if before == after:
        return "ya guardados, iguales"
    return f"ya guardados, DISTINTOS ({before} frente a {after}); no se tocan"


def _verified(season: str, round_id: int, before: dict) -> bool:
    """Read the round back; print and refuse when anything else changed."""
    after = next(
        d for d in projection_ledger_store.list_all() if d.get("round_id") == round_id
    )
    changed = _unexpected_change(before, after)
    if changed:
        print(f"{round_id}: cambió {changed}, que no debía. Se para aquí.")
        return False
    print(f"{round_id}: escrito, nada más cambió.")
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--dir", type=Path, default=DEFAULT_DIR)
    args = parser.parse_args()

    season_rounds = _season_rounds()
    finished = projection_ledger.finished_matchdays(
        season_rounds,
        {r.get("id") for r in season_rounds if r.get("status") == "finished"},
    )
    documents = projection_ledger_store.list_all()
    by_id = {d.get("round_id"): d for d in documents}
    targets = projection_ledger.backfill_targets(documents, finished)
    args.dir.mkdir(parents=True, exist_ok=True)

    print(f"Rondas a completar: {targets or 'ninguna'}\n")
    payloads = {}
    biwenger = None
    for round_id in targets:
        path = args.dir / f"{round_id}.json"
        if args.apply:
            if not path.is_file():
                print(f"Falta {path}: repite el ensayo antes de --apply.")
                return 1
            payloads[round_id] = json.loads(path.read_text())
        else:
            if biwenger is None:
                biwenger = build_biwenger_session()
            payloads[round_id] = biwenger.get_round_league(round_id)
            path.write_text(json.dumps(payloads[round_id], indent=1))
            time.sleep(READ_DELAY)

    for round_id in targets:
        document = by_id[round_id]
        lineups = projection_ledger.extract_league_lineups(payloads[round_id])
        points = projection_ledger.extract_league_points(payloads[round_id])
        stored = document["actual"].get("league_points")
        print(f"{round_id} {document.get('round_name')}")
        for row in lineups:
            captain = "sin capitán" if row["captain_id"] is None else "capitán"
            print(
                f"   {row['name'][:28]:28s} {row['points']!s:>4} pts"
                f"  {len(row['player_ids']):2d} titulares  {captain}"
            )
        print(f"   league_points: {_points_diff(stored, points)}")
        if "league_lineups" in document:
            print("   league_lineups: ya guardadas, no se tocan")

    print("\nFinalizadas sin documento:")
    for round_id, holder in projection_ledger.rounds_without_a_document(
        documents, season_rounds, finished
    ):
        where = (
            f"su jornada la guarda {holder}" if holder else "nadie guarda su jornada"
        )
        print(f"   {round_id}: {where}")

    unstamped = [
        d["round_id"]
        for d in documents
        if d.get("schema_version") != projection_ledger.SCHEMA_VERSION
    ]
    print(f"\nschema_version {projection_ledger.SCHEMA_VERSION} en: {unstamped}")

    if not args.apply:
        print(f"\nEnsayo: no se ha escrito nada. Respuestas en {args.dir}.")
        print("Repite con --apply para escribirlas.")
        return 0

    before_dir = args.dir / "before"
    before_dir.mkdir(exist_ok=True)
    for document in documents:
        path = before_dir / f"{document['round_id']}.json"
        path.write_text(json.dumps(document, indent=1, default=str))
    print(f"Copia de cada documento en {before_dir}.")

    for round_id in targets:
        document = by_id[round_id]
        season = document.get("season") or config.CURRENT_SEASON
        if "league_lineups" not in document:
            projection_ledger_store.write_league_lineups(
                season,
                round_id,
                projection_ledger.extract_league_lineups(payloads[round_id]),
            )
        if "league_points" not in document["actual"]:
            projection_ledger_store.write_league_points(
                season,
                round_id,
                projection_ledger.extract_league_points(payloads[round_id]),
            )
        projection_ledger_store.write_schema_version(season, round_id)
        if not _verified(season, round_id, document):
            return 1
    for round_id in unstamped:
        if round_id in targets:
            continue
        season = by_id[round_id].get("season") or config.CURRENT_SEASON
        projection_ledger_store.write_schema_version(season, round_id)
        if not _verified(season, round_id, by_id[round_id]):
            return 1
    print("Escrito y comprobado.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
