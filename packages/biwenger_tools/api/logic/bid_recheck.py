"""The last evening tick looks at today's waiting bids again.

Bids are sealed until the 07:00 close, so the only thing that changes after the
morning is news: a bid on a player who is ruled out, or out of the predicted
eleven, at the evening's read is better withdrawn. Biwenger's withdraw call is
not captured in the SDK yet, so this only reports (`BID_RECHECK`: `off` or
`dry_run`); the owner acts in the app.
Spec: `openspec/specs/biwenger_tools/auto-bid/spec.md`.
"""

from datetime import datetime
from datetime import time as dt_time
from html import escape

from core.sdk import firestore
from core.sdk.telegram import send_telegram_message_or_raise
from core.utils import format_euros, get_logger
from packages.biwenger_tools.api import config
from packages.biwenger_tools.api.logic import lineup
from packages.biwenger_tools.api.logic.orchestration import (
    build_context,
    require_telegram,
)
from packages.biwenger_tools.api.logic.rows import build_row
from packages.biwenger_tools.api.player_formatting import availability

logger = get_logger(__name__)

# The evening's last two ticks (23:30 and 23:45): the claim makes it once, and
# a 23:30 that failed is tried again at 23:45.
WINDOW = (dt_time(23, 30), dt_time.max)


def due(now: datetime) -> bool:
    """Whether this tick is the evening's last."""
    start, end = WINDOW
    return start <= now.timetz().replace(tzinfo=None) <= end


def hit_by_news(row: dict) -> str | None:
    """Why a waiting bid should go, or `None`: he cannot play, or Jornada
    Perfecta no longer has him in its eleven."""
    jp = row.get("jp_player")
    if availability(jp) == "out":
        return "no puede jugar"
    if ((jp or {}).get("nextMatch") or {}).get("playerInLineup") is False:
        return "JP no lo pone de titular"
    return None


def review(pending: list[dict], players: dict, jp_index: dict) -> list[dict]:
    """`[{player_id, name, amount, why}]` for the waiting bids hit by news."""
    out = []
    for bid in pending:
        for pid in bid.get("requestedPlayers") or []:
            player = players.get(pid)
            if not player:
                continue
            row = build_row(player, jp_index)
            why = hit_by_news(row)
            if why:
                out.append(
                    {
                        "player_id": pid,
                        "name": row.get("name"),
                        "amount": int(bid.get("amount") or 0),
                        "why": why,
                        "sf": lineup.projected_sf(row),
                    }
                )
    return out


def message(hits: list[dict]) -> str | None:
    """The evening note, or `None` when no waiting bid is hit by news."""
    if not hits:
        return None
    lines = ["🌙 <b>Revisión de pujas</b> <i>(solo aviso: actúa tú en la app)</i>"]
    for h in hits:
        lines.append(
            f"• Retiraría {escape(str(h['name']))} "
            f"({format_euros(h['amount'])}): {h['why']}"
        )
    return "\n".join(lines)


def _claim(day: str) -> bool:
    """Once an evening: a duplicate delivery of the tick stays quiet."""

    def txn(transaction):
        ref = firestore.get_client().collection("digest_runs").document(day)
        snap = ref.get(transaction=transaction)
        if snap.exists and (snap.to_dict() or {}).get("bid_recheck"):
            return False
        transaction.set(ref, {"bid_recheck": True}, merge=True)
        return True

    return firestore.run_transaction(txn)


def run(round_data: dict, now: datetime) -> dict:
    """Report the waiting bids worth withdrawing, once, at the evening's last
    tick; the free cash is only logged in the result. Never acts on Biwenger."""
    if config.BID_RECHECK == "off" or not due(now):
        return {}
    day = now.date().isoformat()
    if not _claim(day):
        return {"already": True}
    try:
        return _review(now)
    except Exception:
        # A failed read or send must not spend the evening: the next tick retries.
        _release(day)
        raise


def _release(day: str) -> None:
    try:
        firestore.set_document("digest_runs", day, {"bid_recheck": False}, merge=True)
    except Exception:
        logger.exception("Bid recheck claim not released.", extra={"day": day})


def _review(now: datetime) -> dict:
    ctx = build_context()
    pending = ctx.biwenger.get_my_pending_bids(config.MARKET_URL)
    committed = sum(int(b.get("amount") or 0) for b in pending)
    cash = int(ctx.biwenger.get_account_state()["cash"])
    hits = review(pending, ctx.biwenger_players, ctx.jp_index)
    text = message(hits)
    telegram = require_telegram()
    if text and telegram is not None:
        token, chat_id = telegram
        send_telegram_message_or_raise(bot_token=token, chat_id=chat_id, text=text)
    return {"hits": [h["player_id"] for h in hits], "free_cash": cash - committed}
