"""Warn the owner when a round would start with the balance negative.

Biwenger scores no points and pays no prize to a manager whose balance is
negative at a round's first kick-off. Two days, one day and three hours before
it, the kick-off tick reads the cash and the waiting bids that close before
the kick-off; if those bids, all won, would leave the balance below zero, it
sends the balance and the offers already in the inbox, which are the quickest
repair. It only warns:
selling stays the owner's call. Spec:
`openspec/specs/biwenger_tools/league-cash/spec.md`.
"""

from datetime import datetime, timedelta
from html import escape

from core.sdk import firestore
from core.sdk.telegram import send_telegram_message_or_raise
from core.utils import format_euros, get_logger
from packages.biwenger_tools.api import config
from packages.biwenger_tools.api.logic import kickoff_lineup
from packages.biwenger_tools.api.logic.orchestration import (
    build_biwenger_session,
    require_telegram,
)
from packages.biwenger_tools.sdk.biwenger import BiwengerClient

logger = get_logger(__name__)

COLLECTION = "kickoff_cash"
LEADS = (timedelta(hours=48), timedelta(hours=24), timedelta(hours=3))
_MAX_OFFERS = 5


def due(round_data: dict, now: datetime) -> tuple[int, timedelta] | None:
    """`(round id, lead)` when this tick is one of `LEADS` before the target
    round's first kick-off, else `None`."""
    for lead in LEADS:
        round_id = kickoff_lineup.due(round_data, now, lead=lead)
        if round_id is not None:
            return round_id, lead
    return None


def _claim(key: str, now: float) -> bool:
    """Once per round and lead: a duplicate delivery of the tick stays quiet."""

    def txn(transaction):
        ref = firestore.get_client().collection(COLLECTION).document(key)
        if ref.get(transaction=transaction).exists:
            return False
        transaction.set(ref, {"claimed_at": now})
        return True

    return firestore.run_transaction(txn)


def _names() -> dict[int, str]:
    """Player names from the public catalogue; `{}` when it cannot be read."""
    try:
        players, _ = BiwengerClient.get_competition_maps(config.ALL_PLAYERS_DATA_URL)
    except Exception:
        return {}
    return {pid: p.get("name") or str(pid) for pid, p in players.items()}


def message(balance: int, lead: timedelta, offers: list[dict], names: dict) -> str:
    """The warning, in Spanish, HTML-escaped."""
    hours = int(lead.total_seconds() // 3600)
    lines = [
        f"🚨 <b>Saldo en negativo a {hours} h de la jornada</b>",
        f"Si ganas las pujas pendientes, empiezas con {format_euros(balance)}: "
        "en negativo no puntúas ni cobras la jornada.",
    ]
    if offers:
        lines.append("Ofertas que ya tienes (tú eliges cuál, si alguna):")
        for offer in offers[:_MAX_OFFERS]:
            who = ", ".join(
                escape(str(names.get(pid, pid)))
                for pid in offer.get("requestedPlayers") or []
            )
            lines.append(f"• {who}: {format_euros(int(offer.get('amount') or 0))}")
    else:
        lines.append("No tienes ofertas: pon alguien a la venta.")
    return "\n".join(lines)


def run(round_data: dict, now: datetime) -> dict:
    """Read the balance at each lead and warn when it would be negative at
    kick-off. Never acts on Biwenger."""
    hit = due(round_data, now)
    if hit is None:
        return {}
    round_id, lead = hit
    hours = int(lead.total_seconds() // 3600)
    key = f"{round_id}-{hours}h"
    if not _claim(key, now.timestamp()):
        return {"already": True}
    try:
        return _check(round_id, lead, now)
    except Exception:
        # A failed read or send must not spend the lead: the next tick retries.
        _release(key)
        raise


def _release(key: str) -> None:
    try:
        firestore.delete_document(COLLECTION, key)
    except Exception:
        logger.exception("Kick-off cash claim not released.", extra={"key": key})


def _check(round_id: int, lead: timedelta, now: datetime) -> dict:
    biwenger = build_biwenger_session()
    cash = int(biwenger.get_account_state()["cash"])
    kickoff = (now + lead).timestamp()
    pending = [
        b
        for b in biwenger.get_my_pending_bids(config.MARKET_URL)
        if (b.get("until") or 0) < kickoff
    ]
    balance = cash - sum(int(b.get("amount") or 0) for b in pending)
    if balance >= 0:
        return {"round": round_id, "balance": balance}
    offers = sorted(
        biwenger.get_received_offers(),
        key=lambda o: int(o.get("amount") or 0),
        reverse=True,
    )
    telegram = require_telegram()
    if telegram is not None:
        token, chat_id = telegram
        send_telegram_message_or_raise(
            bot_token=token,
            chat_id=chat_id,
            text=message(balance, lead, offers, _names()),
        )
    return {"round": round_id, "balance": balance, "warned": True}
