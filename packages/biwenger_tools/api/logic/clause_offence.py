"""One clause proposal before each clause freeze, for the owner to tap.

Biwenger freezes clauses 24 h before a round's first kick-off. Ninety minutes
before that, the kick-off tick asks this module for the best rival clause the
cash can pay that passes `clause_rails` and the non-aggression pact, and sends
it with the emergency flow's confirm button; when none passes it says nothing.
Nothing is ever paid without the
tap. One proposal per round: a Firestore lock keeps a duplicate tick quiet.
Spec: `openspec/specs/biwenger_tools/clausulazo-recommendations/spec.md`.
"""

import time
from datetime import datetime, timedelta
from html import escape

from core.sdk import firestore
from core.sdk.telegram import send_telegram_message_or_raise
from core.utils import format_euros, get_logger
from packages.biwenger_tools.api import config
from packages.biwenger_tools.api.logic import (
    clause_rails,
    emergency,
    kickoff_lineup,
    pact_store,
    round_context,
)
from packages.biwenger_tools.api.logic.clausulazo_candidates import (
    filter_affordable,
    gather_rivals,
    sf_of,
    without_pacted,
)
from packages.biwenger_tools.api.logic.orchestration import (
    build_context,
    require_telegram,
)
from packages.biwenger_tools.api.logic.rows import build_squad_rows

logger = get_logger(__name__)

COLLECTION = "clause_proposals"
# How long before the freeze the proposal goes out: time to think and tap,
# late enough that the rival cannot answer before the freeze.
LEAD_BEFORE_FREEZE = timedelta(minutes=90)
# Seconds the rails may spend solving elevens.
_RAILS_BUDGET_S = 20.0


def due(round_data: dict, now: datetime) -> int | None:
    """The round whose clause freeze is `LEAD_BEFORE_FREEZE` away at this tick
    or was at the one before."""
    return kickoff_lineup.due(
        round_data,
        now,
        lead=round_context.CLAUSE_FREEZE_BEFORE + LEAD_BEFORE_FREEZE,
        window=kickoff_lineup.RETRY_WINDOW,
    )


def claim(key: str, now: float) -> bool:
    """Atomically take the round's proposal. False when a tick already has."""

    def txn(transaction):
        ref = firestore.get_client().collection(COLLECTION).document(key)
        if ref.get(transaction=transaction).exists:
            return False
        transaction.set(ref, {"claimed_at": now})
        return True

    return firestore.run_transaction(txn)


def _release(key: str) -> None:
    try:
        firestore.delete_document(COLLECTION, key)
    except Exception:
        logger.exception("Clause proposal claim not released.", extra={"key": key})


def format_proposal(target: dict, cash: int) -> str:
    """The proposal card, in Spanish, HTML-escaped."""
    return (
        "🎯 <b>Cláusula antes del cierre</b>\n"
        "\n"
        f"<b>{escape(str(target['name']))}</b> de "
        f"<b>{escape(str(target.get('owner', '?')))}</b>\n"
        f"Cláusula: <b>{format_euros(int(target['clause_value']))}</b> · "
        f"{target['clause_ratio']:.2f}× su valor · SF {sf_of(target)}\n"
        f"Tu once gana {target['clause_gain']} SF "
        f"({target['clause_gain_per_m']:.0f} por millón)\n"
        f"Tu cash: <b>{format_euros(cash)}</b>\n"
        "\n"
        "<i>Las cláusulas se congelan en menos de hora y media. Es irreversible: "
        "solo se paga si pulsas.</i>"
    )


def run(round_data: dict, now: datetime) -> dict:
    """Send the round's proposal if this tick is the one before the freeze.
    Every other tick returns `{}` without a login."""
    if config.CLAUSE_PROPOSALS == "off":
        return {}
    round_id = due(round_data, now)
    if round_id is None:
        return {}
    key = f"{config.CURRENT_SEASON}-{round_id}"
    if not claim(key, time.time()):
        return {"round_id": round_id, "already": True}
    try:
        return _propose(round_id, key)
    except Exception:
        # A failed read or send must not spend the round: the next tick retries.
        _release(key)
        raise


def _propose(round_id: int, key: str) -> dict:
    ctx = build_context()
    biwenger = ctx.biwenger
    my_squad = biwenger.get_manager_squad(config.USER_SQUAD_URL, biwenger.user_id)
    my_ids = {p.get("id") for p in my_squad if p.get("id") is not None}
    cash = int(biwenger.get_account_state(my_squad, ctx.biwenger_players)["cash"])
    mine = build_squad_rows(
        my_squad,
        ctx.biwenger_players,
        ctx.jp_index,
        ctx.oraculo_index,
        oraculo_scale=ctx.oraculo_scale,
    )
    rivals = gather_rivals(
        biwenger,
        ctx.biwenger_players,
        ctx.jp_index,
        ctx.oraculo_index,
        oraculo_scale=ctx.oraculo_scale,
    )
    attackable = without_pacted(
        filter_affordable(rivals, my_ids, target=cash), pact_store.load()
    )
    ranked = clause_rails.passing(
        mine,
        attackable,
        clause_rails.leader_id(emergency._standings(biwenger)),
        deadline=time.monotonic() + _RAILS_BUDGET_S,
    )
    best = ranked[0] if ranked else None
    proposal = (
        None
        if best is None
        else {
            "player_id": best["bw_id"],
            "owner_user_id": best["owner_user_id"],
            "amount": int(best["clause_value"]),
            "ratio": best["clause_ratio"],
            "gain": best["clause_gain"],
        }
    )
    firestore.set_document(
        COLLECTION,
        key,
        {"proposal": proposal, "candidates": len(attackable)},
        merge=True,
    )

    telegram = require_telegram()
    # A freeze with nothing worth proposing says nothing: silence means none passed.
    if telegram is not None and best is not None:
        token, chat_id = telegram
        send_telegram_message_or_raise(
            bot_token=token,
            chat_id=chat_id,
            text=format_proposal(best, cash),
            reply_markup=emergency._confirmation_keyboard(
                player_id=int(best["bw_id"]),
                owner_id=int(best["owner_user_id"]),
                amount=int(best["clause_value"]),
            ),
        )
    logger.info(
        "Clause proposal sent.", extra={"round_id": round_id, "proposal": proposal}
    )
    return {"round_id": round_id, "proposal": proposal}
