"""Which rivals could want a player on today's market, recorded beside the bid.

A rival is a contender for a listing when the morning's balance covers the
asking price and his squad is short in the player's line. Nothing reads this
to bid yet: it is stored with the day's market (`market_snapshots`) so the
monthly review can check whether auctions are won by contenders before any
rule sizes a bid on it (`docs/technical/backend/measurements.md`).
"""

from datetime import date, timedelta

from core.sdk import firestore
from core.utils import get_logger
from packages.biwenger_tools.api.logic import daily_record

logger = get_logger(__name__)

# A line is short below these counts: an eleven's usual shape plus nothing
# spare (1-4-4-2), by Biwenger position id.
LINE_NEED = {1: 1, 2: 4, 3: 4, 4: 2}


def contenders(
    candidates: list[dict],
    squads: dict,
    cash: dict,
    positions: dict,
    my_id: int,
) -> dict[int, list[int]]:
    """`{player id: [rival ids]}` for each candidate: rivals whose `cash`
        covers his price and whose squad (`squads`: `{manager id: [{bw_id}]}`)
        holds fewer than `LINE_NEED` players of his position (`positions`:
        `{bw_id: position id}`). Rivals without a known balance, or keyed by
    anything but an id, are left out."""
    counts: dict[int, dict[int, int]] = {}
    for manager, rows in squads.items():
        if not str(manager).isdigit():
            continue
        line: dict[int, int] = {}
        for row in rows or []:
            pos = positions.get(row.get("bw_id"))
            if pos is not None:
                line[pos] = line.get(pos, 0) + 1
        counts[int(manager)] = line
    found: dict[int, list[int]] = {}
    for candidate in candidates:
        pos = candidate.get("position_id")
        price = int(candidate.get("price") or 0)
        found[candidate["player_id"]] = sorted(
            manager
            for manager, line in counts.items()
            if manager != my_id
            and str(manager) in cash
            and int(cash[str(manager)]) >= price
            and pos in LINE_NEED
            and line.get(pos, 0) < LINE_NEED[pos]
        )
    return found


def latest(today: date, *, fs=firestore) -> tuple[dict, dict]:
    """`(squads, cash)` from the newest `league_snapshots` that has each,
    today or the day before: the morning's capture and cash are both written
    after the bids, so the first pass reads yesterday's. `({}, {})` when
    neither is there."""
    squads: dict = {}
    cash: dict = {}
    for day in (today, today - timedelta(days=1)):
        doc = fs.get_document(daily_record.SNAPSHOTS, day.isoformat()) or {}
        squads = squads or doc.get("squads") or {}
        cash = cash or doc.get("cash") or {}
    return squads, cash
