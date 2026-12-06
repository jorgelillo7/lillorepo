"""The checks and the record behind a one-off bid placed by hand
(`scripts/snipe_bid.py`), so a manual bid is held to the same limits as
auto-bid's and lands in the same log."""

import time
from datetime import datetime

from core.constants import MADRID_TZ
from packages.biwenger_tools.api.logic import auto_bid
from packages.biwenger_tools.sdk.biwenger import MARKET_URL

STOP_BEFORE_CLOSE = 30


def _eur(amount: int) -> str:
    return f"{amount:,} €".replace(",", ".")


def refusal(amount: int, sale: dict, status: dict, held: int = 0) -> str | None:
    """Why `amount` cannot be bid on `sale` (the market's free-agent entry)
    given the market's `status` (`balance`, `maximumBid`), in Spanish, or
    `None` when it can. `held` is our own waiting bid on the same player:
    Biwenger takes it off `maximumBid`, and raising it frees it again. A
    missing `maximumBid` refuses: Biwenger would."""
    price = int(sale.get("price") or 0)
    if amount < price:
        return f"{_eur(amount)} no llega al precio, {_eur(price)}."
    limit = status.get("maximumBid")
    if limit is None:
        return "no se ha podido leer la puja máxima."
    limit = int(limit) + held
    if amount > limit:
        return f"{_eur(amount)} supera tu puja máxima, {_eur(limit)}."
    return None


def balance_warning(amount: int, status: dict) -> str | None:
    """The line that says a won bid leaves the cash negative, or `None`.
    `balance` is the cash itself: waiting bids are not taken from it.
    Biwenger takes the amount from the balance when the auction closes; a
    negative balance at kick-off scores the round at zero."""
    balance = status.get("balance")
    if balance is None:
        return None
    left = int(balance) - amount
    if left >= 0:
        return None
    return (
        f"⚠️ Si la ganas te quedas en {_eur(left)}: vende antes de la "
        "próxima jornada o puntúas cero."
    )


def record(
    day: str, player_id: int, name: str, price: int, amount: int, offer: dict
) -> None:
    """Log the bid to `auto_bid_log/{day}/bids` with `source="manual"`, so
    the digest settles its outcome and auto-bid does not bid on the player
    again that day."""
    auto_bid._log_bid(
        day,
        {"player_id": player_id, "name": name, "sf": None, "price": price},
        amount,
        offer,
        source="manual",
    )


def market(biwenger, player_id: int) -> tuple[dict | None, dict]:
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


def our_bid(biwenger, player_id: int) -> dict | None:
    for offer in biwenger.get_my_pending_bids():
        if player_id in (offer.get("requestedPlayers") or []):
            return offer
    return None


def attempt(
    biwenger, player_id: int, name: str, amount: int, apply: bool
) -> str | None:
    """One try at bidding `amount` on `player_id`, in Spanish. Returns the
    final message, or `None` when the bid was sent but does not read back, so
    the caller tries again: the next try finds our bid and raises it rather
    than placing a second. Without `apply` it bids and writes nothing."""
    sale, status = market(biwenger, player_id)
    now = time.time()
    if sale is None:
        return f"❌ Puja por {name}: ya no está libre en el mercado. No se ha pujado."
    if now >= (sale.get("until") or 0) - STOP_BEFORE_CLOSE:
        return f"❌ Puja por {name}: la subasta ya cierra. No se ha pujado."
    existing = our_bid(biwenger, player_id)
    held = int((existing or {}).get("amount") or 0)
    why = refusal(amount, sale, status, held)
    if why:
        return f"❌ Puja por {name}: {why} No se ha pujado."
    warning = balance_warning(amount, status)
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
    placed = our_bid(biwenger, player_id)
    if placed and int(placed.get("amount") or 0) == amount:
        closes = datetime.fromtimestamp(sale["until"], MADRID_TZ).strftime("%H:%M")
        lines = [
            f"✅ Puja hecha: {amount:,} € por {name}. La subasta cierra a las {closes}."
        ]
        if warning:
            lines.append(warning)
        day = datetime.now(MADRID_TZ).date().isoformat()
        try:
            record(day, player_id, name, int(sale.get("price") or 0), amount, placed)
        except Exception as exc:
            lines.append(f"⚠️ La puja no se ha podido anotar en auto_bid_log: {exc}")
        return "\n".join(lines)
    return None
