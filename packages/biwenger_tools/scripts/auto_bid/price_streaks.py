"""What a price streak says about the price a week or a month later.

    PYTHONPATH=. python3 packages/biwenger_tools/scripts/auto_bid/price_streaks.py

Read-only: Firestore's `price_snapshots`, and the public catalogue for each
player's points a game. Nothing is written. It prints three readings over
every player in the catalogue, not only those listed on our market:

- the next-day move of the day's top-50 risers against the whole market;
- a player up three days running, his price 7 and 10 days later, by band;
- a player down two days running (the streak's first day), his price 14 and
  28 days later, split by points a game.

Points a game are today's, so they include the rounds after the fall and
flatter the players who held their price. The readings are in
`docs/technical/backend/measurements.md`.
"""

import sys
from datetime import date, timedelta
from pathlib import Path
from statistics import mean, median

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from core.sdk import firestore as fs  # noqa: E402
from packages.biwenger_tools.api import config  # noqa: E402
from packages.biwenger_tools.sdk.biwenger import BiwengerClient  # noqa: E402

THREE_M = 3_000_000
MIN_GAMES = 5


def _later(day: str, days: int) -> str:
    return (date.fromisoformat(day) + timedelta(days=days)).isoformat()


def _pct(values: list[float]) -> str:
    up = sum(v > 0 for v in values) / len(values)
    return f"n={len(values):5}  median {median(values) * 100:+5.1f} %  up {up:4.0%}"


def risers(snaps: dict[str, dict], days: list[str]) -> None:
    top, market = [], []
    for before, today in zip(days, days[1:]):
        nxt = snaps.get(_later(today, 1))
        if not nxt:
            continue
        moves = []
        for pid, price in snaps[today].items():
            prev, after = snaps[before].get(pid), nxt.get(pid)
            if prev and price and after and price >= 200_000:
                moves.append((price / prev - 1, after / price - 1))
        if moves:
            moves.sort(reverse=True)
            top.append(mean(m[1] for m in moves[:50]))
            market.append(mean(m[1] for m in moves))
    ahead = sum(t > m for t, m in zip(top, market))
    print(
        f"Top-50 risers next day {mean(top) * 100:+.2f} % against the market's "
        f"{mean(market) * 100:+.2f} %, ahead on {ahead} of {len(top)} days"
    )
    for hold in (7, 10):
        for label, cheap in (("< 3M", True), (">= 3M", False)):
            out = []
            for i in range(3, len(days)):
                end = snaps.get(_later(days[i], hold)) or {}
                for pid, price in snaps[days[i]].items():
                    seq = [snaps[days[i - k]].get(pid) for k in (3, 2, 1)] + [price]
                    if None in seq or not all(a < b for a, b in zip(seq, seq[1:])):
                        continue
                    if (price < THREE_M) == cheap and end.get(pid):
                        out.append(end[pid] / price - 1)
            if out:
                print(f"Up three days, held {hold:2} days, {label:5}: {_pct(out)}")


def fallers(snaps: dict[str, dict], days: list[str], per_game: dict) -> None:
    groups: dict[str, dict[int, list[float]]] = {}
    for i in range(2, len(days)):
        for pid, price in snaps[days[i]].items():
            p1, p0 = snaps[days[i - 1]].get(pid), snaps[days[i - 2]].get(pid)
            if not (p0 and p1 and price) or not price < p1 < p0:
                continue
            earlier = snaps[days[i - 3]].get(pid) if i >= 3 else None
            if earlier and p0 < earlier:
                continue
            ppg, games = per_game.get(pid, (None, 0))
            if ppg is not None and games >= MIN_GAMES and ppg >= 5.5:
                group = "5.5+ a game"
            elif ppg is not None and games >= MIN_GAMES and ppg >= 4:
                group = "4-5.5 a game"
            else:
                group = "under 4, or few games"
            for horizon in (14, 28):
                end = snaps.get(_later(days[i], horizon)) or {}
                if end.get(pid):
                    for name in ("all", group):
                        groups.setdefault(name, {}).setdefault(horizon, []).append(
                            end[pid] / price - 1
                        )
    for name in ("all", "5.5+ a game", "4-5.5 a game", "under 4, or few games"):
        for horizon, values in sorted(groups.get(name, {}).items()):
            print(f"Down two days, {name:22} +{horizon} days: {_pct(values)}")


def main() -> None:
    snaps = {
        doc_id: data.get("prices") or {}
        for doc_id, data in fs.list_documents("price_snapshots")
    }
    days = sorted(snaps)
    players, _ = BiwengerClient.get_competition_maps(config.ALL_PLAYERS_DATA_URL)
    per_game = {}
    for pid, player in players.items():
        games = int(player.get("playedHome") or 0) + int(player.get("playedAway") or 0)
        points = player.get("points") or 0
        per_game[str(pid)] = (points / games if games else None, games)
    print(f"Prices from {days[0]} to {days[-1]} ({len(days)} days)\n")
    risers(snaps, days)
    print()
    fallers(snaps, days, per_game)


if __name__ == "__main__":
    main()
