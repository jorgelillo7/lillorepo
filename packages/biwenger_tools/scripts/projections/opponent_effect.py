"""Does a fixture against Barcelona or Real Madrid sink a player's points, and
does Jornada Perfecta's projection already account for it?

    PYTHONPATH=. <venv>/bin/python \
        packages/biwenger_tools/scripts/projections/opponent_effect.py \
        --history ~/.cache/biwenger/opponent_effect.json

`<venv>` is one built from `requirements_lock.txt` on Python 3.14, never the
system `python3` (see `CLAUDE.md`).

Writes nothing to Biwenger or Firestore; `--history` is a local file.

**How to read the output: `docs/technical/backend/projection-ledger.md`,
"The opponent effect".** Each appearance is compared with the same player's
own mean in his other games, so a weak defender is never mistaken for a bad
fixture.

Points are the competition catalogue's `fitness` in SofaScore (`score=2`):
each player's last five results, newest first. The round route says who
played each game and is **not** read for points: its `reports[].points` is
not the game's score. So one run sees each club's last five games, and costs
one catalogue read and at most `--rounds` round reads on the public `cf`
host, none from the account's player-detail budget. `--history` keeps every
appearance seen and merges the next run into it; run it at least every five
rounds and the file holds the season from then on. Older rounds would need
one player-detail read per player (some 550, rate-limited hard) and are not
fetched.

The second half needs `league_jp` in the projection ledger, captured every
morning from round 13 on: ADC (`gcloud auth application-default login`) for
Firestore.
"""

import argparse
import json
import time
from dataclasses import asdict
from pathlib import Path

import requests

from packages.biwenger_tools.api.logic import opponent_effect as oe
from packages.biwenger_tools.api.logic import projection_ledger_store
from packages.biwenger_tools.api.logic.lineup import DEF, FWD, GK, MID
from packages.biwenger_tools.sdk.biwenger import (
    ALL_PLAYERS_DATA_URL,
    BIWENGER_CF_BASE,
    BiwengerClient,
)

ROUND_URL = BIWENGER_CF_BASE + "/rounds/la-liga"
HEADERS = {"User-Agent": "Mozilla/5.0"}
# Each club's last five games sit in the last five or six matchdays; a
# postponed game can put one further back.
MAX_ROUNDS = 8
FITNESS_DEPTH = 5

GROUPS = (
    ("DEF+POR", {GK, DEF}),
    ("DEF", {DEF}),
    ("POR", {GK}),
    ("MED", {MID}),
    ("DEL", {FWD}),
)


def _get_round(round_id: int | None) -> dict:
    url = ROUND_URL if round_id is None else f"{ROUND_URL}/{round_id}"
    response = requests.get(url, params={"lang": "es"}, headers=HEADERS, timeout=30)
    response.raise_for_status()
    return response.json().get("data") or {}


def _recent_rounds(limit: int, delay: float) -> list[dict]:
    season = (_get_round(None).get("season") or {}).get("rounds") or []
    rounds = []
    for round_id in oe.matchdays_to_read(season, limit):
        time.sleep(delay)
        rounds.append(_get_round(round_id))
    return rounds


def _load(path: Path | None) -> list:
    if path is None or not path.exists():
        return []
    return [oe.Appearance(**row) for row in json.loads(path.read_text())]


def _save(path: Path | None, apps: list) -> None:
    if path is None:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps([asdict(a) for a in apps], ensure_ascii=False))


def _line(label: str, summary: dict | None) -> str:
    if summary is None:
        return f"  {label:16s} n=0"
    return (
        f"  {label:16s} n={summary['n']:3d}  media {summary['mean']:+5.2f}  "
        f"mediana {summary['median']:+5.2f}  "
        f"por debajo de su media {summary['below']}/{summary['n']}"
    )


def _print_effect(apps: list, opponents: list[str]) -> None:
    print("Puntos frente a la media propia en el resto de partidos (SofaScore)")
    for label, positions in GROUPS:
        ranked = sorted(
            (
                (oe.summarize(oe.opponent_deltas(apps, opp, positions)), opp)
                for opp in opponents
            ),
            key=lambda pair: pair[0]["mean"] if pair[0] else 0,
        )
        print(f"\n{label} — los tres rivales peores y los vigilados")
        shown = [opp for _, opp in ranked[:3]] + list(oe.WATCHED)
        for summary, opp in ranked:
            if opp in shown:
                print(_line(opp, summary))


def _print_matches(apps: list) -> None:
    for opp in oe.WATCHED:
        matches = oe.by_match(oe.opponent_deltas(apps, opp, {GK, DEF}))
        below = sum(1 for m in matches if m["mean"] < 0)
        print(f"\nDEF+POR contra {opp}, por partido: {below}/{len(matches)} negativos")
        for m in matches:
            where = "casa" if m["home"] else "fuera"
            print(
                f"  {m['round_name']:24s} {m['team']:16s} {where:5s} "
                f"media {m['mean']:+5.1f}  (n={m['n']})"
            )


def _print_jp(apps: list) -> None:
    league_jp = {
        doc["round_id"]: doc["league_jp"]
        for doc in projection_ledger_store.list_all()
        if doc.get("league_jp")
    }
    print(
        f"\nJornada Perfecta frente a lo real ({len(league_jp)} jornadas con league_jp)"
    )
    for opp in oe.WATCHED:
        rows = oe.jp_vs_real(apps, league_jp, opp, {GK, DEF})
        if not rows:
            print(f"  {opp}: sin muestras todavía")
            continue
        jp = oe.summarize([(j, None) for j, _, _ in rows])
        real = oe.summarize([(r, None) for _, r, _ in rows])
        print(
            f"  {opp}: n={len(rows)}  JP {jp['mean']:+6.1f} SF frente a su media  ·  "
            f"real {real['mean']:+5.2f} pts frente a su media"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--delay", type=float, default=1.0)
    parser.add_argument(
        "--rounds", type=int, default=MAX_ROUNDS, help="round reads at most"
    )
    parser.add_argument(
        "--history", type=Path, help="local file of the appearances seen so far"
    )
    parser.add_argument(
        "--no-ledger", action="store_true", help="skip the Firestore half"
    )
    args = parser.parse_args()

    rounds = _recent_rounds(min(args.rounds, MAX_ROUNDS), args.delay)
    players, _ = BiwengerClient.get_competition_maps(ALL_PLAYERS_DATA_URL)
    fitness = {pid: p.get("fitness") or [] for pid, p in players.items()}
    check = oe.alignment(rounds, fitness, FITNESS_DEPTH)
    print(
        f"Resultados del catálogo frente a quién jugó: {check['matched']} con "
        f"puntos, {check['unscored']} sin ellos"
    )
    if check["unscored"] > check["matched"] // 20:
        print(
            "  ⚠️ Más de un 5 % sin puntos: falta algún partido reciente en las "
            "jornadas leídas y los resultados pueden estar desplazados."
        )
    fresh = oe.appearances(rounds, fitness)
    apps = oe.merge(_load(args.history), fresh)
    _save(args.history, apps)

    opponents = sorted({a.opponent for a in apps})
    print(
        f"{len(apps)} actuaciones ({len(fresh)} de esta lectura), "
        f"{len({a.game_id for a in apps})} partidos\n"
    )
    _print_effect(apps, opponents)
    _print_matches(apps)
    if not args.no_ledger:
        _print_jp(apps)


if __name__ == "__main__":
    main()
