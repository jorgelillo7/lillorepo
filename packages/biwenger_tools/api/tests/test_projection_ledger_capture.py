"""Tests for `projection_ledger_capture._outcome_for`: what a finished round
stores."""

from unittest.mock import MagicMock, patch

import pytest

from packages.biwenger_tools.api.logic import projection_ledger_capture as cap


def _ctx(squad_points):
    ctx = MagicMock()
    ctx.biwenger.user_id = 7
    ctx.biwenger.get_round_league.return_value = {
        "league": {
            "standings": [
                {
                    "id": 7,
                    "name": "Me",
                    "points": 10,
                    "lineup": {
                        "type": "4-4-2",
                        "points": 10,
                        "players": [1],
                        "captain": {"id": 1},
                    },
                },
                {"id": 8, "name": "Rival", "points": 40, "lineup": {"points": 30}},
            ]
        }
    }
    ctx.biwenger_players = {pid: {"slug": f"p{pid}"} for pid in squad_points}
    ctx.biwenger.get_player_reports.side_effect = lambda slug: {
        "reports": [{"pts": squad_points[int(slug[1:])]}],
        "position": 2,
    }
    return ctx


def test_a_finished_round_scores_the_whole_squad_not_only_the_eleven():
    """Yuri's 21 from the bench went unrecorded: the ledger only scored the
    eleven fielded, so it could never learn from who was left out."""
    ctx = _ctx({1: 5, 2: 21})
    with (
        patch.object(cap, "reports_for_rounds", lambda reports, ids: reports),
        patch.object(
            cap, "personalizado", lambda m, pos: {"points": m[0]["pts"] if m else 0}
        ),
        patch.object(cap.time, "sleep", lambda s: None),
    ):
        outcome, missing = cap._outcome_for(ctx, 4910, squad_ids=[1, 2])

    assert missing == []

    assert outcome["player_points"] == {1: 5, 2: 21}
    assert outcome["applied_total"] == 10  # the eleven's score, captain doubled
    assert outcome["league_points"] == [
        {"id": 7, "name": "Me", "points": 10},
        {"id": 8, "name": "Rival", "points": 30},
    ]


def test_the_outcome_keeps_each_players_minutes():
    """A bench player's zero says nothing without his minutes: did not play,
    or played and scored nothing."""
    ctx = _ctx({1: 5, 2: 0})
    minutes = {5: 90, 0: 0}
    with (
        patch.object(cap, "reports_for_rounds", lambda reports, ids: reports),
        patch.object(
            cap,
            "personalizado",
            lambda m, pos: {"points": m[0]["pts"], "minutes": minutes[m[0]["pts"]]},
        ),
        patch.object(cap.time, "sleep", lambda s: None),
    ):
        outcome, _ = cap._outcome_for(ctx, 4910, squad_ids=[1, 2])

    assert outcome["player_minutes"] == {1: 90, 2: 0}


def _capture_ctx():
    ctx = MagicMock()
    ctx.biwenger.get_round.return_value = {"id": 4910}
    ctx.biwenger.get_manager_squad.return_value = []
    return ctx


def _round_4910(get_round, now):
    """`lineup_round` landing on 4910, named as the stubbed read names it."""
    read = get_round()
    return {"id": 4910, "name": read.get("name") if isinstance(read, dict) else None}


def _capture(
    ctx,
    league,
    rows=lambda *a, **k: [],
    outlook=lambda: [],
    scales=None,
    everyone=None,
    picks=None,
    previous=None,
):
    written = []
    with (
        patch.object(cap.oraculo, "fetch_team_outlook", outlook),
        patch.object(cap.oraculo, "fetch_picks", picks or (lambda: {})),
        patch.object(cap, "_oraculo_scales", scales or (lambda: {})),
        patch.object(cap, "_league_oraculo", everyone or (lambda players: {})),
        patch.object(
            cap.projection_ledger,
            "lineup_round",
            _round_4910,
        ),
        patch.object(cap, "build_squad_rows", rows),
        patch.object(
            cap.projection_ledger,
            "build_snapshot",
            lambda rid, name, season, rows, now: {"round_id": rid, "xi_differs": False},
        ),
        patch.object(cap.projection_ledger_store, "write", written.append),
        patch.object(cap.projection_ledger_store, "read", lambda season, rid: previous),
        patch.object(cap.league_compare, "collect_cached", league),
    ):
        result = cap.capture(ctx)
    return result, written


def test_the_snapshot_carries_every_squads_projected_eleven():
    """Ranking the league by projection and by result needs every squad's
    projection from the same morning as ours."""

    def league(ctx):
        return {
            "Me": {"eleven": 5088, "manager_id": 7},
            "Rival": {"eleven": 4700, "manager_id": 8},
        }

    result, written = _capture(_capture_ctx(), league)
    assert result["written"] is True
    assert written[0]["league_projection"] == {"Me": 5088, "Rival": 4700}
    assert written[0]["league_managers"] == {"Me": 7, "Rival": 8}


def test_every_squad_read_for_the_projection_is_kept_for_the_day():
    """The capture already reads every squad with its clauses; keeping them
    costs no request, and a rival's squad on a past day cannot be read later."""
    squads = {"Rival": {"manager_id": 8, "rows": [{"bw_id": 1, "clause_value": 5}]}}
    stored = []
    with (
        patch.object(cap.league_compare, "cached_squads", lambda: squads),
        patch.object(
            cap.daily_record,
            "write_squads",
            lambda today, kept: stored.append((today, kept)),
        ),
    ):
        _capture(_capture_ctx(), lambda ctx: {"Rival": {"eleven": 1, "manager_id": 8}})
    ((_, kept),) = stored
    assert kept["8"][0]["bw_id"] == 1 and kept["8"][0]["clause"] == 5


def test_a_failed_league_read_still_writes_our_own_projection():
    """The league is the extra; our own projection is the record. A rate limit
    on eight squad reads must not cost it."""

    def broken(ctx):
        raise RuntimeError("429")

    result, written = _capture(_capture_ctx(), broken)
    assert result["written"] is True
    assert "league_projection" not in written[0]


def _jp_row(bw_id, rate):
    return {"bw_id": bw_id, "jp_player": {"predict": [{"type": 2, "rate": rate}]}}


def test_the_snapshot_carries_jornada_perfectas_number_for_every_player():
    """Whether a fixture moves the projection can only be measured on the
    whole competition: our own squad meets Barcelona a few times a season."""
    ctx = _capture_ctx()
    ctx.biwenger_players = {7: {"id": 7}, 9: {"id": 9}}

    def rows(squad, *a, **k):
        return [_jp_row(p["id"], 400 + p["id"]) for p in squad]

    _, written = _capture(ctx, lambda ctx: {}, rows)
    assert written[0]["league_jp"] == {"7": 407, "9": 409}


def test_a_failed_league_jp_read_still_writes_our_own_projection():
    ctx = _capture_ctx()
    ctx.biwenger_players = {7: {"id": 7}}

    def rows(squad, *a, **k):
        if squad:
            raise RuntimeError("matching blew up")
        return []

    result, written = _capture(ctx, lambda ctx: {}, rows)
    assert result["written"] is True
    assert "league_jp" not in written[0]


def _outlook(matchday, team="Real Madrid"):
    return {"team": team, "matchday": matchday, "win": 0.7, "clean_sheet": 0.46}


def test_the_snapshot_carries_each_teams_outlook_for_its_round():
    """Win and clean-sheet chances from the morning of the projection, kept for
    the round it lands on, so a captain chosen on them can be graded later."""
    ctx = _capture_ctx()
    ctx.biwenger.get_round.return_value = {"id": 4910, "name": "Jornada 13"}
    rows = [_outlook(13), _outlook(14), _outlook(13, "Celta de Vigo")]

    _, written = _capture(ctx, lambda ctx: {}, outlook=lambda: rows)

    assert written[0]["team_outlook"] == [rows[0], rows[2]]


def test_a_postponed_round_keeps_its_matchday_s_outlook_and_none_is_left_out():
    """ "Jornada 8 (aplazada)" is matchday 8; a round with no outlook rows has
    the key left out, so the coverage does not read it as captured."""
    ctx = _capture_ctx()
    ctx.biwenger.get_round.return_value = {"id": 4910, "name": "Jornada 8 (aplazada)"}
    rows = [_outlook(8), _outlook(9)]

    _, written = _capture(ctx, lambda ctx: {}, outlook=lambda: rows)
    assert written[0]["team_outlook"] == [rows[0]]

    _, written = _capture(ctx, lambda ctx: {}, outlook=lambda: [_outlook(9)])
    assert "team_outlook" not in written[0]


def test_a_failed_outlook_read_still_writes_our_own_projection():
    ctx = _capture_ctx()
    ctx.biwenger.get_round.return_value = {"id": 4910, "name": "Jornada 13"}

    def broken():
        raise RuntimeError("page changed")

    result, written = _capture(ctx, lambda ctx: {}, outlook=broken)

    assert result["written"] is True
    assert "team_outlook" not in written[0]


def test_the_snapshot_carries_both_oraculo_scales():
    scales = {"fortuno-1": {"page": 4.91, "api": 8.21, "chance": 80}}

    _, written = _capture(_capture_ctx(), lambda ctx: {}, scales=lambda: scales)

    assert written[0]["oraculo_scales"] == scales


def test_a_failed_oraculo_scales_read_still_writes_our_own_projection():
    def broken():
        raise RuntimeError("page changed")

    result, written = _capture(_capture_ctx(), lambda ctx: {}, scales=broken)

    assert result["written"] is True
    assert "oraculo_scales" not in written[0]


def test_the_snapshot_carries_oraculo_for_every_player():
    everyone = {"7": {"page": 4.2, "chance": 70, "date": "2026-09-18"}}

    _, written = _capture(
        _capture_ctx(), lambda ctx: {}, everyone=lambda players: everyone
    )

    assert written[0]["league_oraculo"] == everyone


def test_each_capture_adds_its_read_and_keeps_the_rounds_first():
    everyone = {"7": {"page": 4.2, "all": 5.0, "chance": 70, "date": "2026-09-18"}}
    first = {"at": "early", "league_oraculo": {"7": {"page": 1.0}}}
    previous = {"oraculo_reads": [{"at": "early"}], "first_read": first}

    _, written = _capture(
        _capture_ctx(),
        lambda ctx: {},
        everyone=lambda players: everyone,
        previous=previous,
    )

    reads = written[0]["oraculo_reads"]
    assert [read["at"] for read in reads][0] == "early" and len(reads) == 2
    assert reads[-1]["players"] == 1 and reads[-1]["with_all_points"] == 1
    assert written[0]["first_read"] == first


def test_a_failed_league_oraculo_read_still_writes_our_own_projection():
    def broken(players):
        raise RuntimeError("page changed")

    result, written = _capture(_capture_ctx(), lambda ctx: {}, everyone=broken)

    assert result["written"] is True
    assert "league_oraculo" not in written[0]
    assert "first_read" not in written[0]


def test_a_failed_oraculo_read_keeps_the_rounds_earlier_reads():
    """The write replaces the document: a failure at the last capture before
    kick-off must not erase what the week's earlier captures stored."""

    def broken(players):
        raise RuntimeError("page changed")

    first = {"at": "early", "league_oraculo": {"7": {"page": 1.0}}}
    previous = {"oraculo_reads": [{"at": "early"}], "first_read": first}

    _, written = _capture(
        _capture_ctx(), lambda ctx: {}, everyone=broken, previous=previous
    )

    assert written[0]["first_read"] == first
    assert [read["at"] for read in written[0]["oraculo_reads"]][0] == "early"
    assert written[0]["oraculo_reads"][-1]["players"] == 0


def test_the_snapshot_carries_the_fixtures_odds_and_top_players():
    picks = {"fixtures": [{"fixtureId": 9, "homeWinPct": 44}]}

    _, written = _capture(_capture_ctx(), lambda ctx: {}, picks=lambda: picks)

    assert written[0]["oraculo_fixtures"][0]["fixture_id"] == 9
    assert written[0]["oraculo_fixtures"][0]["home_win"] == 44


def test_a_failed_fixtures_read_still_writes_our_own_projection():
    def broken():
        raise RuntimeError("down")

    result, written = _capture(_capture_ctx(), lambda ctx: {}, picks=broken)

    assert result["written"] is True
    assert "oraculo_fixtures" not in written[0]


def _collect(document, outcome, missing):
    ctx = MagicMock()
    ctx.biwenger.get_round.return_value = {
        "season": {"rounds": [{"id": 5176, "status": "finished"}]}
    }
    written = []
    started = []
    with (
        patch.object(cap.projection_ledger_store, "list_all", lambda: [document]),
        patch.object(
            cap.projection_ledger_store,
            "write_refused_since",
            lambda season, rid, at: started.append((rid, at)),
        ),
        patch.object(
            cap, "_outcome_for", lambda ctx, rid, ids, **k: (outcome, missing)
        ),
        patch.object(
            cap.projection_ledger_store,
            "write_actual",
            lambda season, rid, actual: written.append((rid, actual)),
        ),
    ):
        result = cap.collect(ctx)
    _collect.started = started
    return result, written


def test_a_round_refused_for_a_week_is_marked_and_never_read_again():
    """The refusal is right — no report must not become a zero — but retried
    forever it spends the player budget every morning for nothing."""
    document = {
        "round_id": 5176,
        "season": "26-27",
        "captured_at": "2026-10-21T09:00",
        "refused_since": "2026-10-25T09:00",
    }
    result, written = _collect(document, None, [2600, 947])

    assert result["refused"] == 5176
    assert written[0][0] == 5176
    assert written[0][1]["refused"] == "missing_reports"
    assert written[0][1]["missing"] == [947, 2600]
    assert "player_points" not in written[0][1]


def test_a_fresh_refusal_writes_nothing_and_is_retried_tomorrow():
    document = {
        "round_id": 5176,
        "season": "26-27",
        "captured_at": "2026-10-21T09:00",
        "refused_since": "2099-01-01T09:00",
    }
    result, written = _collect(document, None, [947])

    assert result == {"skipped": "incomplete", "round_id": 5176}
    assert written == []
    assert _collect.started == []


def test_the_first_refusal_starts_the_week_however_old_the_capture():
    """J8 was captured in October and its last game is on 10 December: one
    report a day late must not refuse the matchday for good."""
    document = {"round_id": 5176, "season": "26-27", "captured_at": "2026-10-21T09:00"}
    result, written = _collect(document, None, [947])

    assert result == {"skipped": "incomplete", "round_id": 5176}
    assert written == []
    assert [rid for rid, _ in _collect.started] == [5176]


def test_a_player_gone_from_the_catalogue_is_read_by_the_slug_stored_at_capture():
    """A fielded player sold abroad leaves the catalogue before his round is
    collected; without his slug the whole round would be refused."""
    ctx = _ctx({})
    ctx.biwenger_players = {}
    ctx.biwenger.get_player_reports.side_effect = lambda slug: {
        "position": 2,
        "reports": [
            {
                "match": {"round": {"id": 5125}},
                "rawStats": {"minutesPlayed": 90, "score2": 4},
            }
        ],
    }
    with patch.object(cap.time, "sleep", lambda s: None):
        outcome, missing = cap._outcome_for(
            ctx, 5125, [], matchday=[5125], slugs={1: "gone-abroad"}
        )

    assert missing == []
    ctx.biwenger.get_player_reports.assert_called_once_with("gone-abroad")


def test_the_capture_keeps_each_player_s_biwenger_slug():
    ctx = _capture_ctx()
    ctx.biwenger_players = {7: {"slug": "seven"}}

    def rows(*a, **k):
        return [{"bw_id": 7}]

    with patch.object(
        cap.projection_ledger,
        "build_snapshot",
        lambda rid, name, season, rows, now: {"players": [{"bw_id": 7}]},
    ):
        written = []
        with (
            patch.object(cap.oraculo, "fetch_team_outlook", lambda: []),
            patch.object(cap.oraculo, "fetch_picks", lambda: {}),
            patch.object(cap, "_oraculo_scales", lambda: {}),
            patch.object(cap, "_league_oraculo", lambda players: {}),
            patch.object(
                cap.projection_ledger,
                "lineup_round",
                _round_4910,
            ),
            patch.object(cap, "build_squad_rows", rows),
            patch.object(cap.projection_ledger_store, "write", written.append),
            patch.object(cap.projection_ledger_store, "read", lambda s, r: None),
            patch.object(cap.league_compare, "collect_cached", lambda ctx: {}),
        ):
            cap.capture(ctx)
    assert written[0]["players"] == [{"bw_id": 7, "slug": "seven"}]


def test_a_player_whose_game_was_postponed_is_scored_from_the_sibling_round():
    """His report is filed under the postponed round's id. Read from the
    matchday, not from one id, he scores what he scored, never zero."""
    ctx = _ctx({})
    ctx.biwenger_players = {1: {"slug": "p1"}}
    ctx.biwenger.get_player_reports.side_effect = lambda slug: {
        "position": 2,
        "reports": [
            {
                "match": {"round": {"id": 5176}},
                "rawStats": {"minutesPlayed": 72, "score2": 6},
            }
        ],
    }
    with patch.object(cap.time, "sleep", lambda s: None):
        outcome, missing = cap._outcome_for(ctx, 5125, [], matchday=[5125, 5176])

    assert missing == []
    assert outcome["player_points"][1] > 0


def _collect_matchday(documents, season_rounds, outcome=({"applied_total": 1}, [])):
    ctx = MagicMock()
    ctx.biwenger.get_round.return_value = {"season": {"rounds": season_rounds}}
    written, outcome_calls = [], []
    with (
        patch.object(cap.projection_ledger_store, "list_all", lambda: documents),
        patch.object(
            cap,
            "_outcome_for",
            lambda *a, **k: outcome_calls.append((a, k)) or outcome,
        ),
        patch.object(
            cap.projection_ledger_store,
            "write_actual",
            lambda season, rid, actual: written.append((rid, actual)),
        ),
        patch.object(
            cap.projection_ledger_store,
            "write_refused_since",
            lambda season, rid, at: written.append((rid, "refused_since")),
        ),
    ):
        result = cap.collect(ctx)
    return result, written, outcome_calls


@pytest.mark.parametrize(
    ("refused_since", "result", "written"),
    [
        (None, {"skipped": "incomplete", "round_id": 4899}, [5001]),
        ("2026-01-01T09:00+01:00", {"covered": 5001, "by": 4899}, [5001]),
    ],
)
def test_a_holder_that_cannot_be_read_again_blocks_the_ledger_for_a_week_at_most(
    refused_since, result, written
):
    rounds = [
        {"id": 4899, "name": "Jornada 1", "status": "finished"},
        {"id": 5001, "name": "Jornada 1 (aplazada)", "status": "finished"},
    ]
    docs = [
        {"round_id": 4899, "season": "26-27", "actual": {"applied_total": 38}},
        {"round_id": 5001, "season": "26-27", "refused_since": refused_since},
    ]
    got, writes, _ = _collect_matchday(docs, rounds, outcome=(None, [3]))
    assert got == result
    assert [rid for rid, _ in writes] == written


def test_a_sibling_of_a_collected_matchday_is_covered_without_a_read():
    """5176's eleven was captured on 21/10 but never applied — Biwenger kept
    J6's September lineup. Its matchday already has an outcome under 5125,
    so it is marked as covered by it, costs no read and is never graded."""
    rounds = [
        {"id": 5125, "name": "Jornada 6 (aplazada)", "status": "finished"},
        {"id": 5176, "name": "Jornada 6 (aplazada)", "status": "finished"},
    ]
    docs = [
        {
            "round_id": 5125,
            "season": "26-27",
            "actual": {"applied_total": 46, "matchday": [5125, 5176]},
        },
        {"round_id": 5176, "season": "26-27", "captured_at": "2026-10-21T09:00"},
    ]
    result, written, outcome_calls = _collect_matchday(docs, rounds)

    assert result["covered"] == 5176
    assert outcome_calls == []
    assert written[0][0] == 5176
    assert written[0][1]["covered_by"] == 5125
    assert "player_points" not in written[0][1]


@pytest.mark.parametrize("read_over", [{"matchday": [4899]}, {}])
def test_a_holder_read_before_its_matchday_grew_is_read_again_over_all_of_it(read_over):
    """J1 and J6 gained an "(aplazada)" id after their main id was collected;
    covered blindly, the holder kept a total that lacked the replayed game."""
    rounds = [
        {"id": 4899, "name": "Jornada 1", "status": "finished"},
        {"id": 5001, "name": "Jornada 1 (aplazada)", "status": "finished"},
    ]
    docs = [
        {
            "round_id": 4899,
            "season": "26-27",
            "players": [{"bw_id": 3, "slug": "three"}],
            "actual": {"applied_total": 38, **read_over},
        },
        {"round_id": 5001, "season": "26-27", "captured_at": "2026-10-21T09:00"},
    ]
    result, written, outcome_calls = _collect_matchday(docs, rounds)

    assert result == {"covered": 5001, "by": 4899, "reread": True}
    ((args, kwargs),) = outcome_calls
    assert args[1] == 4899
    assert kwargs["matchday"] == [4899, 5001]
    assert [rid for rid, _ in written] == [4899, 5001]
    assert written[1][1]["covered_by"] == 4899


def test_a_holder_that_read_the_whole_matchday_covers_without_a_read():
    rounds = [
        {"id": 4899, "name": "Jornada 1", "status": "finished"},
        {"id": 5001, "name": "Jornada 1 (aplazada)", "status": "finished"},
    ]
    docs = [
        {
            "round_id": 4899,
            "season": "26-27",
            "actual": {"applied_total": 49, "matchday": [4899, 5001]},
        },
        {"round_id": 5001, "season": "26-27"},
    ]
    result, written, outcome_calls = _collect_matchday(docs, rounds)

    assert result == {"covered": 5001, "by": 4899}
    assert outcome_calls == []


def test_a_matchday_with_a_game_still_to_play_is_not_collected():
    rounds = [
        {"id": 4920, "name": "Jornada 22", "status": "finished"},
        {"id": 5300, "name": "Jornada 22 (aplazada)", "status": "pending"},
    ]
    docs = [{"round_id": 4920, "season": "26-27", "captured_at": "2026-01-01T09:00"}]
    result, written, outcome_calls = _collect_matchday(docs, rounds)

    assert result == {"skipped": "nothing_pending"}
    assert written == [] and outcome_calls == []


def test_a_collected_matchday_reads_every_part_of_it():
    rounds = [
        {"id": 4920, "name": "Jornada 22", "status": "finished"},
        {"id": 5300, "name": "Jornada 22 (aplazada)", "status": "finished"},
    ]
    docs = [{"round_id": 4920, "season": "26-27", "captured_at": "2026-01-01T09:00"}]
    result, written, outcome_calls = _collect_matchday(docs, rounds)

    assert result["collected"] == 4920
    args, kwargs = outcome_calls[0]
    assert args[1] == 4920
    assert kwargs["matchday"] == [4920, 5300]


# --- every manager's lineup, from the payload already read -----------------


def test_a_finished_round_stores_every_manager_s_lineup():
    ctx = _ctx({1: 5})
    written = []
    with (
        patch.object(cap, "reports_for_rounds", lambda reports, ids: reports),
        patch.object(
            cap, "personalizado", lambda m, pos: {"points": m[0]["pts"] if m else 0}
        ),
        patch.object(cap.time, "sleep", lambda s: None),
        patch.object(
            cap.projection_ledger_store,
            "write_league_lineups",
            lambda season, rid, lineups: written.append((season, rid, lineups)),
        ),
    ):
        cap._outcome_for(ctx, 4910, squad_ids=[1], season="26-27")

    ((season, round_id, lineups),) = written
    assert (season, round_id) == ("26-27", 4910)
    assert [(m["id"], m["formation"], m["captain_id"]) for m in lineups] == [
        (7, "4-4-2", 1),
        (8, None, None),
    ]


def test_the_lineups_are_stored_even_when_the_outcome_is_incomplete():
    ctx = _ctx({})
    written = []
    with (
        patch.object(cap.time, "sleep", lambda s: None),
        patch.object(
            cap.projection_ledger_store,
            "write_league_lineups",
            lambda season, rid, lineups: written.append(rid),
        ),
    ):
        outcome, _ = cap._outcome_for(ctx, 4910, squad_ids=[], season="26-27")
    assert outcome is None or outcome
    assert written == [4910]


def test_a_failed_lineup_write_never_costs_the_outcome():
    ctx = _ctx({1: 5})

    def boom(*_):
        raise RuntimeError("firestore down")

    with (
        patch.object(cap, "reports_for_rounds", lambda reports, ids: reports),
        patch.object(
            cap, "personalizado", lambda m, pos: {"points": m[0]["pts"] if m else 0}
        ),
        patch.object(cap.time, "sleep", lambda s: None),
        patch.object(cap.projection_ledger_store, "write_league_lineups", boom),
    ):
        outcome, _ = cap._outcome_for(ctx, 4910, squad_ids=[1], season="26-27")
    assert outcome["applied_total"] == 10
