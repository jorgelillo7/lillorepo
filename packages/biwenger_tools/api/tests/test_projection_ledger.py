"""Tests for `logic/projection_ledger.py`.

The whole point of the ledger is the pair of elevens: the mornings the blend
and Jornada Perfecta alone agree teach nothing, the ones where they diverge
are the entire dataset `ORACULO_W` needs before it can be justified with
data instead of a guess. Every assertion below is built around that split.
"""

from datetime import datetime

from core.constants import MADRID_TZ
from packages.biwenger_tools.api.logic import projection_ledger as pl
from packages.biwenger_tools.api.logic.lineup import DEF, FWD, GK, MID
from packages.biwenger_tools.api.logic.projection_ledger import (
    MIN_ROUNDS_FOR_VERDICT,
)
from packages.biwenger_tools.api.player_formatting import SCORE_SF

NOW = datetime(2026, 9, 20, 9, 0, tzinfo=MADRID_TZ)


def _kickoff(day: int, hour: int) -> int:
    return int(datetime(2026, 9, day, hour, tzinfo=MADRID_TZ).timestamp())


def _games(*hours: int, day: int = 20) -> list:
    return [{"status": "preview", "date": _kickoff(day, h)} for h in hours]


# ---------------------------------------------------------------------------
# target_round
# ---------------------------------------------------------------------------


def test_target_round_is_the_current_one_before_its_kickoff():
    """Saturday-morning read, before the round's first match: the pick this
    morning makes lands on the round already showing."""
    round_data = {"id": 4901, "games": _games(21)}  # 21:00 today, NOW is 09:00

    assert pl.target_round(round_data, NOW) == 4901


def test_target_round_is_next_once_the_current_one_has_kicked_off():
    """Under *jornada única* the current round is usually already under way
    by 07:15 (`openspec/project.md`, row 61): the lineup this morning sets
    lands on `next`, not on the round `get_round()` calls current."""
    round_data = {
        "id": 4901,
        "games": [{"status": "finished", "date": _kickoff(17, 21)}],
        "next": {"id": 4904, "games": _games(21)},
    }

    assert pl.target_round(round_data, NOW) == 4904


def test_target_round_is_none_when_neither_kickoff_is_confirmed():
    """No games data for either round: writing would be a guess about
    whether the matchday has started, and the ledger must never write on a
    guess — a stale but true silence beats a snapshot that might overwrite
    a round already under way."""
    round_data = {"id": 4901, "games": [], "next": {"id": 4904, "games": []}}

    assert pl.target_round(round_data, NOW) is None


def test_target_round_is_none_once_both_are_in_the_past():
    round_data = {
        "id": 4901,
        "games": [{"status": "finished", "date": _kickoff(17, 21)}],
        "next": {
            "id": 4904,
            "games": [{"status": "finished", "date": _kickoff(19, 21)}],
        },
    }

    assert pl.target_round(round_data, NOW) is None


def test_target_round_survives_a_malformed_payload():
    assert pl.target_round(None, NOW) is None
    assert pl.target_round("not a dict", NOW) is None
    assert pl.target_round({}, NOW) is None


# ---------------------------------------------------------------------------
# lineup_round
# ---------------------------------------------------------------------------


def _reader(rounds: dict):
    return lambda round_id=None: rounds[round_id]


def test_lineup_round_is_the_target_read_whole_when_it_has_not_started():
    current = {"id": 4901, "games": [], "next": {"id": 4904, "games": _games(21)}}
    whole = {"id": 4904, "name": "Jornada 6", "games": _games(21, 23)}

    assert pl.lineup_round(_reader({None: current, 4904: whole}), NOW) == whole


def test_lineup_round_skips_a_round_continuing_a_matchday_already_begun():
    """Read by id, the round lists games played weeks ago: its eleven froze
    at the first of them, so the eleven set now lands on the round after."""
    current = {
        "id": 4901,
        "games": [{"status": "finished", "date": _kickoff(17, 21)}],
        "next": {"id": 5202, "games": _games(21)},
    }
    continued = {
        "id": 5202,
        "games": [{"status": "finished", "date": _kickoff(1, 21)}, *_games(21)],
        "next": {"id": 4914},
    }
    following = {"id": 4914, "name": "Jornada 16", "games": _games(22, day=25)}
    rounds = {None: current, 5202: continued, 4914: following}

    assert pl.lineup_round(_reader(rounds), NOW) == following


def test_lineup_round_is_none_when_the_round_after_cannot_be_confirmed():
    current = {"id": 4901, "games": [], "next": {"id": 5202, "games": _games(21)}}
    continued = {
        "id": 5202,
        "games": [{"status": "finished", "date": _kickoff(1, 21)}],
        "next": {"id": 4914},
    }
    rounds = {None: current, 5202: continued, 4914: {"id": 4914, "games": []}}

    assert pl.lineup_round(_reader(rounds), NOW) is None


def test_lineup_round_is_none_without_a_target():
    assert pl.lineup_round(_reader({None: {}}), NOW) is None


# ---------------------------------------------------------------------------
# build_snapshot
# ---------------------------------------------------------------------------


def _row(bw_id, jp_sf, custom, position=MID, matched=True):
    return {
        "bw_id": bw_id,
        "name": f"P{bw_id}",
        "position_id": position,
        "alt_positions": [],
        "price": 500_000,
        "jp_player": {
            "status": "ok",
            "nextMatch": {"status": "pending", "playerInLineup": True},
            "predict": [{"type": SCORE_SF, "rate": jp_sf}],
        },
        "oraculo_matched": matched,
        "oraculo_points": custom,
        "oraculo_chance": 90,
        "custom_prediction": custom,
    }


def _squad_where_the_blend_swaps_a_forward():
    """15 rows filling 4-4-2 with three forwards competing for two slots.
    Jornada Perfecta alone ranks them 30 > 31 > 32; the blend inverts the
    bottom two so the eleven it fields is not the one JP alone would pick."""
    return (
        [_row(1, 500, 500, GK)]
        + [_row(10 + i, 400 - i, 400 - i, DEF) for i in range(4)]
        + [_row(20 + i, 300 - i, 300 - i, MID) for i in range(4)]
        + [
            _row(30, 200, 200, FWD),
            _row(31, 190, 40, FWD),
            _row(32, 40, 210, FWD),
        ]
    )


def _squad_where_nothing_moves():
    """Same shape, `custom_prediction` identical to `jp_sf` everywhere — the
    blend had nothing to disagree with."""
    return (
        [_row(1, 500, 500, GK)]
        + [_row(10 + i, 400 - i, 400 - i, DEF) for i in range(4)]
        + [_row(20 + i, 300 - i, 300 - i, MID) for i in range(4)]
        + [_row(30, 200, 200, FWD), _row(31, 190, 190, FWD), _row(32, 40, 40, FWD)]
    )


def test_jp_alone_keeps_the_round_s_own_number_and_drops_only_the_blend():
    """Forward 32's Jornada Perfecta number is for a game months away; the
    round's value (Oráculo's for this week's game, or the stand-in) is not
    the blend, so the "JP alone" eleven keeps it and the two elevens agree."""
    rows = _squad_where_nothing_moves()
    rows[-1]["jp_player"]["predict"][0]["rate"] = 900
    rows[-1]["custom_prediction"] = 40
    rows[-1]["round_value"] = 40
    rows[-1]["round_source"] = "oraculo"

    snapshot = pl.build_snapshot(4921, "Jornada 23", "26-27", rows, NOW)

    assert snapshot["xi_differs"] is False
    assert 32 not in snapshot["jp_only_xi"]["player_ids"]
    forward = next(p for p in snapshot["players"] if p["bw_id"] == 32)
    assert forward["round_source"] == "oraculo"


def test_the_snapshot_reports_two_elevens_that_actually_differ():
    rows = _squad_where_the_blend_swaps_a_forward()

    snapshot = pl.build_snapshot(4901, "Jornada 6", "26-27", rows, NOW)

    blended_ids = set(snapshot["blended_xi"]["player_ids"])
    jp_ids = set(snapshot["jp_only_xi"]["player_ids"])
    assert blended_ids != jp_ids
    assert snapshot["xi_differs"] is True
    assert snapshot["xi_diff"]["only_blended"] and snapshot["xi_diff"]["only_jp"]
    assert set(snapshot["xi_diff"]["only_blended"]) == blended_ids - jp_ids
    assert set(snapshot["xi_diff"]["only_jp"]) == jp_ids - blended_ids


def test_the_snapshot_says_so_when_the_two_elevens_agree():
    rows = _squad_where_nothing_moves()

    snapshot = pl.build_snapshot(4901, "Jornada 6", "26-27", rows, NOW)

    assert snapshot["blended_xi"]["player_ids"] == snapshot["jp_only_xi"]["player_ids"]
    assert snapshot["xi_differs"] is False
    assert snapshot["xi_diff"] == {"only_blended": [], "only_jp": []}


def test_the_snapshot_carries_every_provider_number_per_player():
    rows = _squad_where_nothing_moves()

    snapshot = pl.build_snapshot(4901, "Jornada 6", "26-27", rows, NOW)

    by_id = {p["bw_id"]: p for p in snapshot["players"]}
    assert by_id[30] == {
        "bw_id": 30,
        "name": "P30",
        "position_id": FWD,
        "jp_sf": 200,
        "oraculo_points": 200,
        "oraculo_matched": True,
        "oraculo_chance": 90,
        "oraculo_lists": [],
        "custom_prediction": 200,
        "round_source": None,
        "no_round_game": False,
        "price": 500_000,
        "jp_status": "ok",
        "jp_in_lineup": True,
    }
    assert snapshot["season"] == "26-27"
    assert snapshot["round_id"] == 4901
    assert snapshot["round_name"] == "Jornada 6"
    assert snapshot["has_projection"] is True
    assert snapshot["schema_version"] == pl.SCHEMA_VERSION


def test_the_snapshot_survives_a_squad_with_no_legal_eleven():
    """Not enough matched positions to field anybody — `best_eleven` returns
    `None` for both runs, and the snapshot must say that rather than raise."""
    rows = [_row(1, 500, 500, GK)]

    snapshot = pl.build_snapshot(4901, "Jornada 6", "26-27", rows, NOW)

    assert snapshot["blended_xi"] is None
    assert snapshot["jp_only_xi"] is None
    assert snapshot["xi_differs"] is False


# ---------------------------------------------------------------------------
# xi_real_points
# ---------------------------------------------------------------------------


def test_xi_real_points_sums_and_doubles_the_captain():
    total = pl.xi_real_points([1, 2, 3], captain_id=2, real_points={1: 5, 2: 3, 3: -1})

    assert total == 5 + 3 * 2 + (-1)


def test_xi_real_points_treats_a_player_with_no_data_as_zero():
    """No report reached us for that player that round — he did not play,
    not `-4`: that penalty is Biwenger's for a slot left empty, and every
    slot here is filled."""
    total = pl.xi_real_points([1, 2], captain_id=None, real_points={1: 5})

    assert total == 5


# ---------------------------------------------------------------------------
# extract_applied_lineup
# ---------------------------------------------------------------------------


def test_extract_applied_lineup_finds_the_manager_by_id():
    data = {
        "league": {
            "standings": [
                {
                    "id": 1372802,
                    "points": 46,
                    "lineup": {
                        "type": "4-4-2",
                        "captain": {"id": 30},
                        "players": [1, 10, 11, 12, 13, 20, 21, 22, 23, 30, 31],
                        "reserves": [None, None, None, None],
                    },
                },
                {"id": 9999, "points": 12, "lineup": {}},
            ]
        }
    }

    applied = pl.extract_applied_lineup(data, user_id=1372802)

    assert applied == {
        "formation": "4-4-2",
        "player_ids": [1, 10, 11, 12, 13, 20, 21, 22, 23, 30, 31],
        "captain_id": 30,
        "points": 46,
    }


def test_extract_applied_lineup_drops_null_bench_slots():
    data = {
        "league": {
            "standings": [
                {
                    "id": 1,
                    "points": 0,
                    "lineup": {
                        "type": "4-4-2",
                        "captain": {},
                        "players": [1, None, None],
                        "reserves": [],
                    },
                }
            ]
        }
    }

    applied = pl.extract_applied_lineup(data, user_id=1)

    assert applied["player_ids"] == [1]
    assert applied["captain_id"] is None


def test_extract_applied_lineup_is_none_for_an_unknown_manager():
    data = {"league": {"standings": [{"id": 1, "lineup": {}}]}}

    assert pl.extract_applied_lineup(data, user_id=2) is None


# --- grading: what the stored rounds add up to, and when to say nothing ----


def _graded(round_id, differs, blended, jp_only):
    return {
        "season": "26-27",
        "round_id": round_id,
        "has_projection": True,
        "xi_differs": differs,
        "blended_xi": {"player_ids": [1], "captain_id": None},
        "jp_only_xi": {"player_ids": [2], "captain_id": None},
        "actual": {"blended_total": blended, "jp_only_total": jp_only},
    }


def test_rounds_where_the_elevens_agreed_are_not_evidence():
    """A round both versions would have played identically says nothing about
    the blend. Counting it dilutes the signal towards zero with arithmetic
    rather than with evidence."""
    docs = [
        _graded(1, False, 50, 50),
        _graded(2, False, 61, 61),
        _graded(3, True, 48, 40),
    ]
    summary = pl.grade(docs)
    assert summary["rounds_stored"] == 3
    assert summary["rounds_compared"] == 1
    assert summary["deltas"] == [8]


def test_a_round_with_no_outcome_yet_is_not_counted():
    pending = _graded(4, True, 0, 0)
    del pending["actual"]
    summary = pl.grade([pending])
    assert summary["rounds_compared"] == 0


def test_a_backfilled_round_never_counts():
    """Seeded for the read path, with no projection to compare against."""
    doc = _graded(5, True, 50, 40)
    doc["has_projection"] = False
    assert pl.grade([doc])["rounds_compared"] == 0


def test_too_few_disagreements_refuses_a_verdict():
    """A script that prints a conclusion from three rounds invites a decision
    the data cannot support. The honest output is that it is too early."""
    docs = [_graded(i, True, 50, 40) for i in range(MIN_ROUNDS_FOR_VERDICT - 1)]
    summary = pl.grade(docs)
    assert summary["verdict"] is None
    assert summary["rounds_needed"] == 1


def test_a_verdict_appears_once_there_is_enough_to_read():
    docs = [_graded(i, True, 50, 40) for i in range(MIN_ROUNDS_FOR_VERDICT)]
    summary = pl.grade(docs)
    assert summary["verdict"] is not None
    assert summary["blend_won"] == MIN_ROUNDS_FOR_VERDICT
    assert summary["rounds_needed"] == 0


def _captured(round_id, points):
    """A round as the morning digest stores it: the two elevens projected,
    and an outcome of per-player points with no totals."""
    return {
        "round_id": round_id,
        "has_projection": True,
        "xi_differs": True,
        "blended_xi": {"player_ids": [1, 2, 3], "captain_id": 1},
        "jp_only_xi": {"player_ids": [1, 2, 4], "captain_id": 4},
        "actual": {"applied_total": 0, "player_points": points},
    }


def test_a_round_stored_by_the_daily_capture_is_graded_from_its_player_points():
    """The digest stores per-player points and no totals; grading must score
    both elevens from them, or every automatically captured round is skipped
    and the comparison never counts a single one."""
    doc = _captured(11, {1: 5, 2: 3, 3: 9, 4: 2})
    summary = pl.grade([doc])
    assert summary["rounds_compared"] == 1
    # blend: 5*2 + 3 + 9 = 22; JP alone: 5 + 3 + 2*2 = 12
    assert summary["deltas"] == [10]


def test_a_round_missing_the_points_of_an_eleven_player_is_not_graded():
    """A player whose reports could not be read has no points stored, and
    scoring him as 0 would make up a result."""
    doc = _captured(11, {1: 5, 2: 3, 3: 9})
    assert pl.grade([doc])["rounds_compared"] == 0


# --- the league: every squad's projection against its result ---------------


def _round_league(*entries):
    return {
        "league": {
            "standings": [
                {"id": mid, "name": name, "lineup": {"points": points}}
                for mid, name, points in entries
            ]
        }
    }


def test_the_league_round_is_read_for_every_manager_who_played():
    """What every squad scored comes in the read the outcome already makes;
    a member who fielded nothing has no points and is left out, not zeroed."""
    data = _round_league((1, "A", 90), (2, "B", 63), (3, "Ghost", None))
    assert pl.extract_league_points(data) == [
        {"id": 1, "name": "A", "points": 90},
        {"id": 2, "name": "B", "points": 63},
    ]


def test_a_manager_who_renames_his_team_is_matched_by_id():
    """The name at capture and the name at collection can differ; the id
    stored beside the projection is what joins them."""
    doc = {
        "league_projection": {"Old name": 5200, "B": 5600},
        "league_managers": {"Old name": 1, "B": 2},
        "actual": {
            "league_points": [
                {"id": 1, "name": "New name", "points": 99},
                {"id": 2, "name": "B", "points": 63},
            ]
        },
    }
    ranking = pl.league_ranking(doc)
    assert [row["manager"] for row in ranking] == ["B", "New name"]
    assert ranking[1]["points_rank"] == 1


def test_league_squads_keeps_each_rival_s_players_with_clause_cost_and_lock():
    squads = {
        "Rival": {
            "manager_id": 8,
            "rows": [
                {
                    "bw_id": 30477,
                    "price": 30_000_000,
                    "clause_value": 40_000_000,
                    "clause_invested": 2_000_000,
                    "clause_locked_until": 1_797_000_000,
                    "acq_price": 25_000_000,
                    "acq_date": 1_790_000_000,
                    "name": "not kept",
                }
            ],
        }
    }
    assert pl.league_squads(squads) == {
        "8": [
            {
                "bw_id": 30477,
                "price": 30_000_000,
                "clause": 40_000_000,
                "clause_invested": 2_000_000,
                "clause_locked_until": 1_797_000_000,
                "acq_price": 25_000_000,
                "acq_date": 1_790_000_000,
            }
        ]
    }


def test_each_squads_projected_rank_is_set_against_its_real_rank():
    """The question the ledger could not answer: whether the projection that
    ranks a squad second is the one that finishes it last."""
    doc = {
        "league_projection": {"A": 5200, "B": 5600, "C": 4900},
        "actual": {
            "league_points": [
                {"id": 1, "name": "A", "points": 99},
                {"id": 2, "name": "B", "points": 63},
                {"id": 3, "name": "C", "points": 81},
            ]
        },
    }
    assert pl.league_ranking(doc) == [
        {
            "manager": "B",
            "projected": 5600,
            "projected_rank": 1,
            "points": 63,
            "points_rank": 3,
        },
        {
            "manager": "A",
            "projected": 5200,
            "projected_rank": 2,
            "points": 99,
            "points_rank": 1,
        },
        {
            "manager": "C",
            "projected": 4900,
            "projected_rank": 3,
            "points": 81,
            "points_rank": 2,
        },
    ]


def test_a_round_without_both_halves_has_no_league_ranking():
    assert pl.league_ranking({"league_projection": {"A": 1}}) == []
    assert (
        pl.league_ranking(
            {"actual": {"league_points": [{"id": 1, "name": "A", "points": 9}]}}
        )
        == []
    )


# --- which finished round still needs its outcome --------------------------


def test_the_oldest_round_without_an_outcome_is_next():
    """One per run, oldest first: a backlog drains a round a day instead of
    spending a morning's budget in one spike."""
    docs = [
        {"round_id": 7, "actual": {"applied_total": 3}},
        {"round_id": 9},
        {"round_id": 8},
    ]
    assert pl.next_round_to_collect(docs, {7, 8, 9}) == 8


def test_a_round_biwenger_has_not_finished_is_not_collected():
    """Under *jornada única* a round is not final until every match in it is
    played, so reading it early would store a partial total as if it were the
    result."""
    docs = [{"round_id": 8}]
    assert pl.next_round_to_collect(docs, set()) is None


def test_nothing_to_collect_is_not_an_error():
    assert pl.next_round_to_collect([], {1, 2}) is None
    assert pl.next_round_to_collect([{"round_id": 1, "actual": {}}], {1}) is None


def test_the_snapshot_keeps_the_oraculo_lists_each_player_was_on():
    """25/10: Yuri was on two of Oráculo's lists, projected 321, sat out and
    scored 21. Whether a star should weigh more can only be measured if the
    lists are on the record."""
    rows = _squad_where_nothing_moves()
    rows[0]["oraculo_lists"] = ["capitanes", "defensas"]

    snapshot = pl.build_snapshot(4901, "Jornada 6", "26-27", rows, NOW)

    assert snapshot["players"][0]["oraculo_lists"] == ["capitanes", "defensas"]


def test_league_jp_keeps_every_projected_player_by_string_id():
    """Jornada Perfecta's number for the whole competition, keyed for
    Firestore: map keys must be strings."""
    rows = [_row(7, 442, 400, DEF), _row(9, 350, 350, GK)]
    assert pl.league_jp(rows) == {"7": 442, "9": 350}


def test_league_jp_leaves_out_a_player_jp_does_not_project():
    """No projection is not a projection of zero."""
    rows = [_row(7, 442, 400, DEF), {**_row(8, 0, 0, DEF), "jp_player": None}]
    assert pl.league_jp(rows) == {"7": 442}


# --- a round that can never be collected stops being retried ----------------


def _pending(captured_at: str) -> dict:
    return {"round_id": 5176, "captured_at": captured_at}


def test_a_refusal_is_final_once_it_has_stood_a_week():
    """Round 5176 holds one postponed match; ten of the eleven fielded
    played their matchday under another round id, so their reports are never
    filed under this one. Retried every morning, it re-read ~20 players a
    day from the window shared with the phone app, for weeks."""
    old = {
        "round_id": 5176,
        "refused_since": datetime(2026, 9, 12, 9, 0, tzinfo=MADRID_TZ).isoformat(),
    }
    assert pl.refusal_is_final(old, NOW) is True


def test_a_recent_refusal_is_retried():
    """A report Biwenger has not filed yet arrives a day or two late."""
    recent = {
        "round_id": 5176,
        "refused_since": datetime(2026, 9, 17, 9, 0, tzinfo=MADRID_TZ).isoformat(),
    }
    assert pl.refusal_is_final(recent, NOW) is False


def test_a_matchday_captured_long_ago_is_not_refused_on_its_first_missing_report():
    """A split matchday finishes weeks after its capture (J8, captured in
    October, its last game on 10 December): the week starts at the first
    refusal, not at the capture."""
    old_capture = _pending(datetime(2026, 9, 12, 9, 0, tzinfo=MADRID_TZ).isoformat())
    assert pl.refusal_is_final(old_capture, NOW) is False


def test_a_round_with_no_refusal_date_is_retried():
    assert pl.refusal_is_final({"round_id": 1}, NOW) is False
    assert (
        pl.refusal_is_final({"round_id": 1, "refused_since": "nonsense"}, NOW) is False
    )


def test_a_refused_outcome_names_who_was_missing_and_scores_nobody():
    """No points at all: storing the eleven as zeros is the exact lie the
    refusal exists to prevent."""
    outcome = pl.refused_outcome([9, 3], NOW)
    assert outcome == {
        "refused": "missing_reports",
        "missing": [3, 9],
        "fetched_at": NOW.isoformat(),
    }


def test_a_refused_round_is_not_collected_again():
    docs = [{"round_id": 5176, "actual": pl.refused_outcome([1], NOW)}]
    assert pl.next_round_to_collect(docs, {5176}) is None


def test_a_refused_round_is_neither_graded_nor_ranked():
    doc = {
        **_captured(11, {}),
        "league_projection": {"A": 5200},
        "actual": pl.refused_outcome([1], NOW),
    }
    assert pl.outcome_totals(doc) is None
    assert pl.grade([doc])["rounds_compared"] == 0
    assert pl.league_ranking(doc) == []


# --- a matchday and its postponed games are one matchday --------------------

_SEASON_ROUNDS = [
    {"id": 4903, "name": "Jornada 5"},
    {"id": 4904, "name": "Jornada 6"},
    {"id": 5125, "name": "Jornada 6 (aplazada)"},
    {"id": 4905, "name": "Jornada 7"},
    {"id": 5176, "name": "Jornada 6 (aplazada)"},
]


def test_a_postponed_round_belongs_to_its_matchday():
    """Biwenger's real shape: J6 split three ways, two of them named alike."""
    assert pl.matchday_ids(5176, _SEASON_ROUNDS) == [4904, 5125, 5176]
    assert pl.matchday_ids(4905, _SEASON_ROUNDS) == [4905]


def test_a_round_the_season_does_not_list_is_its_own_matchday():
    assert pl.matchday_ids(9999, _SEASON_ROUNDS) == [9999]
    assert pl.matchday_ids(4904, [{"id": 4904}]) == [4904]


def test_a_matchday_is_finished_only_when_every_part_is():
    """A postponed game replayed weeks later must not let the matchday be
    read — or refused — before it is played."""
    finished = {4904, 5125, 4905}
    assert pl.finished_matchdays(_SEASON_ROUNDS, finished) == {4905}
    assert pl.finished_matchdays(_SEASON_ROUNDS, finished | {5176}) == {
        4904,
        5125,
        4905,
        5176,
    }


# ---------------------------------------------------------------------------
# league_oraculo
# ---------------------------------------------------------------------------


def _page_index(*entries):
    from packages.biwenger_tools.api.logic.rows import build_oraculo_index

    return build_oraculo_index(list(entries))


def test_league_oraculo_keeps_the_page_points_chance_and_fixture_day():
    index = _page_index(
        {
            "playerName": "Punta",
            "slug": "punta-2",
            "predictedPoints": 4.2,
            "allPoints": 5.1,
            "chance": 70,
            "fixtureDate": "2026-09-18T18:00:00+00:00",
        }
    )
    players = {7: {"id": 7, "name": "Punta"}}

    assert pl.league_oraculo(players, index) == {
        "7": {"page": 4.2, "all": 5.1, "chance": 70, "date": "2026-09-18"}
    }


def test_league_oraculo_leaves_out_a_player_the_page_does_not_carry():
    index = _page_index({"playerName": "Punta", "slug": "punta-2", "chance": 70})
    players = {7: {"id": 7, "name": "Punta"}, 9: {"id": 9, "name": "Nadie"}}

    assert pl.league_oraculo(players, index) == {
        "7": {"page": None, "all": None, "chance": 70, "date": None}
    }


def test_hours_to_kickoff_reads_the_target_round_current_or_next():
    now = datetime(2026, 9, 18, 9, 0, tzinfo=MADRID_TZ)
    kickoff = datetime(2026, 9, 18, 21, 0, tzinfo=MADRID_TZ).timestamp()
    later = datetime(2026, 9, 25, 21, 0, tzinfo=MADRID_TZ).timestamp()
    round_data = {
        "id": 1,
        "games": [{"date": kickoff}],
        "next": {"id": 2, "games": [{"date": later}]},
    }

    assert pl.hours_to_kickoff(round_data, 1, now) == 12.0
    assert pl.hours_to_kickoff(round_data, 2, now) == 180.0
    assert pl.hours_to_kickoff({"id": 1}, 1, now) is None


def test_an_oraculo_read_says_when_and_how_much_was_filled_in():
    now = datetime(2026, 9, 18, 9, 0, tzinfo=MADRID_TZ)
    league = {
        "7": {"page": 4.2, "all": 5.0, "chance": 70},
        "9": {"page": None, "all": None, "chance": 50},
    }

    assert pl.oraculo_read(league, now, 12.0) == {
        "at": now.isoformat(),
        "hours_to_kickoff": 12.0,
        "players": 2,
        "with_page_points": 1,
        "with_all_points": 1,
        "with_chance": 2,
    }


def test_the_first_read_of_a_round_is_kept_whole_and_later_ones_as_a_line():
    read = {"at": "t1", "hours_to_kickoff": 80.0}
    first = {"league_oraculo": {"7": {"page": 4.2}}, "league_jp": {"7": 400}}
    pl.carry_reads(first, None, read)
    assert first["first_read"] == {
        **read,
        "league_oraculo": {"7": {"page": 4.2}},
        "league_jp": {"7": 400},
    }
    assert first["oraculo_reads"] == [read]

    later = {"league_oraculo": {"7": {"page": 5.0}}, "league_jp": {"7": 420}}
    pl.carry_reads(later, first, {"at": "t2", "hours_to_kickoff": 0.5})
    assert later["first_read"] == first["first_read"]
    assert [r["at"] for r in later["oraculo_reads"]] == ["t1", "t2"]


def test_only_the_newest_reads_are_kept():
    previous = {"oraculo_reads": [{"at": n} for n in range(pl.MAX_READS_KEPT)]}
    snapshot = {}
    pl.carry_reads(snapshot, previous, {"at": "new"})
    assert len(snapshot["oraculo_reads"]) == pl.MAX_READS_KEPT
    assert snapshot["oraculo_reads"][-1] == {"at": "new"}


def test_oraculo_fixtures_keeps_odds_score_and_top_players():
    fixtures = [
        {
            "fixtureId": 9,
            "fixtureDate": "2026-09-18T18:00:00+00:00",
            "homeTeamName": "Local",
            "awayTeamName": "Visitante",
            "homeWinPct": 44,
            "drawPct": 28,
            "awayWinPct": 28,
            "predictedHome": 2,
            "predictedAway": 0,
            "homeTopPlayers": [
                {"slug": "punta-2", "predictedPoints": 5.6, "chance": 80, "x": 1}
            ],
        }
    ]

    assert pl.oraculo_fixtures(fixtures) == [
        {
            "fixture_id": 9,
            "date": "2026-09-18",
            "home": "Local",
            "away": "Visitante",
            "home_win": 44,
            "draw": 28,
            "away_win": 28,
            "predicted_home": 2,
            "predicted_away": 0,
            "home_top": [{"slug": "punta-2", "points": 5.6, "chance": 80}],
            "away_top": [],
        }
    ]
    assert pl.oraculo_fixtures(None) == []


# ---------------------------------------------------------------------------
# oraculo_scales
# ---------------------------------------------------------------------------


def test_oraculo_scales_pairs_the_page_and_the_api_for_one_fixture():
    """Oráculo publishes a player's points twice, on the predictions page and
    in its API, and they disagree by more than a constant. Both are kept for
    every player carried by both, so the one that tracks Biwenger's points
    can be found once rounds are graded."""
    page = [
        {
            "playerId": 1,
            "slug": "fortuno-1",
            "fixtureId": 9,
            "predictedPoints": 4.91,
            "chance": 80,
        },
        {
            "playerId": 2,
            "slug": "solo-page-2",
            "fixtureId": 9,
            "predictedPoints": 3.0,
            "chance": 90,
        },
    ]
    picks = {
        "porteros": [
            {
                "playerId": 1,
                "slug": "fortuno-1",
                "fixtureId": 9,
                "predictedPoints": 8.21,
                "chance": 80,
            }
        ],
        "capitanes": [
            {
                "playerId": 1,
                "slug": "fortuno-1",
                "fixtureId": 9,
                "predictedPoints": 8.21,
                "chance": 80,
            }
        ],
    }

    assert pl.oraculo_scales(page, picks) == {
        "fortuno-1": {"page": 4.91, "api": 8.21, "chance": 80}
    }


def test_oraculo_scales_ignores_a_pick_for_another_fixture():
    page = [{"playerId": 1, "slug": "a-1", "fixtureId": 9, "predictedPoints": 4.0}]
    picks = {
        "porteros": [
            {"playerId": 1, "slug": "a-1", "fixtureId": 8, "predictedPoints": 7.0}
        ]
    }

    assert pl.oraculo_scales(page, picks) == {}


def test_league_lineups_keep_every_manager_and_the_raw_lineup():
    import json

    data = {
        "league": {
            "standings": [
                {
                    "id": 1,
                    "name": "A",
                    "position": 2,
                    "lineup": {
                        "type": "3-4-3",
                        "players": [5, None, 6],
                        "captain": {"id": 6},
                        "points": 50,
                        "date": 1_790_000_000,
                    },
                },
                {"id": 2, "name": "B"},
            ]
        }
    }
    lineups = pl.extract_league_lineups(data)
    assert lineups[0] == {
        "id": 1,
        "name": "A",
        "position": 2,
        "season_points": None,
        "formation": "3-4-3",
        "player_ids": [5, 6],
        "reserves": [],
        "captain_id": 6,
        "points": 50,
        "round_position": None,
        "saved_at": 1_790_000_000,
        "lineup": json.dumps(data["league"]["standings"][0]["lineup"], sort_keys=True),
    }
    assert lineups[1]["formation"] is None and lineups[1]["player_ids"] == []


def test_league_lineups_keep_the_bench_by_line_and_both_scores():
    """`reserves` keeps its empty slots: its index is the line (keeper,
    defender, midfielder, forward) the reserve covers. The standing's
    `points` is the season total; the lineup's is the round's."""
    data = {
        "league": {
            "standings": [
                {
                    "id": 1,
                    "name": "A",
                    "points": 1025,
                    "position": 1,
                    "lineup": {
                        "points": 61,
                        "position": 7,
                        "players": [5],
                        "reserves": [None, 8, 9, 10],
                    },
                }
            ]
        }
    }

    lineup = pl.extract_league_lineups(data)[0]

    assert lineup["reserves"] == [None, 8, 9, 10]
    assert lineup["points"] == 61 and lineup["round_position"] == 7
    assert lineup["season_points"] == 1025 and lineup["position"] == 1


# ---------------------------------------------------------------------------
# coverage
# ---------------------------------------------------------------------------


def _collected(**extra) -> dict:
    return {
        "round_id": 4912,
        "has_projection": True,
        "players": [],
        "league_jp": {},
        "actual": {"applied_total": 50, "player_points": {}, "league_points": []},
        **extra,
    }


def test_a_part_a_round_never_captured_reads_not_captured():
    coverage = pl.coverage(_collected())

    assert coverage["projection"] == pl.CAPTURED
    assert coverage["league_jp"] == pl.CAPTURED
    assert coverage["league_oraculo"] == pl.NOT_CAPTURED
    assert coverage["outcome"] == pl.CAPTURED
    assert coverage["league_points"] == pl.CAPTURED
    assert coverage["league_lineups"] == pl.NOT_CAPTURED
    assert list(coverage) == list(pl.LEDGER_PARTS)


def test_a_round_backfilled_without_a_projection_says_so_for_every_projection_part():
    coverage = pl.coverage({"has_projection": False, "actual": {"applied_total": 1}})

    assert coverage["projection"] == pl.NOT_CAPTURED
    assert coverage["league_projection"] == pl.NOT_CAPTURED
    assert coverage["outcome"] == pl.CAPTURED


def test_an_empty_lineup_list_is_captured_not_missing():
    """A league where nobody fielded anything is still a read that happened."""
    assert pl.coverage(_collected(league_lineups=[]))["league_lineups"] == pl.CAPTURED


def test_the_outcome_parts_of_a_round_not_yet_collected_are_pending():
    coverage = pl.coverage({"has_projection": True, "players": []})

    assert coverage["outcome"] == pl.PENDING
    assert coverage["player_points"] == pl.PENDING
    assert coverage["league_lineups"] == pl.PENDING


def test_a_covered_or_refused_round_names_why_it_holds_no_outcome():
    covered = pl.coverage({"actual": {"covered_by": 5125}})
    refused = pl.coverage({"actual": {"refused": "missing_reports"}})

    assert covered["outcome"] == covered["league_lineups"] == pl.COVERED
    assert refused["outcome"] == refused["league_points"] == pl.REFUSED


def test_lineups_stored_beside_a_refused_outcome_still_count():
    """The lineups are written even when the outcome is refused."""
    refused = pl.coverage({"actual": {"refused": "x"}, "league_lineups": [{}]})

    assert refused["league_lineups"] == pl.CAPTURED


# ---------------------------------------------------------------------------
# backfill_targets / rounds_without_a_document
# ---------------------------------------------------------------------------


def test_only_rounds_holding_a_real_outcome_and_missing_a_league_part_are_backfilled():
    documents = [
        _collected(round_id=4900),
        _collected(round_id=4912, league_lineups=[{}]),
        {"round_id": 4937, "actual": {"covered_by": 4899}},
        {"round_id": 4950, "actual": {"refused": "missing_reports"}},
        {"round_id": 4913, "has_projection": True},
        _collected(round_id=4911, league_lineups=[{}], actual={"applied_total": 3}),
        _collected(round_id=4921),
    ]

    targets = pl.backfill_targets(documents, {4900, 4912, 4937, 4950, 4911})

    assert targets == [4900, 4911]


def test_a_finished_round_with_no_document_is_named_with_its_matchday_holder():
    season = [
        {"id": 4904, "name": "Jornada 6"},
        {"id": 5125, "name": "Jornada 6 (aplazada)"},
        {"id": 4905, "name": "Jornada 7"},
        {"id": 4906, "name": "Jornada 8"},
    ]
    documents = [{"round_id": 5125, "actual": {"applied_total": 46}}]

    missing = pl.rounds_without_a_document(
        documents, season, {4904, 5125, 4905, 4906} - {4906}
    )

    assert missing == [(4904, 5125), (4905, None)]


def test_a_season_reads_only_its_own_rounds():
    """Grading mixes nothing across seasons: the dials may have changed."""
    documents = [
        {"season": "26-27", "round_id": 4912},
        {"season": "27-28", "round_id": 6001},
        {"round_id": 4899},
    ]

    assert [d["round_id"] for d in pl.of_season(documents, "27-28")] == [6001]
    assert pl.of_season(documents, None) == documents
