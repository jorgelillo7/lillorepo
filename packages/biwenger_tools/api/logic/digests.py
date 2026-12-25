"""Daily digest — "my team + market + lineup + auto-bid + trades + offers" to Telegram.

Used by `POST /digests/daily`, which Cloud Scheduler hits once a day. The
chain (squad → market → lineup → bids → trading plan → offers) is fired in this
order so the user gets a coherent morning briefing in guaranteed sequence,
instead of multiple independent Scheduler jobs racing.

Every step is wrapped in a swallow-on-failure helper so one failing step
doesn't lose the rest of the digest.

The lineup step exists so a player who arrives overnight is fielded without
anyone opening the app. It is a floor: Biwenger freezes the whole eleven at the
round's first kick-off, and `/lineups/kickoff` sets it again half an hour
before that.

The auto-bid step honours `config.AUTO_BID_PAUSED_UNTIL`: while today
(Madrid) is before that date the digest skips it and posts a short pause
note instead. The manual `POST /market/auto-bid` endpoint is not affected.
"""

import time
from dataclasses import replace
from datetime import date, datetime
from html import escape
from typing import cast

from core.constants import MADRID_TZ
from core.sdk.telegram import send_telegram_message
from core.utils import get_logger
from packages.biwenger_tools.api import config
from packages.biwenger_tools.api.logic import (
    actions,
    auto_bid,
    daily_record,
    digest_runs,
    offers,
    output_check,
    provider_watch,
    trader_run,
)
from packages.biwenger_tools.api.logic.image_formatter import build_table_image
from packages.biwenger_tools.api.logic.orchestration import (
    build_context,
    require_telegram,
    send_image_or_text_fallback,
)
from packages.biwenger_tools.api.logic.read_once import ReadOnce
from packages.biwenger_tools.api.logic.rows import build_market_rows, build_squad_rows
from packages.biwenger_tools.sdk.biwenger import BiwengerClient

logger = get_logger(__name__)


def _auto_bid_pause_active() -> bool:
    """True while today (Madrid) is before `config.AUTO_BID_PAUSED_UNTIL`.

    An empty or malformed value means "not paused" — a config typo must
    never silently disable bidding forever.
    """
    raw = (config.AUTO_BID_PAUSED_UNTIL or "").strip()
    if not raw:
        return False
    try:
        resume = date.fromisoformat(raw)
    except (TypeError, ValueError):
        logger.warning("Invalid AUTO_BID_PAUSED_UNTIL %r — ignoring pause.", raw)
        return False
    return datetime.now(MADRID_TZ).date() < resume


def _notify_auto_bid_paused(token: str, chat_id: str) -> None:
    """One-liner so the pause is visible in the chat and not read as a failure."""
    resume = date.fromisoformat(config.AUTO_BID_PAUSED_UNTIL.strip())
    send_telegram_message(
        bot_token=token,
        chat_id=chat_id,
        text=(
            f"⏸️ Pujas automáticas pausadas hasta el {resume.strftime('%d/%m/%Y')}. "
            "Puedes lanzarlas a mano con /pujar."
        ),
    )


def _observed_market_rows(
    biwenger,
    market_players,
    biwenger_players,
    jp_index,
    oraculo_index=None,
    oraculo_scale=None,
):
    """Market rows, watched on the way past.

    `provider_watch.observe` used to see only the squad — about twenty players
    — while the disagreement rate it cites was measured across the whole league
    payload. That is roughly one sighting per two dozen lineups, which is why
    two backlog items had twelve months of silence to read.

    These rows are built every morning either way, so watching them costs no
    extra Biwenger call. The observer decides nothing; a failure here must not
    cost the digest its market section, which is the section most likely to be
    empty already.
    """
    rows = build_market_rows(
        market_players,
        biwenger_players,
        jp_index,
        oraculo_index,
        oraculo_scale=oraculo_scale,
    )
    try:
        provider_watch.observe(rows)
    except Exception:  # pragma: no cover - an observer must never break a send
        logger.warning("Market observation failed; digest unaffected.", exc_info=True)
    return rows


def _safe_send_section(
    token: str,
    chat_id: str,
    build_rows,
    title: str,
    show_total_value: bool = False,
    extra_cols: list[str] | None = None,
):
    """Build and send one digest table; never raises.

    Returns `(image_sent, row_count)`. On any failure (Biwenger fetch,
    row building, rendering) it logs, posts a short text note so the
    chat shows the section died, and lets the digest continue — the
    remaining sections must still arrive.
    """
    try:
        rows = build_rows()
        sent = send_image_or_text_fallback(
            token,
            chat_id,
            build_table_image(
                rows, title, show_total_value=show_total_value, extra_cols=extra_cols
            ),
            title,
        )
        return sent, len(rows)
    except Exception:
        logger.exception("Digest section failed.", extra={"section": title})
        send_telegram_message(
            bot_token=token,
            chat_id=chat_id,
            text=(
                f"⚠️ <b>{title}</b> no pudo generarse hoy. "
                "Continúo con el resto del digest."
            ),
        )
        return False, 0


def _safe_run_auto_bid(
    ctx, token: str, chat_id: str, quiet_if_idle: bool = False
) -> dict:
    """Run auto-bid on the digest's session but never raise — the digest
    above already shipped; a failure is told in the chat. The first pass holds
    a summary that leaves someone out for want of cash, for `_safe_send_held`."""
    try:
        if quiet_if_idle:
            return auto_bid.run_auto_bid(ctx, quiet_if_idle=True)
        return auto_bid.run_auto_bid(ctx, brief=True, hold_no_cash=True)
    except Exception as exc:
        logger.exception("Auto-bid step failed inside daily digest.")
        # The run may have died after placing some of the bids.
        send_telegram_message(
            bot_token=token,
            chat_id=chat_id,
            text=(
                "⚠️ <b>Las pujas automáticas han fallado.</b> Puede que alguna "
                "haya entrado: míralo en Biwenger. /pujar las repite sin "
                "duplicar las ya puestas."
            ),
        )
        return {"error": str(exc)}


def _safe_send_held(auto_bid_result: dict, trader_result: dict) -> dict:
    """Send the summary auto-bid held, now that the trader has bid, and return
    the result without it. Never raises: the bids are placed either way."""
    held = auto_bid_result.get("held")
    if not held:
        return auto_bid_result
    result = {k: v for k, v in auto_bid_result.items() if k != "held"}
    bids = trader_result.get("bid") or []
    amounts = trader_result.get("bid_amounts") or []
    try:
        result["sent"] = auto_bid.send_held(
            held, dict(zip(bids, amounts, strict=False))
        )
    except Exception as exc:
        logger.exception("Auto-bid summary not sent inside daily digest.")
        result["error"] = str(exc)
    return result


def _safe_run_auto_pick(ctx) -> dict:
    """Set the lineup but never raise. Reuses the digest's ctx so the step
    costs no second JP + Biwenger round-trip."""
    if not config.DAILY_LINEUP_ENABLED:
        return {"skipped": "disabled"}
    try:
        # The "Cláusulas" message says when clauses freeze.
        return actions.run_auto_pick_lineup(ctx=ctx, clause_line=False)
    except Exception as exc:
        logger.exception("Lineup step failed inside daily digest.")
        return {"error": str(exc)}


def _notify_step_failed(token: str, chat_id: str, title: str) -> None:
    """Tell the chat a step died, best effort.

    Swallows its own failure: if Telegram is what broke, there is nothing
    left to say it with, and the digest must still finish.
    """
    try:
        send_telegram_message(
            bot_token=token,
            chat_id=chat_id,
            text=(
                f"⚠️ <b>{title}</b> no pudo generarse hoy. "
                "Continúo con el resto del digest."
            ),
        )
    except Exception:  # pragma: no cover - nothing left to report with
        logger.exception("Could not notify a failed digest step.")


def _safe_run_clause_summary(ctx) -> dict:
    """The "Cláusulas" summary for my starters. Never raises: a board or squad
    read failing must not cost the offers step after it."""
    try:
        return actions.run_clause_summary(ctx)
    except Exception as exc:
        logger.exception("Clause summary failed inside daily digest.")
        return {"error": str(exc)}


def _safe_run_offers_inbox(ctx, trader_sells: set) -> dict:
    """Run the offers inbox step but never raise. Reuses the digest's ctx
    so we don't pay a second JP+Biwenger round-trip. Accept-only: the morning
    interrupts for an offer worth taking; `/ofertas` shows every one. The
    trader's sells count as gone, so the two never sell the squad below its
    minimum between them."""
    try:
        return offers.run_offers_inbox(
            ctx, only_accept=True, trader_sells=trader_sells, auto_accept=True
        )
    except Exception as exc:
        logger.exception("Offers inbox step failed inside daily digest.")
        return {"error": str(exc)}


def _safe_run_trader(ctx, rows: dict, rounds, token: str, chat_id: str) -> dict:
    """Plan the day's trades on the rows the digest already built. Never
    raises; without the squad's rows there is no eleven to protect, so the
    step stands down rather than plan blind — but still stores the day's
    prices, which come from the catalogue."""
    if rows.get("squad") is None:
        try:
            trader_run.store_prices(ctx, [])
        except Exception:
            logger.exception("Price snapshot not stored.")
        return {"skipped": "squad rows unavailable"}
    try:
        return trader_run.run(
            ctx,
            rows["squad"],
            rows.get("market") or [],
            rounds,
            token=token,
            chat_id=chat_id,
        )
    except Exception as exc:
        logger.exception("Trader step failed inside daily digest.")
        return {"error": str(exc)}


def _safe_record(ctx) -> dict:
    """Keep the morning's reads (board archive, bid outcomes, league cash).
    Never raises: it runs after every step that moves money."""
    try:
        return daily_record.run(ctx)
    except Exception as exc:
        logger.exception("Daily record step failed inside daily digest.")
        return {"error": str(exc)}


def _safe_output_check(token: str, chat_id: str, built: dict) -> dict:
    """Flag the squad's projections far from their real output, ranked across
    the squad and the market already built. Never raises; a check only."""
    try:
        squad = built.get("squad") or []
        found = output_check.flags(
            squad + (built.get("market") or []), {r["bw_id"] for r in squad}
        )
        text = output_check.message(found)
        if text:
            send_telegram_message(bot_token=token, chat_id=chat_id, text=text)
        return {"flagged": [f["bw_id"] for f in found]}
    except Exception as exc:
        logger.exception("Output check failed inside daily digest.")
        return {"error": str(exc)}


def _notify_digest_failure(exc: Exception) -> None:
    """Best-effort error notification when `run_daily` blows up.

    Run after the digest's own try/except so the user gets at least a
    "today's batch failed because X" message instead of silence. The send
    itself swallows exceptions — if Telegram is the source of the failure
    there is nothing more we can do.
    """
    telegram = require_telegram()
    if telegram is None:
        return
    token, chat_id = telegram
    try:
        send_telegram_message(
            bot_token=token,
            chat_id=chat_id,
            text=(
                "🚨 <b>Digest diario falló</b>\n"
                f"<code>{escape(f'{type(exc).__name__}: {exc}')}</code>\n"
                "Las pujas automáticas pueden no haberse ejecutado."
            ),
        )
    except Exception:
        logger.exception("Failed to notify Telegram of digest failure.")


def run_daily() -> dict:
    """Send my squad + market images, then chain the auto-bid summary.

    Side effects: hits JP, hits Biwenger, places bids, sells, sets the lineup,
    sends 2 PNGs + the steps' text messages to Telegram. Top-level errors are surfaced
    to Telegram before propagating so the user never gets silent
    failures like the 22/06–23/06 incidents. Runs once per Madrid day: a
    duplicate delivery returns `already_ran` without touching anything.
    """
    day = datetime.now(MADRID_TZ).date().isoformat()
    if not digest_runs.claim(day, time.time()):
        logger.warning("Daily digest already ran today — duplicate delivery ignored.")
        return {"sent": 0, "reason": "already_ran"}
    try:
        result = _run_daily_inner()
    except Exception as exc:
        digest_runs.finish(day, ok=False, now=time.time())
        _notify_digest_failure(exc)
        raise
    digest_runs.finish(day, ok=True, now=time.time(), summary=result)
    return result


def _run_daily_inner() -> dict:
    ctx = build_context()
    # Every step below reads through one session that answers repeats.
    ctx = replace(ctx, biwenger=cast(BiwengerClient, ReadOnce(ctx.biwenger)))
    telegram = require_telegram()
    if telegram is None:
        return {"sent": 0, "reason": "telegram_credentials_missing"}
    token, chat_id = telegram

    rounds = actions.read_open_rounds(ctx.biwenger)
    # What each section built, so the trader plans on the same rows.
    built: dict = {}

    def _team_rows():
        my_squad = ctx.biwenger.get_manager_squad(
            config.USER_SQUAD_URL, ctx.biwenger.user_id
        )
        rows = build_squad_rows(
            my_squad,
            ctx.biwenger_players,
            ctx.jp_index,
            ctx.oraculo_index,
            oraculo_scale=ctx.oraculo_scale,
        )
        built["squad"] = rows
        return rows

    def _market_rows():
        market_players = ctx.biwenger.get_market_players(config.MARKET_URL)
        rows = _observed_market_rows(
            ctx.biwenger,
            market_players,
            ctx.biwenger_players,
            ctx.jp_index,
            ctx.oraculo_index,
            oraculo_scale=ctx.oraculo_scale,
        )
        built["market"] = rows
        return rows

    team_sent, team_count = _safe_send_section(
        token,
        chat_id,
        _team_rows,
        "Mi equipo",
        show_total_value=True,
    )
    market_sent, market_count = _safe_send_section(
        token, chat_id, _market_rows, "Mercado"
    )

    check_result = _safe_output_check(token, chat_id, built)

    if _auto_bid_pause_active():
        _notify_auto_bid_paused(token, chat_id)
        auto_bid_result = {"paused_until": config.AUTO_BID_PAUSED_UNTIL}
    else:
        auto_bid_result = _safe_run_auto_bid(ctx, token, chat_id)
    clauses_result = _safe_run_clause_summary(ctx)
    trader_result = _safe_run_trader(ctx, built, rounds, token, chat_id)
    auto_bid_result = _safe_send_held(auto_bid_result, trader_result)
    # A sale raises cash after auto-bid has spent the morning's; a second pass
    # bids with it. The first pass's bids are in its log and are not repeated.
    second_bid = None
    if trader_result.get("sold") and not _auto_bid_pause_active():
        second_bid = _safe_run_auto_bid(ctx, token, chat_id, quiet_if_idle=True)
    # After the trader's sales, so no sold player keeps a place in the lineup;
    # before the offers, which read the saved eleven.
    lineup_result = _safe_run_auto_pick(ctx)
    offers_result = _safe_run_offers_inbox(ctx, set(trader_result.get("selling") or []))
    if offers_result.get("auto_accepted"):
        lineup_result = _safe_run_auto_pick(ctx)
    record_result = _safe_record(ctx)

    sent_count = int(team_sent) + int(market_sent)
    logger.info(
        "Daily analysis sent.",
        extra={
            "my_team": team_count,
            "market": market_count,
            "images_sent": sent_count,
            "lineup_applied": lineup_result.get("applied"),
            "auto_bid_placed": auto_bid_result.get("bid_count"),
            "auto_bid_skipped": auto_bid_result.get("skipped_count"),
            "offers_inbox": offers_result.get("offers"),
            "offers_sent": offers_result.get("sent"),
            "trader": trader_result,
        },
    )
    return {
        "sent": sent_count,
        "my_team": team_count,
        "market": market_count,
        "lineup": lineup_result,
        "auto_bid": auto_bid_result,
        "clauses": clauses_result,
        "offers": offers_result,
        "trader": trader_result,
        "record": record_result,
        "output_check": check_result,
        **({"auto_bid_after_sales": second_bid} if second_bid is not None else {}),
    }
