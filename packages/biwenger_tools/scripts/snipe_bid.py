"""Place one market bid on a free agent minutes before its auction closes.

    PYTHONPATH=. <venv>/bin/python packages/biwenger_tools/scripts/snipe_bid.py \\
        --player 30477 --amount 30300000            # dry run: checks, bids nothing
    ... --apply                                     # bids, retries, reports

Bids are secret, but the app shows how many each player has; a bid placed in the
last minutes keeps that count from moving rivals to bid again. Before bidding it
checks the player is still a free agent whose auction has not closed and the
amount reaches his price without passing the puja máxima; a waiting bid of
ours on him is raised rather than doubled. It retries a failed request every
20 s until 30 s before the close, reads the bid back, logs it to
`auto_bid_log` as `source="manual"` (so the digest settles it and auto-bid
leaves the player alone), warns when winning would leave the cash negative,
and sends the outcome to the owner's own Telegram chat (`TELEGRAM_CHAT_ID`,
never the league group). `--date YYYY-MM-DD` makes it do
nothing on any other day, for a scheduler that could fire again. Biwenger
credentials from `.env`.
"""

import argparse
import sys
import time
from datetime import datetime

from core.constants import MADRID_TZ
from core.sdk.telegram import send_telegram_message
from packages.biwenger_tools.api import config
from packages.biwenger_tools.api.logic import manual_bid
from packages.biwenger_tools.api.logic.orchestration import build_biwenger_session
from packages.biwenger_tools.sdk.biwenger import MARKET_URL, BiwengerClient

RETRY_EVERY = 20
STOP_BEFORE_CLOSE = 30


def _say(text: str, apply: bool) -> None:
    print(text, flush=True)
    if apply and config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CHAT_ID:
        send_telegram_message(config.TELEGRAM_BOT_TOKEN, config.TELEGRAM_CHAT_ID, text)


def _market(biwenger, player_id: int) -> tuple[dict | None, dict]:
    """The player's free-agent sale, or `None`, and the market's `status`
    (`balance`, `maximumBid`)."""
    data = biwenger.session.get(MARKET_URL, timeout=30).json().get("data") or {}
    status = data.get("status") or {}
    for sale in data.get("sales") or []:
        if (sale.get("player") or {}).get("id") == player_id and sale.get(
            "user"
        ) is None:
            return sale, status
    return None, status


def _name(player_id: int) -> str:
    """The player's name from the public catalogue, or his id."""
    try:
        players, _ = BiwengerClient.get_competition_maps(config.ALL_PLAYERS_DATA_URL)
        return (players.get(player_id) or {}).get("name") or str(player_id)
    except Exception:
        return str(player_id)


def _our_bid(biwenger, player_id: int) -> dict | None:
    for offer in biwenger.get_my_pending_bids():
        if player_id in (offer.get("requestedPlayers") or []):
            return offer
    return None


def _attempt(
    biwenger, player_id: int, name: str, amount: int, apply: bool
) -> str | None:
    """One try. Returns the final message, or `None` to retry."""
    sale, status = _market(biwenger, player_id)
    now = time.time()
    if sale is None:
        return f"❌ Puja por {name}: ya no está libre en el mercado. No se ha pujado."
    if now >= (sale.get("until") or 0) - STOP_BEFORE_CLOSE:
        return f"❌ Puja por {name}: la subasta ya cierra. No se ha pujado."
    existing = _our_bid(biwenger, player_id)
    held = int((existing or {}).get("amount") or 0)
    refusal = manual_bid.refusal(amount, sale, status, held)
    if refusal:
        return f"❌ Puja por {name}: {refusal} No se ha pujado."
    warning = manual_bid.balance_warning(amount, status)
    if not apply:
        verb = "subir la puja existente" if existing else "pujar"
        closes = datetime.fromtimestamp(sale["until"], MADRID_TZ).strftime(
            "%d/%m %H:%M"
        )
        text = f"Ensayo: se iba a {verb} {amount:,} € por {name} (cierra {closes})."
        return f"{text}\n{warning}" if warning else text
    if existing:
        biwenger.raise_market_bid(offer_id=existing["id"], amount=amount)
    else:
        biwenger.place_market_bid(player_id=player_id, amount=amount)
    placed = _our_bid(biwenger, player_id)
    if placed and int(placed.get("amount") or 0) == amount:
        closes = datetime.fromtimestamp(sale["until"], MADRID_TZ).strftime("%H:%M")
        lines = [
            f"✅ Puja hecha: {amount:,} € por {name}. La subasta cierra a las {closes}."
        ]
        if warning:
            lines.append(warning)
        day = datetime.now(MADRID_TZ).date().isoformat()
        try:
            manual_bid.record(
                day, player_id, name, int(sale.get("price") or 0), amount, placed
            )
        except Exception as exc:
            lines.append(f"⚠️ La puja no se ha podido anotar en auto_bid_log: {exc}")
        return "\n".join(lines)
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--player", type=int, required=True)
    parser.add_argument("--amount", type=int, required=True)
    parser.add_argument("--date", help="only on this Madrid date, YYYY-MM-DD")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    today = datetime.now(MADRID_TZ).date().isoformat()
    if args.date and today != args.date:
        print(f"Hoy es {today}, no {args.date}: no se hace nada.")
        return 0

    name = _name(args.player)
    deadline = None
    give_up = time.time() + 600  # until the close is known
    while True:
        try:
            biwenger = build_biwenger_session()
            if deadline is None:
                sale, _ = _market(biwenger, args.player)
                deadline = (sale or {}).get("until") or time.time()
            message = _attempt(biwenger, args.player, name, args.amount, args.apply)
            if message:
                _say(message, args.apply)
                return 0 if message.startswith(("✅", "Ensayo")) else 1
            error = "la puja no aparece al releerla"
        except Exception as exc:  # retried until the close, then reported
            error = str(exc)
        stop = (deadline - STOP_BEFORE_CLOSE) if deadline else give_up
        if time.time() + RETRY_EVERY >= stop:
            _say(f"❌ Puja por {name} FALLIDA antes del cierre: {error}", args.apply)
            return 1
        print(f"Reintento en {RETRY_EVERY} s: {error}", flush=True)
        time.sleep(RETRY_EVERY)


if __name__ == "__main__":
    sys.exit(main())
