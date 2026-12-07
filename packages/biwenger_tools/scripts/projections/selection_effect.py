"""Does auto-bid buy projection error (the optimizer's curse)?

    PYTHONPATH=. python3 packages/biwenger_tools/scripts/projections/selection_effect.py

Read-only: `auto_bid_log` and the projection ledger (`proyecciones`). For
every graded round, it compares each squad player's projection, in points,
with the points he scored, in the games he played. It splits the players
auto-bid placed a bid on from the rest of the squad, and gives the league's
graded players as a second baseline. If the players it bid on score below
their projection by more than the rest, the projection is the bid's
blind spot.

Every bid counts, won or not. Players sold after a flop leave the ledger.
The projection is the one taken at kick-off, not on the day of the bid. The
reading is in `docs/technical/backend/measurements.md`.
"""

import sys
from pathlib import Path
from statistics import mean

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from core.sdk import firestore as fs  # noqa: E402

SEASON_PREFIX = "26-27"
SF_PER_POINT = 100


def _points(value) -> float | None:
    return value.get("points") if isinstance(value, dict) else value


def main() -> None:
    bid_on = {
        str(bid.to_dict().get("player_id"))
        for bid in fs.get_client().collection_group("bids").stream()
        if bid.reference.parent.parent
        and bid.reference.parent.parent.parent.id == "auto_bid_log"
    }
    groups: dict[str, list[tuple[float, float]]] = {
        "bid on": [],
        "rest": [],
        "league": [],
    }
    for doc_id, ledger in fs.list_documents("proyecciones"):
        if not doc_id.startswith(SEASON_PREFIX):
            continue
        actual = ledger.get("actual") or {}
        scored = actual.get("player_points") or {}
        minutes = actual.get("player_minutes") or {}

        def played(pid: str) -> bool:
            return not minutes or bool(minutes.get(pid))

        for p in ledger.get("players") or []:
            pid = str(p.get("bw_id"))
            real = _points(scored.get(pid))
            projected = p.get("custom_prediction") or p.get("jp_sf")
            if real is None or projected is None or not played(pid):
                continue
            group = "bid on" if pid in bid_on else "rest"
            groups[group].append((projected / SF_PER_POINT, real))
        for pid, row in (ledger.get("league_jp") or {}).items():
            sf = row.get("sf") if isinstance(row, dict) else row
            real = _points(scored.get(pid))
            if sf is None or real is None or not played(pid):
                continue
            groups["league"].append((sf / SF_PER_POINT, real))
    for name, rows in groups.items():
        if rows:
            print(
                f"{name:7} n={len(rows):4}  projected {mean(p for p, _ in rows):.2f}"
                f"  scored {mean(r for _, r in rows):.2f}"
                f"  scored − projected {mean(r - p for p, r in rows):+.2f}"
            )


if __name__ == "__main__":
    main()
