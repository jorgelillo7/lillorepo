"""The daily digest's trading step: store today's prices, plan, report.

Service layer for `trader.py`. Reuses the rows and rounds the digest already
built, so the step costs one Firestore write, one small Firestore query and
one `/account` read — no extra player or market reads.

`dry_run` plans and reports. `live` acts, in an order that keeps the money
honest: accept the planned sells' offers first, list the squad, then bid
with only the money actually received. Bids already waiting — auto-bid's of
the same morning, or a retried run's — are spent already and never repeated.
Every mutation is attempted once; a failure is reported and the run goes on.
"""

import time
from datetime import datetime, timedelta

from core.constants import MADRID_TZ
from core.sdk.telegram import send_rich_message, send_telegram_message
from core.utils import get_logger
from packages.biwenger_tools.api import config
from packages.biwenger_tools.api.logic import (
    auto_bid,
    lineup,
    price_history,
    price_history_store,
    trader,
)

logger = get_logger(__name__)

_HISTORY_DAYS = max(config.TRADER_BUY_AFTER_RISES, config.TRADER_SELL_AFTER_FALLS) + 1


def _rules(players: dict | None = None) -> trader.Rules:
    """The trader's rules; the star line from today's catalogue when it is
    read, else the configured fallback."""
    star = trader.star_price(
        price_history.prices_of(players or {}), config.TRADER_STAR_RANK
    )
    return trader.Rules(
        sell_after_falls=config.TRADER_SELL_AFTER_FALLS,
        buy_after_rises=config.TRADER_BUY_AFTER_RISES,
        buy_margin=config.TRADER_BUY_MARGIN,
        buy_min_sf=config.TRADER_BUY_MIN_SF,
        max_squad=lineup.MAX_SQUAD_SIZE,
        min_squad=config.TRADER_MIN_SQUAD,
        dead_sf=config.TRADER_DEAD_SF,
        hold_days=config.TRADER_HOLD_DAYS,
        clause_lock_days=config.CLAUSE_LOCK_DAYS,
        absence_rounds=config.TRADER_ABSENCE_ROUNDS,
        star_price=star or config.TRADER_STAR_PRICE,
        keep_line_reserves=True,
        max_per_club=config.MAX_PLAYERS_PER_CLUB,
        sell_spare_keeper=config.TRADER_KEEPER_SALE == "live",
        keep_ppg=config.TRADER_KEEP_PPG,
        keep_min_games=config.TRADER_KEEP_MIN_GAMES,
    )


def store_prices(ctx, squad_rows: list[dict], now: float | None = None) -> None:
    """Store today's catalogue prices, the squad's ids and its best eleven,
    and keep the history's retention current. Without the squad (`squad_rows`
    empty) a day already stored is left alone, so its squad is never wiped."""
    now = time.time() if now is None else now
    today = datetime.fromtimestamp(now, MADRID_TZ).date()
    if not squad_rows and price_history_store.prices_on(today) is not None:
        return
    price_history_store.write(
        today,
        price_history.prices_of(ctx.biwenger_players),
        {r["bw_id"] for r in squad_rows},
        trader.best_eleven_ids(squad_rows) if squad_rows else set(),
        blended=getattr(ctx, "oraculo_scale", None) is not None,
    )
    try:
        price_history_store.extend_expiry()
    except Exception:
        logger.exception("Price history expiry not extended.")


def run(
    ctx,
    squad_rows: list[dict],
    market_rows: list[dict],
    rounds: list[dict] | None,
    *,
    token: str,
    chat_id: str,
    now: float | None = None,
) -> dict:
    """Store today's prices; unless `TRADER_MODE` is `off`, plan the day's
    trades and send the plan to Telegram. Returns a summary for the logs."""
    now = time.time() if now is None else now
    store_prices(ctx, squad_rows, now)
    squad_ids = {r["bw_id"] for r in squad_rows}

    mode = config.TRADER_MODE
    if mode == "off":
        return {"mode": "off"}

    history = price_history_store.recent(_HISTORY_DAYS)
    owned_before = recently_owned(
        price_history_store.recent_squads(trader.REBUY_DAYS), squad_ids
    )
    cash = int(ctx.biwenger.get_account_state()["cash"])
    pending = ctx.biwenger.get_my_pending_bids(config.MARKET_URL)
    committed = sum(int(b.get("amount") or 0) for b in pending)
    already_bid = {p for b in pending for p in b.get("requestedPlayers") or []}
    eve = trader.round_eve(rounds, now)
    kickoffs = trader.round_starts(rounds, now)
    yesterday = datetime.fromtimestamp(now, MADRID_TZ).date() - timedelta(days=1)
    recent_eleven = trader.eleven_to_hold(
        price_history_store.recent_elevens(
            yesterday, config.TRADER_ELEVEN_LOOKBACK_DAYS
        ),
        yesterday,
    )
    live = mode == "live"
    if live:
        result = _act(
            ctx,
            squad_rows,
            market_rows,
            history,
            cash,
            committed,
            already_bid,
            eve,
            now,
            owned_before,
            kickoffs,
            recent_eleven,
        )
    else:
        result = trader.plan(
            squad_rows,
            market_rows,
            history,
            cash=cash,
            round_eve=eve,
            negative_limit=config.TRADER_NEGATIVE_LIMIT,
            rules=_rules(ctx.biwenger_players),
            committed=committed,
            already_bid=already_bid,
            now=now,
            recently_owned=owned_before,
            kickoffs=kickoffs,
            recent_eleven=recent_eleven,
        )
    keeper_dry_run = config.TRADER_KEEPER_SALE == "dry_run"
    text = trader.report(result, live=live, keeper_dry_run=keeper_dry_run)
    rich = trader.report_rich(result, live=live, keeper_dry_run=keeper_dry_run)
    note = ""
    if len(history) < _HISTORY_DAYS:
        # A short history is said even when nothing moves: it is not a quiet market.
        note = (
            f"ℹ️ Solo hay {len(history)} días de precios; hacen falta "
            f"{_HISTORY_DAYS} para ver una subida de "
            f"{config.TRADER_BUY_AFTER_RISES}."
        )
    if text and rich:
        send_rich_message(
            bot_token=token,
            chat_id=chat_id,
            rich_html=(f"<p>{note}</p>" if note else "") + rich,
            fallback_text=f"{note}\n\n{text}" if note else text,
        )
    elif note:
        send_telegram_message(bot_token=token, chat_id=chat_id, text=note)
    summary = {
        "mode": "live" if live else "dry_run",
        "history_days": len(history),
        "round_eve": result.round_eve,
        "sold" if live else "sells": [m.row["bw_id"] for m in result.sells],
        "bid" if live else "buys": [m.row["bw_id"] for m in result.buys],
        **({"bid_amounts": [m.amount for m in result.buys]} if live else {}),
        "selling": [m.row["bw_id"] for m in result.sells + result.waiting],
        "cash_after": result.cash_after,
    }
    logger.info("Trader planned.", extra=summary)
    return summary


def recently_owned(squads: list[set[int]], current: set[int]) -> set[int]:
    """Players in any of the past `squads` who are not in `current`: sold or
    claused within the window."""
    return set().union(*squads) - current if squads else set()


def _log_bid(now: float, move: trader.Move, offer) -> None:
    """Log a placed bid beside auto-bid's, so its outcome is settled the next
    morning. Never raises: the bid is placed whatever the log does."""
    try:
        auto_bid._log_bid(
            datetime.fromtimestamp(now, MADRID_TZ).date().isoformat(),
            {
                "player_id": move.row["bw_id"],
                "name": move.row.get("name"),
                "sf": lineup.projected_sf(move.row),
                "price": int(move.row.get("price") or 0),
            },
            move.amount,
            offer if isinstance(offer, dict) else {},
            source="trader",
        )
    except Exception:
        logger.exception("Trader bid not logged.", extra={"player": move.row["bw_id"]})


def _act(
    ctx,
    squad_rows,
    market_rows,
    history,
    cash,
    committed,
    already_bid,
    eve,
    now,
    owned_before=frozenset(),
    kickoffs=(),
    recent_eleven=frozenset(),
) -> trader.Plan:
    """Sell, list, then bid with what was received. Returns what happened."""
    rules = _rules(ctx.biwenger_players)
    biwenger = ctx.biwenger
    planned, held, _, advised = trader.plan_sells(
        squad_rows, history, rules, now, kickoffs, recent_eleven
    )

    sold: list[trader.Move] = []
    skipped: list[tuple[dict, str]] = []
    inbox = biwenger.get_received_offers()
    for move, offer in trader.sale_offers(planned, inbox, config.TRADER_MIN_SALE_SHARE):
        try:
            settled = biwenger.decide_offer(offer["id"], "accepted")
        except Exception:
            logger.exception("Accepting a sale failed.", extra={"offer": offer["id"]})
            skipped.append((move.row, "la venta no se pudo cerrar"))
            continue
        if (settled or {}).get("status") == "processed":
            sold.append(
                trader.Move(move.row, int(offer["amount"]), move.streak, move.reason)
            )
        else:
            skipped.append((move.row, "Biwenger no cerró la venta"))
    sold_ids = {m.row["bw_id"] for m in sold}
    failed_ids = {row["bw_id"] for row, _ in skipped}
    waiting = [m for m in planned if m.row["bw_id"] not in sold_ids | failed_ids]

    try:
        biwenger.list_squad_for_sale(config.TRADER_LIST_PERCENT)
    except Exception:
        logger.exception("Listing the squad for sale failed.")
        skipped.append(({"name": "La plantilla"}, "no se pudo poner a la venta"))

    floor = 0 if eve else -config.TRADER_NEGATIVE_LIMIT
    keep = [r for r in squad_rows if r["bw_id"] not in sold_ids]
    planned_buys, buy_skips, _ = trader.plan_buys(
        keep,
        market_rows,
        history,
        wallet=cash + sum(m.amount for m in sold) - committed,
        floor=floor,
        rules=rules,
        already_bid=already_bid,
        recently_owned=owned_before,
    )
    skipped += buy_skips
    placed: list[trader.Move] = []
    for move in planned_buys:
        try:
            offer = biwenger.place_market_bid(
                player_id=move.row["bw_id"], amount=move.amount
            )
        except Exception:
            logger.exception("A bid failed.", extra={"player": move.row["bw_id"]})
            skipped.append((move.row, "Biwenger rechazó la puja"))
            continue
        placed.append(move)
        _log_bid(now, move, offer)

    wallet = cash + sum(m.amount for m in sold) - committed
    wallet -= sum(m.amount for m in placed)
    return trader.Plan(
        sold, placed, cash, wallet, floor, eve, held, skipped, waiting, advised
    )
