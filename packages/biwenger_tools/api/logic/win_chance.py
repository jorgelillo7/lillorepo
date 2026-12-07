"""The chance a sealed market bid wins, from what each rival has bid before.

Every settled market auction is on the board with the winner's bid and up to
three losing bids, each with its bidder. From those this module learns, per
rival, how often he bids and by how much over the price, and combines them:

    P(win with share s) = Π over rivals (1 − pᵢ + pᵢ · Fᵢ(s))

`pᵢ` is the share of settled auctions rival i bid in, and `Fᵢ(s)` the share of
his past overbids below `s`, shrunk toward the league's with `SHRINK_K`
auctions: with few bids of his own the league's habit decides. A rival who
cannot pay the bid (`caps`) never beats it.

Pure: the board entries and prices come in, numbers go out. The validation is
`scripts/auto_bid/win_chance_backtest.py`; the measurement it answers is in
`docs/technical/backend/measurements.md`.
"""

from bisect import bisect_left
from dataclasses import dataclass

from packages.biwenger_tools.api.logic.league_cash import season_entries

# Auctions of his own a rival needs before his habit outweighs the league's.
SHRINK_K = 5
# The finest step a searched share moves by.
_STEP = 0.005
_MAX_SHARE = 1.0
# Shares are compared at this many decimals, so an exact +15 % bid on any price
# ties a +15 % share instead of falling just under it in float maths.
_DECIMALS = 6


@dataclass(frozen=True)
class Sale:
    """One settled market auction: every bid on the board, by bidder id."""

    player_id: int
    closed: int
    bids: dict[int, int]


@dataclass(frozen=True)
class Rival:
    rate: float
    overbids: tuple[float, ...]


@dataclass(frozen=True)
class Model:
    league: tuple[float, ...]
    rivals: dict[int, Rival]


def sales(entries: list[dict]) -> list[Sale]:
    """This season's settled market auctions, oldest first, with every bid the
    board shows (the winner's included)."""
    out = []
    for entry in season_entries(entries):
        if entry.get("type") != "market":
            continue
        for move in entry.get("content") or []:
            winner = move.get("to") or {}
            if not isinstance(winner, dict) or winner.get("id") is None:
                continue
            bids = {int(winner["id"]): int(move.get("amount") or 0)}
            for bid in move.get("bids") or []:
                user = (bid.get("user") or {}).get("id")
                if user is not None:
                    bids.setdefault(int(user), int(bid.get("amount") or 0))
            out.append(Sale(int(move["player"]), int(entry["date"]), bids))
    return sorted(out, key=lambda s: s.closed)


def fit(priced: list[tuple[Sale, int]], managers: set[int]) -> Model:
    """The bidding habits in `priced` (each sale with the player's price the
    day it was listed), for every id in `managers`."""
    league: list[float] = []
    per: dict[int, list[float]] = {m: [] for m in managers}
    for sale, price in priced:
        if price <= 0:
            continue
        for user, amount in sale.bids.items():
            share = round(amount / price - 1, _DECIMALS)
            league.append(share)
            per.setdefault(user, []).append(share)
    total = max(len(priced), 1)
    return Model(
        league=tuple(sorted(league)),
        rivals={
            user: Rival(rate=len(shares) / total, overbids=tuple(sorted(shares)))
            for user, shares in per.items()
        },
    )


def _below(samples: tuple[float, ...], share: float) -> float:
    """Share of `samples` strictly under `share`: a tie is not a win."""
    if not samples:
        return 0.0
    return bisect_left(samples, round(share, _DECIMALS)) / len(samples)


def _beats_him_not(model: Model, rival: Rival, share: float) -> float:
    """Chance a bid at `share` is above what this rival bids, when he bids."""
    n = len(rival.overbids)
    weight = n / (n + SHRINK_K)
    return weight * _below(rival.overbids, share) + (1 - weight) * _below(
        model.league, share
    )


def p_win(
    model: Model,
    share: float,
    rivals: list[int],
    price: int = 0,
    caps: dict[int, int] | None = None,
) -> float:
    """Chance a bid of price × (1 + `share`) beats every one of `rivals`.
    A rival whose cap (`caps`, in euros) is under the bid cannot top it;
    caps need the `price` to turn the share into euros."""
    if caps and price <= 0:
        raise ValueError("caps need the listing's price")
    chance = 1.0
    for user in rivals:
        rival = model.rivals.get(user) or Rival(0.0, ())
        cap = (caps or {}).get(user)
        if cap is not None and cap < price * (1 + share):
            continue
        chance *= 1 - rival.rate + rival.rate * _beats_him_not(model, rival, share)
    return chance


def share_for(
    model: Model,
    target: float,
    rivals: list[int],
    price: int = 0,
    caps: dict[int, int] | None = None,
) -> float | None:
    """The smallest share over the price whose chance reaches `target`, or
    `None` when even +100 % does not."""
    steps = round(_MAX_SHARE / _STEP)
    for i in range(steps + 1):
        share = i * _STEP
        if p_win(model, share, rivals, price, caps) >= target:
            return round(share, 4)
    return None
