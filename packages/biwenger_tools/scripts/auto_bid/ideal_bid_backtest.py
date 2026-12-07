"""Would Analítica Fantasy's "puja ideal" rule have won, and resold at a profit?

    PYTHONPATH=. python3 packages/biwenger_tools/scripts/auto_bid/ideal_bid_backtest.py

Read-only: the league board (one paged read), Firestore's daily prices, and
Biwenger's public round data for each team's kick-offs. Nothing is written,
and Analítica is not read: its rule is rebuilt from Biwenger's own prices.

The rule, read off its page (`docs/external/analitica-fantasy-api.yaml`):
for a player whose price rose the day before, the ideal bid is the price plus
half the markets left before his next match times that rise, and the maximum
about 0.885 times all of them; for a falling or flat player both are the
price. For every settled auction it checks whether each bid would have topped
the best rival bid, and, for those it would have won, the price 7 days after
the auction against the bid. Flat shares and the real winners are the
baseline. The reading is in `docs/technical/backend/measurements.md`.
"""

import sys
from datetime import datetime, timedelta
from pathlib import Path
from statistics import mean, median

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
from packages.biwenger_tools.sdk.biwenger import (  # noqa: E402
    BiwengerClient,
    fetch_round,
)

MAX_DAMPING = 0.885
HOLD_DAYS = 7


def _day(ts: float, shift: int = 0) -> str:
    moment = datetime.fromtimestamp(ts, MADRID_TZ) + timedelta(days=shift)
    return moment.strftime("%Y-%m-%d")


def _kickoffs() -> dict[int, list[int]]:
    """Every team's kick-off timestamps this season, sorted."""
    current = fetch_round()
    current = current.get("data", current)
    games: dict[int, list[int]] = {}
    for rnd in current["season"]["rounds"]:
        data = fetch_round(rnd["id"])
        for game in data.get("data", data).get("games") or []:
            for side in ("home", "away"):
                team = (game.get(side) or {}).get("id")
                if team and game.get("date"):
                    games.setdefault(team, []).append(game["date"])
    return {team: sorted(dates) for team, dates in games.items()}


def _report(label: str, rows: list[dict], bid) -> None:
    if not rows:
        return
    won = [r for r in rows if bid(r) > r["best"]]
    resale = [r["later"] - bid(r) for r in won if r["later"]]
    share = mean(bid(r) / r["price"] - 1 for r in rows)
    beats = len(won) / len(rows)
    line = f"{label:34} n={len(rows):3} +{share:5.1%}  beats rivals {beats:4.0%}"
    if resale:
        line += (
            f"  {HOLD_DAYS} days on: median {median(resale) / 1e6:+.2f}M,"
            f" profitable {sum(x > 0 for x in resale)}/{len(resale)}"
        )
    print(line)


def main() -> None:
    snaps = {
        doc_id: data.get("prices") or {}
        for doc_id, data in fs.list_documents("price_snapshots")
    }
    players, _ = BiwengerClient.get_competition_maps(config.ALL_PLAYERS_DATA_URL)
    team_of = {str(pid): p.get("teamID") for pid, p in players.items()}
    games = _kickoffs()
    biwenger = build_biwenger_session()
    me = biwenger.user_id
    entries = biwenger.get_all_board_messages(
        config.LEAGUE_BOARD_ALL_URL, until_type=SEASON_START_TYPE
    )

    rows = []
    for sale in wc.sales(entries):
        pid = str(sale.player_id)
        price = (snaps.get(_day(sale.closed, -1)) or {}).get(pid)
        before = (snaps.get(_day(sale.closed, -2)) or {}).get(pid)
        team_games = games.get(team_of.get(pid), [])
        nxt = next((g for g in team_games if g > sale.closed), None)
        if not price or not before or nxt is None:
            continue
        others = [a for user, a in sale.bids.items() if user != me]
        rows.append(
            {
                "price": price,
                "rise": price - before,
                "markets": int((nxt - sale.closed) // 86_400) + 1,
                "best": max(others, default=0),
                "won_at": max(sale.bids.values()),
                "later": (snaps.get(_day(sale.closed, HOLD_DAYS)) or {}).get(pid),
            }
        )
    print(f"Settled auctions with two days of prices and a next match: {len(rows)}\n")

    def ideal(r: dict) -> float:
        return r["price"] + max(r["rise"], 0) * r["markets"] / 2

    def maximum(r: dict) -> float:
        return r["price"] + max(r["rise"], 0) * r["markets"] * MAX_DAMPING

    rising = [r for r in rows if r["rise"] > 0]
    flat = [r for r in rows if r["rise"] <= 0]
    _report("ideal, rising", rising, ideal)
    _report("ideal, falling or flat (= price)", flat, ideal)
    _report("maximum, rising", rising, maximum)
    for share in (0.05, 0.08, 0.15):
        _report(
            f"flat +{share:.0%}, rising",
            rising,
            lambda r, s=share: r["price"] * (1 + s),
        )
        _report(
            f"flat +{share:.0%}, all", rows, lambda r, s=share: r["price"] * (1 + s)
        )
    resale = [r["later"] - r["won_at"] for r in rows if r["later"]]
    print(
        f"\nReal winners: +{mean(r['won_at'] / r['price'] - 1 for r in rows):.1%} over"
        f" the price; {HOLD_DAYS} days on, median {median(resale) / 1e6:+.2f}M,"
        f" profitable {sum(x > 0 for x in resale)}/{len(resale)}"
    )


if __name__ == "__main__":
    main()
