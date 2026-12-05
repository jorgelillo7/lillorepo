"""What the morning digest keeps from what it reads: the board's newest page
into the archive, the outcome of the last days' bids, every manager's cash, and
the digest's own decisions.

The board page is one extra read a morning (the URL `auto_bid._pending_prize`
also reads, not shared: `ReadOnce` keeps no board pages); the cash and the
bid outcomes come from it and the archive, with no other Biwenger call. Each
step is guarded: a failure here never reaches the steps that move money, which
have already run.
"""

import time
from datetime import date, datetime, timedelta, timezone
from typing import Any

from core.constants import MADRID_TZ
from core.sdk import firestore
from core.utils import get_logger
from packages.biwenger_tools import board_archive
from packages.biwenger_tools.api import config
from packages.biwenger_tools.api.logic import (
    auction_calibration,
    board_archive_store,
    digest_runs,
    draft,
    league_cash,
)
from packages.biwenger_tools.sdk.biwenger import board_entry_key

logger = get_logger(__name__)

BOARD_PAGE = 50
# Pages read back towards the last archived entry. Two weekly scraper runs
# apart, a busy week fits in four.
MAX_PAGES = 5
SNAPSHOTS = "league_snapshots"
SNAPSHOT_TTL_DAYS = 400
# Bids from this many days back are settled, so a missed morning catches up.
SETTLE_DAYS = 3


def recent_board(biwenger, archived: set[str]) -> list[dict]:
    """The board's newest entries, paging back until a page reaches an
    archived entry, runs short, or `MAX_PAGES` is read."""
    entries: list[dict] = []
    for page in range(MAX_PAGES):
        url = f"{config.LEAGUE_BOARD_ALL_URL}&limit={BOARD_PAGE}" + (
            f"&offset={page * BOARD_PAGE}" if page else ""
        )
        batch = biwenger.get_board_messages(url).get("data") or []
        entries.extend(batch)
        if len(batch) < BOARD_PAGE or any(
            board_entry_key(e) in archived for e in batch
        ):
            break
    return entries


def archive_board(
    biwenger, season: str, now: float, *, store=board_archive_store, fs=firestore
) -> tuple[int, list[dict]]:
    """Append the page's settled money entries not archived yet. Returns how
    many were added and the season's entries (archive plus page) for the
    steps that read them."""
    archived = store.load(season)
    keys = {board_entry_key(e) for e in archived}
    page = recent_board(biwenger, keys)
    new = board_archive.new_entries(
        page, keys, since=board_archive.season_floor(season).timestamp(), now=now
    )
    if new:
        fs.batch_write(
            f"board_archive/{season}/entries",
            [(key, board_archive.document(e)) for key, e in new.items()],
        )
    entries, _ = league_cash.with_archive(page, archived)
    return len(new), entries


def settle_bids(entries: list[dict], my_id: int, today: date, *, fs=firestore) -> int:
    """Write each unsettled bid of the last `SETTLE_DAYS` its outcome
    (`won`, `winning_bid`, `winner`, `runner_up`), merged so the log's own
    fields — `expires_at` among them — stay. Returns how many were settled."""
    auctions = auction_calibration.auctions(entries, my_id)
    settled = 0
    for back in range(1, SETTLE_DAYS + 1):
        path = f"auto_bid_log/{(today - timedelta(days=back)).isoformat()}/bids"
        for doc_id, bid in fs.list_documents(path):
            if "won" in bid:
                continue
            outcome = auction_calibration.bid_outcome(bid, auctions)
            if outcome is None:
                continue
            fs.set_document(path, doc_id, outcome, merge=True)
            settled += 1
    return settled


def snapshot_cash(entries: list[dict], today: date, *, fs=firestore) -> dict:
    """`league_snapshots/{day}`: every manager's cash rebuilt from the board,
    kept `SNAPSHOT_TTL_DAYS`. Only its own fields are written: the squads the
    projection capture stored that morning (`write_squads`) stay."""
    book = league_cash.rebuild(entries, draft.DEFAULT_BUDGET)
    doc = {
        "date": today.isoformat(),
        "cash": {str(uid): cash for uid, cash in book.cash.items()},
        "unknown_types": sorted(book.unknown_types),
        "expires_at": datetime(today.year, today.month, today.day, tzinfo=timezone.utc)
        + timedelta(days=SNAPSHOT_TTL_DAYS),
    }
    fs.set_document(SNAPSHOTS, today.isoformat(), doc, merge=list(doc))
    return doc


def write_squads(today: date, squads: dict, *, fs=firestore) -> None:
    """Every manager's squad with clauses into `league_snapshots/{day}`, beside
    the cash and without touching it."""
    fs.set_document(SNAPSHOTS, today.isoformat(), {"squads": squads}, merge=["squads"])


def write_jp_status(
    biwenger_players: dict, jp_index: dict, today: date, *, fs=firestore
) -> int:
    """Jornada Perfecta's word on every player it knows, into
    `league_snapshots/{day}.jp` keyed by Biwenger id: `status`, `return` (its
    estimated return) and `in_lineup` (in its projected eleven). JP overwrites
    these daily, so without this no rule built on them can be checked. Returns
    how many were kept."""
    by_id = jp_index.get("by_id") or {}
    jp = {}
    for bw_id in biwenger_players:
        player = by_id.get(bw_id)
        if player is None:
            continue
        jp[str(bw_id)] = {
            "status": player.get("status"),
            "return": player.get("estimatedReturn"),
            "in_lineup": (player.get("nextMatch") or {}).get("playerInLineup"),
        }
    fs.set_document(SNAPSHOTS, today.isoformat(), {"jp": jp}, merge=["jp"])
    return len(jp)


def storable(value: Any) -> Any:
    """`value` as Firestore stores it (see `digest_runs`)."""
    return digest_runs._storable(value)


def run(ctx, now: float | None = None) -> dict:
    """Keep JP's status, archive, settle and snapshot, each guarded. Returns
    what each did."""
    now = time.time() if now is None else now
    today = datetime.fromtimestamp(now, MADRID_TZ).date()
    result: dict = {}
    try:
        kept = write_jp_status(ctx.biwenger_players or {}, ctx.jp_index or {}, today)
        result["jp"] = {"players": kept}
    except Exception as exc:
        logger.exception("JP status snapshot failed.")
        result["jp"] = {"error": str(exc)}
    entries: list[dict] | None = None
    try:
        added, entries = archive_board(ctx.biwenger, config.CURRENT_SEASON, now)
        result["archive"] = {"added": added}
    except Exception as exc:
        logger.exception("Board archive step failed.")
        result["archive"] = {"error": str(exc)}
    if entries is None:
        return result
    try:
        result["settle"] = {
            "settled": settle_bids(entries, int(ctx.biwenger.user_id), today)
        }
    except Exception as exc:
        logger.exception("Bid settlement failed.")
        result["settle"] = {"error": str(exc)}
    try:
        snapshot_cash(entries, today)
        result["cash"] = {"stored": True}
    except Exception as exc:
        logger.exception("League cash snapshot failed.")
        result["cash"] = {"error": str(exc)}
    return result
