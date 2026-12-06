"""The checks and the record behind a one-off bid placed by hand
(`scripts/snipe_bid.py`), so a manual bid is held to the same limits as
auto-bid's and lands in the same log."""

from packages.biwenger_tools.api.logic import auto_bid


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
