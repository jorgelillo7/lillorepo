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
from packages.biwenger_tools.sdk.biwenger import BiwengerClient

RETRY_EVERY = 20


def _say(text: str, apply: bool) -> None:
    print(text, flush=True)
    if apply and config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CHAT_ID:
        send_telegram_message(config.TELEGRAM_BOT_TOKEN, config.TELEGRAM_CHAT_ID, text)


def _name(player_id: int) -> str:
    """The player's name from the public catalogue, or his id."""
    try:
        players, _ = BiwengerClient.get_competition_maps(config.ALL_PLAYERS_DATA_URL)
        return (players.get(player_id) or {}).get("name") or str(player_id)
    except Exception:
        return str(player_id)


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
                sale, _ = manual_bid.market(biwenger, args.player)
                deadline = (sale or {}).get("until") or time.time()
            message = manual_bid.attempt(
                biwenger, args.player, name, args.amount, args.apply
            )
            if message:
                _say(message, args.apply)
                return 0 if message.startswith(("✅", "Ensayo")) else 1
            error = "la puja no aparece al releerla"
        except Exception as exc:  # retried until the close, then reported
            error = str(exc)
        stop = (deadline - manual_bid.STOP_BEFORE_CLOSE) if deadline else give_up
        if time.time() + RETRY_EVERY >= stop:
            _say(f"❌ Puja por {name} FALLIDA antes del cierre: {error}", args.apply)
            return 1
        print(f"Reintento en {RETRY_EVERY} s: {error}", flush=True)
        time.sleep(RETRY_EVERY)


if __name__ == "__main__":
    sys.exit(main())
