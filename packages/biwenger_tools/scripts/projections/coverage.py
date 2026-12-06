"""Print what each stored round of the ledger holds, part by part.

    PYTHONPATH=. <venv>/bin/python \\
        packages/biwenger_tools/scripts/projections/coverage.py

    ... --season 25-26          # another season; `all` for every one

Read-only: Firestore only (ADC), no Biwenger read. One row per round, one column
per part of `projection_ledger.LEDGER_PARTS`, from `projection_ledger.coverage`:
✓ captured, · not captured, … pending, ⇢ covered by a sibling round, ✗ refused.
"""

import argparse
import sys

from packages.biwenger_tools.api import config
from packages.biwenger_tools.api.logic import projection_ledger, projection_ledger_store

MARKS = {
    projection_ledger.CAPTURED: "✓",
    projection_ledger.NOT_CAPTURED: "·",
    projection_ledger.PENDING: "…",
    projection_ledger.COVERED: "⇢",
    projection_ledger.REFUSED: "✗",
}
# Short column heads, in `LEDGER_PARTS` order.
HEADS = (
    "proj",
    "lproj",
    "ljp",
    "outl",
    "scal",
    "lora",
    "fixt",
    "1st",
    "out",
    "pp",
    "lpts",
    "lxi",
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--season", default=config.CURRENT_SEASON)
    args = parser.parse_args()
    season = None if args.season == "all" else args.season
    documents = sorted(
        projection_ledger.of_season(projection_ledger_store.list_all(), season),
        key=lambda d: (d.get("season") or "", d.get("round_id") or 0),
    )
    print(f"Temporada: {args.season}")
    print(f"{'ronda':>6} {'nombre':22s} v  " + " ".join(f"{h:>5}" for h in HEADS))
    for document in documents:
        coverage = projection_ledger.coverage(document)
        marks = " ".join(
            f"{MARKS[coverage[p]]:>5}" for p in projection_ledger.LEDGER_PARTS
        )
        version = document.get("schema_version", "-")
        name = (document.get("round_name") or "")[:22]
        print(f"{document.get('round_id'):>6} {name:22s} {version}  {marks}")
    print(
        "\n"
        + "  ".join(f"{h}={p}" for h, p in zip(HEADS, projection_ledger.LEDGER_PARTS))
    )
    print(
        "✓ guardado  · no guardado  … pendiente  ⇢ cubierta por otra ronda  ✗ rechazada"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
