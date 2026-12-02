"""Backtest of Oráculo against Jornada Perfecta (JP) on rounds already played.

    PYTHONPATH=. <venv>/bin/python \\
        packages/biwenger_tools/scripts/projections/oraculo_backtest.py \\
        --from-round 13 --to-round 20 --cache-dir ~/.cache/biwenger/oraculo

`<venv>` is one built from `requirements_lock.txt` on Python 3.14, never the
system `python3` (see `CLAUDE.md`).

For each round with known results it grades JP alone, Oráculo's two sources
(`Page`: the per-round Biwenger page, Diario AS points; `LaLiga`: the
all-player route, LaLiga Fantasy points) converted to JP's scale with the
production percentile map, and the production blend at `--weights`
(percent, default 15,30,50), against what the players really scored:

- Spearman rank correlation, per line and overall;
- mean absolute error in points on JP's scale;
- share of the real best eleven the forecast's best eleven holds;
- whether the forecast's captain among players under the 3 M cap landed in
  the best tenth of those players.

Each metric is a mean over rounds with a 95 % bootstrap interval resampling
rounds, and the blends are also shown minus JP round by round. Used for the
Oráculo blend re-check (`docs/technical/backend/measurements.md`).

**Inputs and their limits**

- Real points are SofaScore (`score=2`): the catalogue's `fitness` for each
  club's last five games, aligned through the round payloads, and, for
  older matchdays, `reports[].points["2"]` of player histories already in
  `--player-cache` (the directory `report.py` and `squad_gap.py` fill; copies
  must have been read after the matchday graded, or they read as zeros).
  A player with no known result is left out of the round and counted.
  The round route's own `points` are not scores and are never read.
- JP is `league_jp` in the Firestore projection ledger (read-only), captured
  each morning since round 13. A round without it is graded on Oráculo's
  rank alone, with no error in points and no blend.
- Prices for the captain metric are the day's snapshot in `price_snapshots`
  (read-only); a round without one has no captain verdict.
- Past `chance` reads 0 on every page row and shortlists are not kept, so the
  blend is the one the code computes from points alone.
- A source under `ORACULO_MIN_COVERAGE` of the field in a round is skipped
  there, as production would not blend it.

**Requests.** Biwenger's public host (catalogue, season, one read per recent
matchday) is capped by `--max-requests` (default 50, the owner's limit); a
429 stops the run. Oráculo past rounds are read once, `--delay` seconds apart,
and kept as JSON in `--cache-dir`, so a repeat run reads nothing. Firestore
needs ADC (`gcloud auth application-default login`); `--no-firestore` skips
it and grades on rank alone.
"""

import argparse
import json
import os
import time
from datetime import date

import requests

from packages.biwenger_tools.api import config
from packages.biwenger_tools.api.logic import opponent_effect as oe
from packages.biwenger_tools.api.logic import (
    oraculo_backtest as bt,
)
from packages.biwenger_tools.api.logic import (
    price_history_store,
    projection_ledger,
    projection_ledger_store,
)
from packages.biwenger_tools.api.logic.player_matching import find_player_match
from packages.biwenger_tools.api.logic.rows import build_oraculo_index
from packages.biwenger_tools.sdk import oraculo
from packages.biwenger_tools.sdk.biwenger import (
    ALL_PLAYERS_DATA_URL,
    BIWENGER_CF_BASE,
    BiwengerClient,
)

ROUND_URL = BIWENGER_CF_BASE + "/rounds/la-liga"
HEADERS = {"User-Agent": "Mozilla/5.0"}
MAX_ROUNDS = 8
LINES = ("GK", "DEF", "MID", "FWD", "ALL")


def _get(budget: bt.RequestBudget, url: str, what: str) -> dict:
    budget.spend(what)
    response = requests.get(url, params={"lang": "es"}, headers=HEADERS, timeout=30)
    if response.status_code == 429:
        raise SystemExit(
            f"Biwenger answered 429 reading {what}: stopped. Do not retry in "
            "the same window."
        )
    response.raise_for_status()
    return response.json().get("data") or {}


def _cached(path: str, delay: float, produce) -> list[dict]:
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    time.sleep(delay)
    try:
        rows = produce()
    except oraculo.OraculoError as exc:
        print(f"  {os.path.basename(path)}: {exc}")
        return []
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(rows, fh, ensure_ascii=False)
    return rows


def _history(players: dict, directory: str | None) -> dict[int, dict]:
    """The cached player details, by Biwenger id."""
    if not directory:
        return {}
    out = {}
    for pid, player in players.items():
        path = os.path.join(directory, f"{player.get('slug')}.json")
        if player.get("slug") and os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                out[pid] = json.load(fh)
    return out


def _oraculo_points(players: dict, page: list[dict], lf: list[dict]) -> dict:
    """`{source: {Biwenger id: predicted points}}`, players matched by name
    through the same index production uses."""
    by_source = {
        key: {r["playerId"]: r for r in rows if r.get("playerId") is not None}
        for key, rows in (("page", page), ("lf", lf))
    }
    named = {**by_source["lf"], **by_source["page"]}
    if not named:
        return {"page": {}, "lf": {}}
    index = build_oraculo_index(list(named.values()))
    out: dict[str, dict] = {"page": {}, "lf": {}}
    for pid, player in players.items():
        match = find_player_match(player.get("name") or "", index)
        if not match:
            continue
        oid = match["_oraculo"]["playerId"]
        for key, rows in by_source.items():
            points = (rows.get(oid) or {}).get("predictedPoints")
            if points is not None:
                out[key][pid] = points
    return out


def _first_day(*row_lists: list[dict]) -> date | None:
    days = [
        r["fixtureDate"][:10]
        for rows in row_lists
        for r in rows
        if r.get("fixtureDate")
    ]
    return date.fromisoformat(min(days)) if days else None


def _league_jp() -> dict[int, dict[int, int]]:
    out: dict[int, dict[int, int]] = {}
    for doc in projection_ledger_store.list_all():
        matchday = bt.matchday_number(doc.get("round_name"))
        if matchday and doc.get("league_jp") and matchday not in out:
            out[matchday] = {int(k): v for k, v in doc["league_jp"].items()}
    return out


def _print_table(title: str, header: list[str], rows: list[list]) -> None:
    print(f"\n{title}\n")
    print("| " + " | ".join(header) + " |")
    print("|" + "---|" * len(header))
    for row in rows:
        print("| " + " | ".join(str(cell) for cell in row) + " |")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--from-round", type=int, default=1)
    ap.add_argument("--to-round", type=int, default=99)
    ap.add_argument("--weights", default="15,30,50", help="Oráculo shares, percent")
    ap.add_argument("--cache-dir", required=True, help="Oráculo reads, as JSON")
    ap.add_argument("--player-cache", help="player details cached by report.py")
    ap.add_argument("--delay", type=float, default=4.0, help="seconds between reads")
    ap.add_argument("--max-requests", type=int, default=50, help="Biwenger cap")
    ap.add_argument(
        "--rounds", type=int, default=MAX_ROUNDS, help="round reads at most"
    )
    ap.add_argument("--oraculo-season", type=int)
    ap.add_argument("--no-firestore", action="store_true")
    args = ap.parse_args()

    weights = tuple(int(w) / 100 for w in args.weights.split(","))
    season = args.oraculo_season or 2000 + int(config.CURRENT_SEASON.split("-")[0])
    os.makedirs(args.cache_dir, exist_ok=True)

    budget = bt.RequestBudget(args.max_requests)
    budget.spend("the catalogue")
    players, _ = BiwengerClient.get_competition_maps(ALL_PLAYERS_DATA_URL)
    season_rounds = (
        _get(budget, ROUND_URL, "the season's rounds").get("season") or {}
    ).get("rounds") or []
    rounds = []
    for round_id in oe.matchdays_to_read(season_rounds, min(args.rounds, MAX_ROUNDS)):
        time.sleep(1.0)
        rounds.append(_get(budget, f"{ROUND_URL}/{round_id}", f"round {round_id}"))
    truth = bt.fitness_truth(rounds, players)

    finished = {r["id"] for r in season_rounds if r.get("status") == "finished"}
    complete = projection_ledger.finished_matchdays(season_rounds, finished)
    wanted = {
        n
        for r in season_rounds
        if r["id"] in complete
        and (n := bt.matchday_number(r.get("name")))
        and args.from_round <= n <= args.to_round
    }
    details = _history(players, args.player_cache)
    from_history: dict[int, int] = {}
    for n in wanted:
        ids = [r["id"] for r in season_rounds if bt.matchday_number(r.get("name")) == n]
        known = truth.setdefault(n, {})
        added = 0
        for pid, detail in details.items():
            if pid not in known:
                known[pid] = bt.history_points(detail, ids)
                added += 1
        from_history[n] = added
    graded_truth = {n: bt.balanced_truth(truth.get(n, {}), players) for n in wanted}
    graded = sorted(n for n, t in graded_truth.items() if t)
    skipped = sorted(wanted - set(graded))
    print(
        f"Biwenger requests: {budget.used} of {budget.limit}. "
        f"Rounds graded: {graded}. Not graded: {skipped} (no result known for "
        "any player who has played)."
    )

    ledger = {} if args.no_firestore else _league_jp()
    per_round: dict[str, list[dict]] = {}
    jp_scale: dict[str, bool] = {}
    rows_out = []
    for n in graded:
        page = _cached(
            os.path.join(args.cache_dir, f"page-{season}-{n}.json"),
            args.delay,
            lambda n=n: oraculo.fetch_round_predictions(season, n),
        )
        lf = _cached(
            os.path.join(args.cache_dir, f"lf-{season}-{n}.json"),
            args.delay,
            lambda n=n: oraculo.fetch_fantasy_points(oraculo.round_name(n), season),
        )
        day = _first_day(page, lf)
        prices = (
            None
            if args.no_firestore or day is None
            else price_history_store.prices_on(day)
        )
        built = bt.build_variants(
            players,
            graded_truth[n],
            ledger.get(n),
            _oraculo_points(players, page, lf),
            prices,
            weights,
            config.ORACULO_MIN_COVERAGE,
        )
        for name, variant in built["variants"].items():
            per_round.setdefault(name, []).append(
                {
                    "round": n,
                    **bt.round_metrics(variant.cases, jp_scale=variant.jp_scale),
                }
            )
            jp_scale[name] = variant.jp_scale
        cov = built["coverage"]
        rows_out.append(
            [
                n,
                built["players"],
                from_history[n],
                f"{cov['page']:.0%}" if "page" in cov else "-",
                f"{cov['lf']:.0%}" if "lf" in cov else "-",
                "yes" if n in ledger else "no",
                "yes" if prices else "no",
                ", ".join(built["skipped"]) or "-",
            ]
        )
    _print_table(
        "Rounds graded",
        [
            "Round",
            "Players graded",
            "Results from histories",
            "Page coverage",
            "LaLiga coverage",
            "JP",
            "Prices",
            "Skipped",
        ],
        rows_out,
    )

    order = ["JP", "Page", "LaLiga"] + [
        f"JP+{label}@{round(w * 100)}" for label in bt.SOURCES.values() for w in weights
    ]
    names = [n for n in order if n in per_round]
    table = []
    for name in names:
        got = bt.summarise(per_round[name])
        table.append(
            [name, len(per_round[name])]
            + [bt.format_interval(got.get(f"spearman:{line}")) for line in LINES]
            + [
                bt.format_interval(got.get("mae:ALL")),
                bt.format_interval(got.get("top11")),
                bt.format_interval(got.get("captain")),
            ]
        )
    _print_table(
        "Against real SofaScore points (mean over rounds, 95 % interval)",
        ["Forecast", "Rounds"]
        + [f"Spearman {line}" for line in LINES]
        + ["MAE (points, JP scale)", "Real top eleven found", "Captain in top tenth"],
        table,
    )

    if "JP" in per_round:
        diff = []
        for name in names:
            if name == "JP" or not jp_scale.get(name):
                continue
            pairs = [
                (a, b)
                for a in per_round[name]
                for b in per_round["JP"]
                if a["round"] == b["round"]
            ]
            a_rounds, b_rounds = [p[0] for p in pairs], [p[1] for p in pairs]
            diff.append(
                [name, len(pairs)]
                + [
                    bt.format_interval(bt.paired(a_rounds, b_rounds, key), 3)
                    for key in ("spearman:ALL", "mae:ALL", "top11")
                ]
            )
        _print_table(
            "Minus JP alone, round by round",
            ["Forecast", "Rounds", "Spearman", "MAE (points)", "Real top eleven found"],
            diff,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
