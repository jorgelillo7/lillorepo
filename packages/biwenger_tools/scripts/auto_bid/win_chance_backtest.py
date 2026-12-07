"""Would a bid sized on the chance to win have won as often as it said?

    PYTHONPATH=. python3 packages/biwenger_tools/scripts/auto_bid/win_chance_backtest.py

Read-only: the league board (one paged read), Firestore's daily prices,
nothing written. Walks the season's settled market auctions in order. For each
one, it fits `win_chance` on the auctions closed before it, and asks which
share over the price would have won with 25 %, 50 % and 75 % chance against
the six rivals. Then it checks that share against the best rival bid the
board shows. A sound model wins about as often as it said. As a baseline,
it also gives the flat share that won the same fraction of the earlier
auctions, which is what the tier shares are.

Only auctions with a stored price count: `price_snapshots` starts on 26/10.
The rivals' cash is not rebuilt here, so no cap applies; the rates are
measured on auctions that sold, so they run high for a listing nobody wanted.
"""

import sys
from datetime import datetime, timedelta
from pathlib import Path
from statistics import mean

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from core.constants import MADRID_TZ  # noqa: E402
from core.sdk import firestore as fs  # noqa: E402
from packages.biwenger_tools.api import config  # noqa: E402
from packages.biwenger_tools.api.logic import win_chance as wc  # noqa: E402
from packages.biwenger_tools.api.logic.league_cash import (  # noqa: E402
    SEASON_START_TYPE,
)
from packages.biwenger_tools.api.logic.orchestration import (  # noqa: E402
    build_biwenger_session,
)

TARGETS = (0.25, 0.5, 0.75)
WARM_UP = 30


def _price_day_before(prices: dict[str, dict], sale: wc.Sale) -> int | None:
    day = datetime.fromtimestamp(sale.closed, MADRID_TZ) - timedelta(days=1)
    snap = prices.get(day.strftime("%Y-%m-%d")) or {}
    value = snap.get(str(sale.player_id))
    return int(value) if value else None


def _flat_share(history: list[tuple[wc.Sale, int, int]], target: float) -> float:
    """The smallest share that topped the best rival bid in `target` of the
    earlier auctions."""
    needed = sorted(best / price - 1 for _, price, best in history)
    index = min(len(needed) - 1, max(0, round(target * len(needed)) - 1))
    return needed[index] + 0.0001


def main() -> None:
    biwenger = build_biwenger_session()
    me = biwenger.user_id
    entries = biwenger.get_all_board_messages(
        config.LEAGUE_BOARD_ALL_URL, until_type=SEASON_START_TYPE
    )
    prices = {
        doc_id: data.get("prices") or {}
        for doc_id, data in fs.list_documents("price_snapshots")
    }
    all_sales = wc.sales(entries)
    managers = {u for s in all_sales for u in s.bids}
    rivals = sorted(managers - {me})

    priced = []
    for sale in all_sales:
        price = _price_day_before(prices, sale)
        others = [a for u, a in sale.bids.items() if u != me]
        if price and others:
            priced.append((sale, price, max(others)))
    print(f"Auctions with a price and a rival bid: {len(priced)}")

    hits = {t: [] for t in TARGETS}
    flat_hits = {t: [] for t in TARGETS}
    shares = {t: [] for t in TARGETS}
    flat_shares = {t: [] for t in TARGETS}
    for i in range(WARM_UP, len(priced)):
        sale, price, best = priced[i]
        earlier = priced[:i]
        model = wc.fit([(s, p) for s, p, _ in earlier], managers)
        for target in TARGETS:
            share = wc.share_for(model, target, rivals)
            if share is not None:
                hits[target].append(price * (1 + share) > best)
                shares[target].append(share)
            flat = _flat_share(earlier, target)
            flat_hits[target].append(price * (1 + flat) > best)
            flat_shares[target].append(flat)

    judged = len(priced) - WARM_UP
    print(f"Judged (after {WARM_UP} to learn from): {judged}\n")
    print("target | model: won, mean share | flat share: won, mean share")
    for target in TARGETS:
        h, fh = hits[target], flat_hits[target]
        print(
            f"  {target:.0%}  | {mean(h):.0%} of {len(h)}, +{mean(shares[target]):.1%}"
            f" | {mean(fh):.0%}, +{mean(flat_shares[target]):.1%}"
        )


if __name__ == "__main__":
    main()
