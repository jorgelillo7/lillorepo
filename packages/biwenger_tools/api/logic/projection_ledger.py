"""A daily snapshot of the Oráculo blend against Jornada Perfecta alone.

`ORACULO_W`, `ORACULO_MAX_MOVE` and `ORACULO_MIN_COVERAGE` (`api/config.py`)
were set by hand, with nothing measuring whether the blend they define
actually beats Jornada Perfecta alone. This module builds the record that
can answer that: for the round the morning's lineup pick actually lands on,
the eleven the blend fields and the eleven Jornada Perfecta alone would
field, side by side.

Pure functions only; `projection_ledger_store.py` owns the one collection
this needs, so a Firestore failure can never reach here.
"""

import json
from datetime import datetime, timedelta

from packages.biwenger_tools.api.logic import round_context
from packages.biwenger_tools.api.logic.lineup import solve_lineup
from packages.biwenger_tools.api.logic.player_matching import find_player_match
from packages.biwenger_tools.api.player_formatting import SCORE_SF
from packages.biwenger_tools.sdk.jp import get_predict_rate

# The shape of a `proyecciones` document (`docs/firestore.md`). A document
# without the field was written before the schema was named; `coverage` reads
# both alike.
SCHEMA_VERSION = 1


def target_round(round_data: dict, now: datetime) -> int | None:
    """The round id this morning's lineup pick actually lands on, or `None`.

    Biwenger registers the lineup for whichever round has not kicked off yet
    (`openspec/project.md`, "the lineup is registered before the matchday
    begins"). Under *jornada única* the current round is usually already
    under way by 07:15, so the target is normally `round_data["next"]`, not
    `round_data["id"]` — the column a naive read would grab.

    Returns `None` rather than guessing when neither kickoff can be
    confirmed: the caller must never write once a match may already have
    started, and an unconfirmed kickoff is treated the same as a confirmed
    one in the past.
    """
    if not isinstance(round_data, dict):
        return None

    current_id = round_data.get("id")
    current_kickoff = round_context.first_kickoff(round_data.get("games"))
    if current_id is not None and current_kickoff is not None and now < current_kickoff:
        return current_id

    nxt = round_data.get("next") or {}
    next_id = nxt.get("id")
    next_kickoff = round_context.first_kickoff(nxt.get("games"))
    if next_id is not None and next_kickoff is not None and now < next_kickoff:
        return next_id

    return None


def lineup_round(get_round, now: datetime) -> dict | None:
    """The round this morning's eleven scores, read whole by id, or `None`.

    `target_round`'s answer, unless that round's first game read by id has
    already kicked off: then it is the rest of a matchday played earlier
    ("Jornada 8 (aplazada)" with nine games in October and one in December),
    whose games score with the eleven frozen at that first kick-off, and the
    eleven set now lands on the round after it. Raises what `get_round` raises.
    """
    round_id = target_round(get_round(), now)
    if round_id is None:
        return None
    target = get_round(round_id)
    if not isinstance(target, dict):
        return None
    first = round_context.first_kickoff(target.get("games"))
    if first is None or now < first:
        return target
    following_id = (target.get("next") or {}).get("id")
    if following_id is None:
        return None
    following = get_round(following_id)
    if not isinstance(following, dict):
        return None
    kickoff = round_context.first_kickoff(following.get("games"))
    return following if kickoff is not None and now < kickoff else None


def _jp_sf(row: dict) -> int | None:
    return get_predict_rate(row.get("jp_player"), SCORE_SF)


def _strip_blend(rows: list) -> list:
    """`rows` with the blend switched off, so `solve_lineup` falls back to
    `jp_sf` (`shown_score`'s own contract) — the eleven Jornada Perfecta alone
    would field. A row whose number the round itself set (`round_value`:
    Oráculo's for this week's game, or a stand-in) keeps it: that is not the
    blend, and dropping it would grade the stand-in rule as the blend."""
    return [{**row, "custom_prediction": row.get("round_value")} for row in rows]


def _xi_summary(result: dict | None) -> dict | None:
    if result is None:
        return None
    captain = result.get("captain")
    return {
        "formation": result["formation"],
        "player_ids": [row["bw_id"] for row, _ in result["starters"]],
        "captain_id": captain["bw_id"] if captain else None,
    }


def build_snapshot(
    round_id: int, round_name: str | None, season: str, rows: list, now: datetime
) -> dict:
    """The document `projection_ledger_store.write` persists.

    Runs `solve_lineup` twice — once on `rows` as built, once with the blend
    stripped — never through `pick_lineup`: this is exactly the counterfactual
    `xi_snapshot`'s own docstring warns must not reach `provider_watch`'s
    audit trail, and running it twice would additionally double whichever
    call did.
    """
    blended = solve_lineup(rows)
    jp_only = solve_lineup(_strip_blend(rows))
    blended_xi = _xi_summary(blended)
    jp_only_xi = _xi_summary(jp_only)

    diff: dict[str, list] = {"only_blended": [], "only_jp": []}
    differs = False
    if blended_xi is not None and jp_only_xi is not None:
        blended_ids = set(blended_xi["player_ids"])
        jp_ids = set(jp_only_xi["player_ids"])
        diff = {
            "only_blended": sorted(blended_ids - jp_ids),
            "only_jp": sorted(jp_ids - blended_ids),
        }
        differs = bool(diff["only_blended"] or diff["only_jp"])

    return {
        "season": season,
        "round_id": round_id,
        "round_name": round_name,
        "captured_at": now.isoformat(),
        "has_projection": True,
        "schema_version": SCHEMA_VERSION,
        "players": [
            {
                "bw_id": row.get("bw_id"),
                "name": row.get("name"),
                "position_id": row.get("position_id"),
                "jp_sf": _jp_sf(row),
                "oraculo_points": row.get("oraculo_points"),
                "oraculo_matched": bool(row.get("oraculo_matched")),
                "oraculo_chance": row.get("oraculo_chance"),
                "oraculo_lists": list(row.get("oraculo_lists") or []),
                "custom_prediction": row.get("custom_prediction"),
                "round_source": row.get("round_source"),
                "no_round_game": bool(row.get("no_round_game")),
                "price": row.get("price"),
                "jp_status": (row.get("jp_player") or {}).get("status"),
                "jp_in_lineup": (
                    (row.get("jp_player") or {}).get("nextMatch") or {}
                ).get("playerInLineup"),
            }
            for row in rows
        ],
        "blended_xi": blended_xi,
        "jp_only_xi": jp_only_xi,
        "xi_differs": differs,
        "xi_diff": diff,
    }


def xi_real_points(player_ids: list, captain_id: int | None, real_points: dict) -> int:
    """The eleven's actual score: each player's real points, captain doubled.

    A player absent from `real_points` counts as `0`, not Biwenger's `-4`
    "unoccupied position" penalty — every slot here is filled by a named
    player, one who this time drew no `rawStats` events for the round (did
    not play, or no report reached us), which the league's own scoring
    already treats as a plain zero rather than an empty seat.
    """
    total = 0
    for player_id in player_ids:
        points = real_points.get(player_id, 0)
        total += points * 2 if player_id == captain_id else points
    return total


def extract_applied_lineup(round_league_data: dict, user_id: int) -> dict | None:
    """This manager's actually-fielded eleven for a round, from
    `BiwengerClient.get_round_league()`'s payload, or `None` if the round's
    standings do not carry him.

    `player_ids` drops the `null` bench slots `lineup.players` sends for an
    unfilled position — Biwenger's own -4-per-empty-slot penalty already
    priced those into `points`, and there is no id left to score again here.
    """
    standings = (round_league_data.get("league") or {}).get("standings") or []
    for entry in standings:
        if entry.get("id") != user_id:
            continue
        lineup = entry.get("lineup") or {}
        captain = lineup.get("captain") or {}
        return {
            "formation": lineup.get("type"),
            "player_ids": [pid for pid in (lineup.get("players") or []) if pid],
            "captain_id": captain.get("id"),
            "points": entry.get("points"),
        }
    return None


def outcome_totals(document: dict) -> tuple[int, int] | None:
    """The real score of the blended eleven and of the Jornada-Perfecta-alone
    eleven for a stored round, or `None` when it cannot be known.

    `report.py --apply` stores the two totals; the morning digest stores
    per-player points and no totals, so they are scored here from those.
    Only when every player of both elevens has points, though: a player
    whose reports could not be read has none stored, and counting him as 0
    would invent a result.
    """
    actual = document.get("actual") or {}
    if (
        actual.get("blended_total") is not None
        and actual.get("jp_only_total") is not None
    ):
        return actual["blended_total"], actual["jp_only_total"]
    points = actual.get("player_points") or {}
    elevens = [document.get("blended_xi") or {}, document.get("jp_only_xi") or {}]
    ids = [pid for xi in elevens for pid in xi.get("player_ids") or []]
    if not ids or any(pid not in points for pid in ids):
        return None
    blended, jp_only = (
        xi_real_points(xi.get("player_ids") or [], xi.get("captain_id"), points)
        for xi in elevens
    )
    return blended, jp_only


def extract_league_lineups(round_league_data: dict) -> list[dict]:
    """Every manager's fielded lineup for a round, from `get_round_league()`'s
    payload: formation, eleven ids in Biwenger's order (empty slots dropped),
    `reserves` with its empty slots kept (the index is the line the reserve
    covers: keeper, defender, midfielder, forward), captain, the round's
    `points` and `round_position`, the standing's `season_points` and
    `position`, and `saved_at` when the payload dates it. `lineup` keeps the
    raw block as JSON, so a field not modelled here is not lost."""
    standings = (round_league_data.get("league") or {}).get("standings") or []
    out = []
    for entry in standings:
        lineup = entry.get("lineup") or {}
        out.append(
            {
                "id": entry.get("id"),
                "name": entry.get("name"),
                "position": entry.get("position"),
                "season_points": entry.get("points"),
                "formation": lineup.get("type"),
                "player_ids": [pid for pid in (lineup.get("players") or []) if pid],
                "reserves": list(lineup.get("reserves") or []),
                "captain_id": (lineup.get("captain") or {}).get("id"),
                "points": lineup.get("points"),
                "round_position": lineup.get("position"),
                "saved_at": lineup.get("date"),
                "lineup": json.dumps(lineup, sort_keys=True),
            }
        )
    return out


def extract_league_points(round_league_data: dict) -> list[dict]:
    """Every manager's score for the round, from `get_round_league()`'s
    payload: `lineup.points`, the round's own score — the standing's `points`
    is the season total. A member who fielded nothing has no round score and
    is left out rather than counted as 0.
    """
    standings = (round_league_data.get("league") or {}).get("standings") or []
    out = []
    for entry in standings:
        points = (entry.get("lineup") or {}).get("points")
        if points is None:
            continue
        out.append({"id": entry.get("id"), "name": entry.get("name"), "points": points})
    return out


_SQUAD_FIELDS = {
    "bw_id": "bw_id",
    "price": "price",
    "clause": "clause_value",
    "clause_invested": "clause_invested",
    "clause_locked_until": "clause_locked_until",
    "acq_price": "acq_price",
    "acq_date": "acq_date",
}


def league_squads(squads: dict) -> dict[str, list[dict]]:
    """Every manager's squad as `league_compare.collect_with_squads` read it,
    keyed by manager id as a string: each player's id, price, clause, what
    was invested in it, when it can be paid, and what he cost and when."""
    return {
        str(entry["manager_id"]): [
            {key: row.get(field) for key, field in _SQUAD_FIELDS.items()}
            for row in entry.get("rows") or []
        ]
        for entry in squads.values()
        if entry.get("manager_id") is not None
    }


def league_ranking(document: dict) -> list[dict]:
    """Every squad's projected eleven against what it scored, for one round:
    `[{manager, projected, projected_rank, points, points_rank}]`, best
    projection first, or `[]` until the round has both halves.

    The check the ledger exists to allow beyond the blend: whether the
    projection that ranks a squad near the top is the one that finishes it at
    the bottom. Managers are matched by id when the capture stored them
    (`league_managers`), so a renamed team still joins, and by name before
    that; a renamed manager is shown by his name at collection. Equal values
    keep their stored order.
    """
    stored = document.get("league_projection") or {}
    ids = document.get("league_managers") or {}
    points_rows = (document.get("actual") or {}).get("league_points") or []
    if ids:
        current = {row.get("id"): row["name"] for row in points_rows}
        projected = {
            current.get(ids.get(name), name): value for name, value in stored.items()
        }
    else:
        projected = dict(stored)
    scored = {row["name"]: row["points"] for row in points_rows}
    names = [name for name in projected if name in scored]
    by_projection = sorted(names, key=lambda name: -projected[name])
    by_points = sorted(names, key=lambda name: -scored[name])
    return [
        {
            "manager": name,
            "projected": projected[name],
            "projected_rank": by_projection.index(name) + 1,
            "points": scored[name],
            "points_rank": by_points.index(name) + 1,
        }
        for name in by_projection
    ]


# How many rounds where the two elevens actually differed before the summary
# will commit to a direction. A sign test over fewer than this cannot tell a
# consistent blend from a run of luck, and a number printed early is a number
# somebody acts on — the point of measuring was to stop deciding by feel, so
# a premature verdict defeats the exercise rather than advancing it.
MIN_ROUNDS_FOR_VERDICT = 10


def grade(documents: list) -> dict:
    """What the stored rounds add up to, and whether that is yet anything.

    Only rounds that carry a projection, have their outcome, **and** whose two
    elevens differed are evidence. A round both versions would have played
    identically contributes a zero that is not a measurement: averaging it in
    moves the answer towards "no effect" by arithmetic rather than by
    observation, and most rounds are that round.
    """
    compared = []
    for document in documents or []:
        if not document.get("has_projection"):
            continue
        if not document.get("xi_differs"):
            continue
        totals = outcome_totals(document)
        if totals is None:
            continue
        blended, jp_only = totals
        compared.append(
            {
                "round_id": document.get("round_id"),
                "blended": blended,
                "jp_only": jp_only,
                "delta": blended - jp_only,
            }
        )

    deltas = [row["delta"] for row in compared]
    won = sum(1 for delta in deltas if delta > 0)
    lost = sum(1 for delta in deltas if delta < 0)
    enough = len(compared) >= MIN_ROUNDS_FOR_VERDICT
    return {
        "rounds_stored": len(documents or []),
        "rounds_compared": len(compared),
        "rounds_needed": max(0, MIN_ROUNDS_FOR_VERDICT - len(compared)),
        "rows": compared,
        "deltas": deltas,
        "blend_won": won,
        "blend_lost": lost,
        "total_delta": sum(deltas),
        "verdict": (f"{won} of {len(compared)} to the blend" if enough else None),
    }


def next_round_to_collect(documents: list, finished_ids: set) -> int | None:
    """The oldest stored round Biwenger calls finished that has no outcome.

    One per run, oldest first. A backlog then drains a round a day rather
    than spending a whole morning's request budget in a single spike, on a
    path that shares its rate limit with the phone app.

    Presence of the key decides, not its contents: a round whose outcome is
    legitimately empty must not be re-read every morning for the rest of the
    season.

    A round Biwenger has not finished is skipped rather than read early:
    under *jornada única* it is not final until every match in it is played,
    so an early read would store a partial total as though it were the
    result — and the outcome of a finished round never changes, which is the
    only reason caching it is safe at all.
    """
    pending = [
        document.get("round_id")
        for document in documents or []
        if document.get("round_id") in (finished_ids or set())
        and "actual" not in document
    ]
    return min(pending) if pending else None


def oraculo_scales(page_rows: list, picks: dict) -> dict:
    """`{slug: {"page", "api", "chance"}}` for every player Oráculo projects
    both on its predictions page and in its API lists, for the same fixture.

    The two disagree by more than a constant; keeping both on the same morning
    is what lets graded rounds say which one tracks Biwenger's points. The API
    lists carry only the ~60 players Oráculo recommends.
    """
    api = {
        (entry.get("playerId"), entry.get("fixtureId")): entry
        for entries in (picks or {}).values()
        for entry in entries or []
    }
    out = {}
    for row in page_rows or []:
        pick = api.get((row.get("playerId"), row.get("fixtureId")))
        if pick is None or row.get("slug") is None:
            continue
        out[row["slug"]] = {
            "page": row.get("predictedPoints"),
            "api": pick.get("predictedPoints"),
            "chance": row.get("chance"),
        }
    return out


def league_oraculo(biwenger_players: dict, oraculo_index: dict) -> dict[str, dict]:
    """`{bw_id: {"page", "all", "chance", "date"}}` for every Biwenger player
    on Oráculo's predictions page: its points in the page's own scale, its
    all-player route's number for the same fixture (`allPoints` on the row,
    `None` when that route was not read), the chance of starting and the day
    of the fixture they refer to.

    `oraculo_index` is built from the page's rows as read, before any scale
    fix, so the whole competition can be graded and not only the listed
    players. A player the page does not carry is left out.
    """
    out = {}
    for bw_id, player in (biwenger_players or {}).items():
        match = find_player_match(player.get("name") or "", oraculo_index)
        entry = (match or {}).get("_oraculo")
        if not entry:
            continue
        out[str(bw_id)] = {
            "page": entry.get("predictedPoints"),
            "all": entry.get("allPoints"),
            "chance": entry.get("chance"),
            "date": (entry.get("fixtureDate") or "")[:10] or None,
        }
    return out


# Enough for a capture every morning of a long week and several forced picks.
MAX_READS_KEPT = 40


def hours_to_kickoff(round_data: dict, round_id: int, now: datetime) -> float | None:
    """Hours from `now` to the first kick-off of `round_id`, whichever of the
    current round and `next` it is; `None` when its kick-off cannot be read."""
    if not isinstance(round_data, dict):
        return None
    games = (
        round_data.get("games")
        if round_data.get("id") == round_id
        else (round_data.get("next") or {}).get("games")
    )
    kickoff = round_context.first_kickoff(games)
    if kickoff is None:
        return None
    return round((kickoff - now).total_seconds() / 3600, 1)


def oraculo_read(league: dict | None, now: datetime, hours: float | None) -> dict:
    """When `league` (a `league_oraculo`) was read, how long before the
    round's first kick-off, and how much of it Oráculo had filled in. Oráculo
    adds players and refines chances as the kick-off approaches, so a number
    means little without the hour it was read at."""
    rows = list((league or {}).values())
    return {
        "at": now.isoformat(),
        "hours_to_kickoff": hours,
        "players": len(rows),
        "with_page_points": sum(1 for row in rows if row.get("page") is not None),
        "with_all_points": sum(1 for row in rows if row.get("all") is not None),
        "with_chance": sum(1 for row in rows if row.get("chance") is not None),
    }


def carry_reads(snapshot: dict, previous: dict | None, read: dict) -> None:
    """Add to `snapshot`, in place, the round's history of Oráculo reads.

    The store replaces the round's document on every capture, so only the
    last read before kick-off survives by default. `oraculo_reads` keeps one
    summary line per capture (the newest `MAX_READS_KEPT`), and `first_read`
    keeps the round's earliest capture whole, both providers, so a decision
    taken days ahead can be graded against what was known then. A capture
    whose Oráculo read failed still adds its line and never becomes the first.
    """
    previous = previous or {}
    reads = [*(previous.get("oraculo_reads") or []), read]
    snapshot["oraculo_reads"] = reads[-MAX_READS_KEPT:]
    first = previous.get("first_read")
    if not first and snapshot.get("league_oraculo"):
        first = {
            **read,
            "league_oraculo": snapshot["league_oraculo"],
            "league_jp": snapshot.get("league_jp") or {},
        }
    if first:
        snapshot["first_read"] = first


def _top_players(entries: list | None) -> list[dict]:
    return [
        {
            "slug": entry.get("slug"),
            "points": entry.get("predictedPoints"),
            "chance": entry.get("chance"),
        }
        for entry in entries or []
    ]


def oraculo_fixtures(fixtures: list | None) -> list[dict]:
    """Each fixture of Oráculo's lists response as stored: the day, both
    teams, win/draw/win percentages, the predicted score and each side's top
    players with their SofaScore points. Team names are the site's."""
    return [
        {
            "fixture_id": fixture.get("fixtureId"),
            "date": (fixture.get("fixtureDate") or "")[:10] or None,
            "home": fixture.get("homeTeamName"),
            "away": fixture.get("awayTeamName"),
            "home_win": fixture.get("homeWinPct"),
            "draw": fixture.get("drawPct"),
            "away_win": fixture.get("awayWinPct"),
            "predicted_home": fixture.get("predictedHome"),
            "predicted_away": fixture.get("predictedAway"),
            "home_top": _top_players(fixture.get("homeTopPlayers")),
            "away_top": _top_players(fixture.get("awayTopPlayers")),
        }
        for fixture in fixtures or []
    ]


def league_jp(rows: list) -> dict[str, int]:
    """Jornada Perfecta's SF for every row it projects, keyed by the Biwenger
    id as a string (Firestore map keys must be strings). A player it does not
    project is left out: no projection is not a projection of zero."""
    out = {}
    for row in rows:
        jp_sf = _jp_sf(row)
        if jp_sf is not None and row.get("bw_id") is not None:
            out[str(row["bw_id"])] = jp_sf
    return out


# A refusal still standing a week after the first one is not a report Biwenger
# has yet to file; it is one it filed somewhere else. The week starts at the
# first refusal, not at the capture: a split matchday finishes weeks after it.
REFUSAL_FINAL_AFTER = timedelta(days=7)


def refusal_is_final(document: dict, now: datetime) -> bool:
    """Whether a round refused for missing reports should stop being retried:
    its first refusal (`refused_since`) is at least `REFUSAL_FINAL_AFTER` old.
    A document with no readable refusal date is retried, never given up on."""
    try:
        since = datetime.fromisoformat(document["refused_since"])
    except (KeyError, TypeError, ValueError):
        return False
    if since.tzinfo is None:
        since = since.replace(tzinfo=now.tzinfo)
    return now - since >= REFUSAL_FINAL_AFTER


def refused_outcome(missing: list, now: datetime) -> dict:
    """The outcome stored for a round given up on: why, and who had no report.
    No points of any kind, so nothing grades or ranks it, and its presence
    keeps `next_round_to_collect` from choosing it again."""
    return {
        "refused": "missing_reports",
        "missing": sorted(missing),
        "fetched_at": now.isoformat(),
    }


def _matchday_name(name: str | None) -> str | None:
    """ "Jornada 6 (aplazada)" → "Jornada 6"; `None` when there is no name."""
    return name.split(" (")[0].strip() if name else None


def matchday_ids(round_id: int, season_rounds: list) -> list[int]:
    """Every round id of the matchday `round_id` belongs to, ascending.

    Biwenger files a postponed match under a new round id named after its
    matchday ("Jornada 6 (aplazada)", twice for J6). A round the season does
    not list, or lists with no name, is its own matchday.
    """
    names = {r.get("id"): _matchday_name(r.get("name")) for r in season_rounds}
    name = names.get(round_id)
    if name is None:
        return [round_id]
    return sorted(rid for rid, n in names.items() if n == name)


def finished_matchdays(season_rounds: list, finished: set) -> set:
    """The ids in `finished` whose whole matchday is finished. A postponed
    game still to play holds back every id of its matchday, so the matchday
    is neither read nor refused before it is complete."""
    return {
        rid
        for rid in finished
        if all(i in finished for i in matchday_ids(rid, season_rounds))
    }


def covering_round(round_id: int, matchday: list, documents: list) -> int | None:
    """Another round of the same matchday whose stored outcome already holds
    it, or `None`. A refused or itself-covered outcome holds nothing."""
    for document in documents or []:
        other = document.get("round_id")
        actual = document.get("actual")
        if other == round_id or other not in matchday or not actual:
            continue
        if actual.get("refused") or actual.get("covered_by"):
            continue
        return other
    return None


def holder_misses(document: dict, round_id: int) -> bool:
    """Whether a holder's outcome was read over a matchday that did not yet
    include `round_id` (an "(aplazada)" id Biwenger added later), so its total
    lacks that game. An outcome that does not record its matchday is taken as
    read over the holder's own round alone."""
    read = (document.get("actual") or {}).get("matchday")
    if not isinstance(read, list):
        read = [document.get("round_id")]
    return round_id not in read


def covered_outcome(covering: int, now: datetime) -> dict:
    """The outcome stored for a round whose matchday another round holds. No
    points, so it is never graded or ranked twice; a projection captured for
    it was never the eleven Biwenger applied."""
    return {"covered_by": covering, "fetched_at": now.isoformat()}


CAPTURED = "captured"
NOT_CAPTURED = "not captured"
PENDING = "pending"
COVERED = "covered"
REFUSED = "refused"

# Set with the projection, before kick-off.
PROJECTION_PARTS = (
    "league_projection",
    "league_jp",
    "team_outlook",
    "oraculo_scales",
    "league_oraculo",
    "oraculo_fixtures",
    "first_read",
)
# Set once the round is read after it finishes.
OUTCOME_PARTS = ("player_points", "league_points", "league_lineups")
LEDGER_PARTS = ("projection", *PROJECTION_PARTS, "outcome", *OUTCOME_PARTS)


def _outcome_state(actual) -> str | None:
    """Why a round holds no outcome, or `None` when it holds one."""
    if not isinstance(actual, dict):
        return PENDING
    if actual.get("covered_by"):
        return COVERED
    if actual.get("refused"):
        return REFUSED
    return None


def coverage(document: dict) -> dict[str, str]:
    """`{part: state}` for every part in `LEDGER_PARTS`, in that order.

    A part the round never captured reads `NOT_CAPTURED`; an outcome part of
    a round not yet collected reads `PENDING`, and of a round whose matchday
    another round holds, or that was refused, `COVERED` or `REFUSED`. An empty
    value (a league where nobody fielded anyone) is captured: the read
    happened. `league_lineups` sits beside `actual`, and is written even when
    the outcome is refused, so it is captured whenever it is there.
    """
    projected = bool(document.get("has_projection"))
    out = {"projection": CAPTURED if projected else NOT_CAPTURED}
    for part in PROJECTION_PARTS:
        out[part] = CAPTURED if projected and part in document else NOT_CAPTURED
    actual = document.get("actual")
    state = _outcome_state(actual)
    out["outcome"] = state or CAPTURED
    for part in OUTCOME_PARTS:
        held = document if part == "league_lineups" else (actual or {})
        if part in held:
            out[part] = CAPTURED
        else:
            out[part] = state or NOT_CAPTURED
    return out


def holds_outcome(document: dict) -> bool:
    """Whether a round stores a real outcome: collected, not covered by a
    sibling round and not refused."""
    actual = document.get("actual")
    if not isinstance(actual, dict) or _outcome_state(actual) is not None:
        return False
    return actual.get("applied_total") is not None


def backfill_targets(documents: list, finished_ids: set) -> list[int]:
    """Finished rounds holding a real outcome but missing `league_lineups` or
    `actual.league_points`, ascending. Every id of a split matchday answers
    the matchday's totals, so only the round holding it is read; a covered
    or refused round, or one not yet collected, is left to the daily run."""
    targets = []
    for document in documents or []:
        round_id = document.get("round_id")
        if round_id not in (finished_ids or set()) or not holds_outcome(document):
            continue
        if "league_lineups" in document and "league_points" in document["actual"]:
            continue
        targets.append(round_id)
    return sorted(targets)


def rounds_without_a_document(
    documents: list, season_rounds: list, finished_ids: set
) -> list[tuple[int, int | None]]:
    """`[(round_id, holder)]` for every finished round with no document,
    ascending: `holder` is the round of the same matchday that stores its
    outcome, or `None` when no round holds that matchday."""
    stored = {d.get("round_id"): d for d in documents or []}
    out = []
    for round_id in sorted(finished_ids or set()):
        if round_id in stored:
            continue
        holder = next(
            (
                rid
                for rid in matchday_ids(round_id, season_rounds)
                if rid in stored and holds_outcome(stored[rid])
            ),
            None,
        )
        out.append((round_id, holder))
    return out


def of_season(documents: list, season: str | None) -> list:
    """The documents of one season; every document when `season` is `None`."""
    if season is None:
        return list(documents or [])
    return [d for d in documents or [] if d.get("season") == season]
