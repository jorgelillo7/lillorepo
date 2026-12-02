"""How much a fixture moves a player's points: each appearance against a given
opponent, measured against the same player's own mean in his other games.

Pure. Who played which game comes from Biwenger round payloads
(`games[].home/away.reports[].player`) that the caller fetched. The points do
**not**: `reports[].points` on the round route is not the game's fantasy
score (in one round it differed from the real one for 278 of 309 players).
They come from the competition catalogue's `fitness`, each player's last
results, newest first, one entry per game of his club: the score when he
played, a status or nothing when he did not. How to read the output:
`docs/technical/backend/projection-ledger.md`.
"""

import statistics
from collections import defaultdict
from dataclasses import dataclass

# The opponents under suspicion. Left out of every baseline, so a bad
# afternoon against one cannot lower the bar the other is measured against.
WATCHED = ("Barcelona", "Real Madrid")

# Fewer other games than this and a player's "usual" is one or two
# afternoons, not a mean.
MIN_OTHER_GAMES = 3


@dataclass(frozen=True)
class Appearance:
    player_id: int | None
    name: str | None
    position: int | None
    team: str | None
    opponent: str | None
    home: bool
    points: int | float
    round_id: int | None
    round_name: str | None
    game_id: int | None


def matchdays_to_read(season_rounds: list[dict], limit: int) -> list[int]:
    """One round id per matchday that has been played or is in play, the
    latest listed first, at most `limit`. A matchday's "aplazada" ids list
    the same games as its first id, so one read covers them."""
    seen: set = set()
    ids = []
    for rnd in reversed(season_rounds):
        if rnd.get("status") == "pending":
            continue
        name = (rnd.get("name") or "").split(" (")[0].strip() or rnd.get("id")
        if name in seen:
            continue
        seen.add(name)
        ids.append(rnd["id"])
    return ids[:limit]


def _finished_games(rounds: list[dict]) -> list[tuple[dict, dict]]:
    """`(game, round)` for every finished game, each game once.

    Biwenger lists a postponed matchday's games under the original round and
    again under each "aplazada" id, so games are deduplicated by their id;
    the first round that lists one names it.
    """
    seen: set = set()
    out = []
    for rnd in rounds:
        for game in rnd.get("games") or []:
            if game.get("status") != "finished" or game.get("id") in seen:
                continue
            seen.add(game.get("id"))
            out.append((game, rnd))
    return out


def games_back(rounds: list[dict]) -> dict[tuple, int]:
    """`{(team_id, game_id): n}`: the game is that club's `n`-th most recent
    finished one among `rounds`, 0 the latest. This is the index of the
    game's result in a player's `fitness`, so `rounds` must hold every game
    the club has played since the oldest one of interest."""
    by_team: dict = defaultdict(list)
    for game, _ in _finished_games(rounds):
        for side in ("home", "away"):
            team_id = (game.get(side) or {}).get("id")
            by_team[team_id].append((game.get("date") or 0, game.get("id")))
    return {
        (team_id, game_id): index
        for team_id, games in by_team.items()
        for index, (_, game_id) in enumerate(sorted(games, reverse=True))
    }


def _score(results: list | None, index: int) -> int | float | None:
    """The score at `index` of a `fitness` list, or `None` when the player did
    not play that game or the list does not reach it."""
    if not results or index >= len(results):
        return None
    value = results[index]
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value


def _reports(rounds: list[dict]):
    """`(report, side, game, round, games back)` for every report of every
    finished game."""
    back = games_back(rounds)
    for game, rnd in _finished_games(rounds):
        for side in ("home", "away"):
            team = game.get(side) or {}
            index = back.get((team.get("id"), game.get("id")))
            for report in team.get("reports") or []:
                yield report, side, game, rnd, index


def appearances(rounds: list[dict], fitness: dict) -> list[Appearance]:
    """Every appearance in a finished game whose score the catalogue holds.

    `fitness` is `{player_id: [latest result, …]}` from the competition
    catalogue. A report names who played; his score is the `fitness` entry
    for that game of his club. A game further back than the list reaches, or
    a report whose entry is not a score, yields no appearance.
    """
    out: list[Appearance] = []
    for report, side, game, rnd, index in _reports(rounds):
        player = report.get("player") or {}
        points = (
            _score(fitness.get(player.get("id")), index) if index is not None else None
        )
        if points is None:
            continue
        team = game.get(side) or {}
        opp = game.get("away" if side == "home" else "home") or {}
        out.append(
            Appearance(
                player_id=player.get("id"),
                name=player.get("name"),
                position=player.get("position"),
                team=team.get("name"),
                opponent=opp.get("name"),
                home=side == "home",
                points=points,
                round_id=rnd.get("id"),
                round_name=rnd.get("name"),
                game_id=game.get("id"),
            )
        )
    return out


def alignment(rounds: list[dict], fitness: dict, depth: int = 5) -> dict:
    """How well `fitness` lines up with who the round payloads say played,
    over each club's last `depth` games: `matched` reports with a score,
    `unscored` reports whose entry is not one. A shifted list, from a game
    missing in `rounds` or a player who changed club, shows up as `unscored`.
    """
    matched = unscored = 0
    for report, _, _, _, index in _reports(rounds):
        if index is None or index >= depth:
            continue
        results = fitness.get((report.get("player") or {}).get("id"))
        if results is None:
            continue
        if _score(results, index) is None:
            unscored += 1
        else:
            matched += 1
    return {"matched": matched, "unscored": unscored}


def merge(known: list[Appearance], fresh: list[Appearance]) -> list[Appearance]:
    """`known` with `fresh` added, one appearance per player and game; a
    fresh one replaces what was known. The catalogue only reaches five games
    back, so the season is built by merging one run's appearances into the
    last."""
    merged = {(a.player_id, a.game_id): a for a in known}
    merged.update({(a.player_id, a.game_id): a for a in fresh})
    return list(merged.values())


def _by_player(apps: list[Appearance]) -> dict[int | None, list[Appearance]]:
    grouped: dict[int | None, list[Appearance]] = defaultdict(list)
    for app in apps:
        grouped[app.player_id].append(app)
    return grouped


def opponent_deltas(
    apps: list[Appearance], opponent: str, positions: set
) -> list[tuple[float, Appearance]]:
    """`(points − own mean elsewhere, appearance)` for each appearance of a
    player in `positions` against `opponent`. "Elsewhere" excludes every
    `WATCHED` opponent; a player with fewer than `MIN_OTHER_GAMES` there is
    left out."""
    grouped = _by_player(apps)
    out = []
    for app in apps:
        if app.opponent != opponent or app.position not in positions:
            continue
        others = [a.points for a in grouped[app.player_id] if a.opponent not in WATCHED]
        if len(others) < MIN_OTHER_GAMES:
            continue
        out.append((app.points - statistics.mean(others), app))
    return out


def summarize(deltas: list[tuple[float, object]]) -> dict | None:
    """`{n, mean, median, below}` of the deltas — `below` counts how many
    scored under their own mean — or `None` for an empty sample."""
    values = [d for d, _ in deltas]
    if not values:
        return None
    return {
        "n": len(values),
        "mean": statistics.mean(values),
        "median": statistics.median(values),
        "below": sum(1 for v in values if v < 0),
    }


def by_match(deltas: list[tuple[float, Appearance]]) -> list[dict]:
    """The deltas averaged per team and game, worst first. Appearances in one
    game are not independent — one heavy defeat sinks a whole back line — so
    this is the count to read before the per-appearance one."""
    grouped: dict[tuple, list[float]] = defaultdict(list)
    for delta, app in deltas:
        grouped[(app.game_id, app.round_name, app.team, app.home)].append(delta)
    rows = [
        {
            "round_name": round_name,
            "team": team,
            "home": home,
            "n": len(values),
            "mean": statistics.mean(values),
        }
        for (_, round_name, team, home), values in grouped.items()
    ]
    return sorted(rows, key=lambda row: row["mean"])


def jp_vs_real(
    apps: list[Appearance],
    league_jp: dict[int, dict[str, int]],
    opponent: str,
    positions: set,
) -> list[tuple[float, float, Appearance]]:
    """`(jp delta, real delta, appearance)` against `opponent`, on the rounds
    whose capture holds Jornada Perfecta's projection for the player.

    Both deltas use the same baseline rounds — the player's other rounds with
    a projection, `WATCHED` opponents excluded — so the pair says whether the
    projection moved with the fixture as much as the points did.
    `league_jp` is `{round_id: {str(bw_id): jp_sf}}`.
    """
    scored: list[tuple[Appearance, int]] = []
    for app in apps:
        projected = league_jp.get(app.round_id) if app.round_id is not None else None
        jp = (projected or {}).get(str(app.player_id))
        if jp is not None:
            scored.append((app, jp))
    grouped: dict[int | None, list[tuple[Appearance, int]]] = defaultdict(list)
    for app, jp in scored:
        grouped[app.player_id].append((app, jp))

    out = []
    for app, jp in scored:
        if app.opponent != opponent or app.position not in positions:
            continue
        others = [
            (a.points, j)
            for a, j in grouped[app.player_id]
            if a.opponent not in WATCHED
        ]
        if len(others) < MIN_OTHER_GAMES:
            continue
        jp_delta = jp - statistics.mean(j for _, j in others)
        real_delta = app.points - statistics.mean(p for p, _ in others)
        out.append((jp_delta, real_delta, app))
    return out
