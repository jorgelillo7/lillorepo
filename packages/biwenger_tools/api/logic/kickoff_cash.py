"""Warn the owner when a round would start with the balance negative.

Biwenger scores no points and pays no prize to a manager whose balance is
negative at a round's first kick-off. Two days, one day and three hours before
it, the kick-off tick reads the cash and the waiting bids that close before
the kick-off; if those bids, all won, would leave the balance below zero, it
sends the balance and a plan to cover it from the offers already in the inbox,
which are the quickest repair: the fewest sales of players outside the saved
lineup, never a keeper, never below the minimum squad, each as a card with the
offer's own buttons. It only proposes: selling stays the owner's tap. Spec:
`openspec/specs/biwenger_tools/league-cash/spec.md`.
"""

from datetime import datetime, timedelta
from html import escape

from core.sdk import firestore
from core.sdk.telegram import send_telegram_message_or_raise
from core.utils import format_euros, get_logger
from packages.biwenger_tools.api import config
from packages.biwenger_tools.api.logic import kickoff_lineup, lineup, trader
from packages.biwenger_tools.api.logic.offers import decision_keyboard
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
    round's first kick-off, or the one after it, else `None`."""
    for lead in LEADS:
        round_id = kickoff_lineup.due(
            round_data, now, lead=lead, window=kickoff_lineup.RETRY_WINDOW
        )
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


def _catalogue() -> dict[int, dict]:
    """The public catalogue by player id; `{}` when it cannot be read."""
    try:
        players, _ = BiwengerClient.get_competition_maps(config.ALL_PLAYERS_DATA_URL)
    except Exception:
        return {}
    return players


def cover_plan(
    offers: list[dict],
    gap: int,
    *,
    lineup_ids: set,
    keeper_ids: set,
    squad_size: int,
    min_squad: int,
) -> tuple[list[dict], bool]:
    """The fewest offers whose sum covers `gap`, highest first: one player
    each, never one in the saved lineup or a keeper, one offer per player (his
    best), and never below `min_squad`. Returns the picks and whether they
    cover the gap."""
    best: dict = {}
    for offer in offers:
        players = offer.get("requestedPlayers") or []
        if not trader.one_player_sale(offer):
            continue
        if offer.get("id") is None or (_amount(offer) or 0) <= 0:
            continue
        pid = players[0]
        if pid in lineup_ids or pid in keeper_ids:
            continue
        if pid not in best or (_amount(offer) or 0) > (_amount(best[pid]) or 0):
            best[pid] = offer
    picks: list[dict] = []
    raised = 0
    for offer in sorted(best.values(), key=lambda o: -(_amount(o) or 0)):
        if raised >= gap or squad_size - len(picks) <= min_squad:
            break
        picks.append(offer)
        raised += _amount(offer) or 0
    return picks, raised >= gap


def _amount(offer: dict) -> int | None:
    """The offer's amount in euros, or `None` when it is not a number."""
    try:
        return int(offer.get("amount"))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def _who(offer: dict, catalogue: dict) -> str:
    return ", ".join(
        escape(str((catalogue.get(pid) or {}).get("name") or pid))
        for pid in offer.get("requestedPlayers") or []
    )


def message(
    balance: int,
    lead: timedelta,
    offers: list[dict],
    catalogue: dict,
    plan: list[dict] | None = None,
    covered: bool = False,
) -> str:
    """The warning, in Spanish, HTML-escaped: the plan first, then the other
    offers."""
    plan = plan or []
    hours = int(lead.total_seconds() // 3600)
    lines = [
        f"🚨 <b>Saldo en negativo a {hours} h de la jornada</b>",
        f"Si ganas las pujas pendientes, empiezas con {format_euros(balance)}: "
        "en negativo no puntúas ni cobras la jornada.",
    ]
    if plan:
        lines.append(
            "Para cubrirlo, sin tocar tu alineación (una tarjeta por venta):"
            if covered
            else "Lo que puedes vender sin tocar tu alineación no llega a cubrirlo:"
        )
        for offer in plan:
            amount = format_euros(int(offer.get("amount") or 0))
            lines.append(f"• {_who(offer, catalogue)}: {amount}")
    planned = {id(o) for o in plan}
    rest = [o for o in offers if id(o) not in planned]
    if rest:
        lines.append("Otras ofertas que tienes:" if plan else "Ofertas que ya tienes:")
        for offer in rest[:_MAX_OFFERS]:
            amount = format_euros(int(offer.get("amount") or 0))
            lines.append(f"• {_who(offer, catalogue)}: {amount}")
    if not offers:
        lines.append("No tienes ofertas: pon alguien a la venta.")
    return "\n".join(lines)


def card(offer: dict, catalogue: dict) -> str:
    """One proposed sale, answered with the offer's own buttons."""
    amount = format_euros(int(offer.get("amount") or 0))
    return f"💸 <b>Venta para cubrir el saldo</b>\n{_who(offer, catalogue)}: {amount}"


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
    catalogue = _catalogue()
    plan, covered = _plan(biwenger, offers, -balance, catalogue)
    telegram = require_telegram()
    if telegram is not None:
        token, chat_id = telegram
        send_telegram_message_or_raise(
            bot_token=token,
            chat_id=chat_id,
            text=message(balance, lead, offers, catalogue, plan, covered),
        )
        for offer in plan:
            # The warning is out: a lost card must not send it again.
            try:
                send_telegram_message_or_raise(
                    bot_token=token,
                    chat_id=chat_id,
                    text=card(offer, catalogue),
                    reply_markup=decision_keyboard(int(offer["id"])),
                )
            except Exception:
                logger.exception(
                    "Kick-off cash card not sent.", extra={"offer_id": offer.get("id")}
                )
    return {
        "round": round_id,
        "balance": balance,
        "warned": True,
        "plan": [o["id"] for o in plan],
        "covered": covered,
    }


def _plan(biwenger, offers: list, gap: int, catalogue: dict) -> tuple[list, bool]:
    """`cover_plan` on the live squad and saved lineup. Without either read,
    with no saved lineup, or without the catalogue (which names the keepers)
    there is no plan: the warning still goes, with the offers listed."""
    if not catalogue:
        logger.warning("Kick-off cash plan skipped: catalogue unread.")
        return [], False
    try:
        squad = biwenger.get_manager_squad(config.USER_SQUAD_URL, biwenger.user_id)
        lineup_ids = biwenger.get_current_lineup_player_ids()
    except Exception:
        logger.exception("Kick-off cash plan skipped: squad or lineup unread.")
        return [], False
    if not lineup_ids:
        logger.warning("Kick-off cash plan skipped: no saved lineup.")
        return [], False
    keepers = {
        pid for pid, player in catalogue.items() if player.get("position") == lineup.GK
    }
    return cover_plan(
        offers,
        gap,
        lineup_ids=set(lineup_ids),
        keeper_ids=keepers,
        squad_size=len(squad),
        min_squad=config.TRADER_MIN_SQUAD,
    )
