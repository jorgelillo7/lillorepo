"""Which board entries belong in `board_archive/{season}/entries`, and how.

Pure. Shared by the weekly scraper, which archives the whole season's board,
and the api's morning digest, which archives the page it reads every day.
Spec: `openspec/specs/biwenger_tools/league-scraper/spec.md`.
"""

import json
from datetime import datetime

from core.constants import MADRID_TZ
from packages.biwenger_tools.sdk.biwenger import (
    BOARD_FOLD_WINDOW_SECONDS,
    MONEY_ENTRY_TYPES,
    board_entry_key,
)


def season_floor(season: str) -> datetime:
    """1 July of the season's first year, Madrid: nothing older belongs to it.

    The code rolls over to the new season in May, weeks before Biwenger opens
    it in July, while the feeds still return last season's movements.
    """
    return datetime(2000 + int(season[:2]), 7, 1, tzinfo=MADRID_TZ)


def moves_money(entry: dict) -> bool:
    """A money type, or any other type whose content carries an `amount`."""
    return entry.get("type") in MONEY_ENTRY_TYPES or '"amount"' in json.dumps(
        entry.get("content")
    )


def settled(entry: dict, now: float) -> bool:
    """Older than Biwenger's fold window: no later move can be folded into it,
    so its key is final. A younger one would be archived again under a new key
    once Biwenger folds the next move into it."""
    return entry.get("date", 0) <= now - BOARD_FOLD_WINDOW_SECONDS


def new_entries(
    entries: list[dict], archived: set[str], since: float, now: float
) -> dict[str, dict]:
    """`{key: entry}` for the money entries dated at or after `since`, settled
    by `now`, and not archived yet."""
    return {
        key: entry
        for entry in entries
        if moves_money(entry)
        and entry.get("date", 0) >= since
        and settled(entry, now)
        and (key := board_entry_key(entry)) not in archived
    }


def document(entry: dict) -> dict:
    """The archived form: the raw entry as JSON, so any derivation can be re-run."""
    return {
        "type": entry.get("type"),
        "date": entry.get("date"),
        "entry": json.dumps(entry, sort_keys=True, ensure_ascii=False),
    }
