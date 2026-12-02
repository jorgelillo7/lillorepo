"""Unit tests for `logic/orchestration.py` — the Oráculo fallback in
`build_context()`.

`OraculoError` is the level-3 fallback from the Oráculo design: unreachable
or wrong, the read degrades to JP alone and the whole context still comes
back. Mocked at the boundary (`core.sdk.oraculo`, `core.sdk.jp`,
`BiwengerClient`) — nothing here touches the network.
"""

from contextlib import ExitStack
from unittest.mock import MagicMock, patch

from core.sdk.oraculo import OraculoError
from packages.biwenger_tools.api.logic import orchestration
from packages.biwenger_tools.api.logic.player_matching import find_player_match


def _patch(name: str) -> str:
    return f"packages.biwenger_tools.api.logic.orchestration.{name}"


def _base_patches(stack: ExitStack) -> None:
    """Everything `build_context` needs before it gets to Oráculo, read from
    its lists unless a test asks for every player."""
    stack.enter_context(patch.object(orchestration.config, "ORACULO_POINTS", "lists"))
    stack.enter_context(patch(_patch("check_api_health")))
    stack.enter_context(patch(_patch("fetch_all_players"), return_value=[]))
    biwenger = MagicMock()
    biwenger.get_all_players_data_map.return_value = {}
    stack.enter_context(patch(_patch("build_biwenger_session"), return_value=biwenger))


PICKS_RESULT = {
    "matchday": 7,
    "generated_at": "2026-09-16T21:00:00+00:00",
    "model_tag": "test",
    "picks": {
        "delanteros": [
            {
                "playerId": 2,
                "playerName": "Punta",
                "slug": "punta-2",
                "predictedPoints": 7.4,
                "chance": 80,
            }
        ],
        "chollos": [],
    },
    "fixtures": [
        {"fixtureId": 1, "fixtureDate": "2026-09-18T18:00:00+00:00"},
    ],
}

PREDICTIONS = [
    {
        "playerId": 2,
        "playerName": "Punta",
        "slug": "punta-2",
        "predictedPoints": 7.4,
        "chance": 80,
        "fixtureDate": "2026-09-18T18:00:00+00:00",
    },
    {
        # A club whose next fixture is on another day (advanced or postponed).
        "playerId": 3,
        "playerName": "Otra Jornada",
        "slug": "otra-3",
        "predictedPoints": 1.0,
        "chance": 50,
        "fixtureDate": "2026-09-25T18:00:00+00:00",
    },
]


def test_a_successful_read_keeps_every_players_next_fixture():
    with ExitStack() as stack:
        _base_patches(stack)
        stack.enter_context(patch(_patch("fetch_picks"), return_value=PICKS_RESULT))
        stack.enter_context(
            patch(_patch("fetch_predictions"), return_value=PREDICTIONS)
        )
        ctx = orchestration.build_context()

    assert ctx.oraculo_ok is True
    match = find_player_match("Punta", ctx.oraculo_index)
    assert match is not None
    assert match["_oraculo"]["predictedPoints"] == 7.4
    assert ctx.oraculo_index["lists_by_slug"]["punta-2"] == ["delanteros"]
    # A fixture off the matchday's dates keeps the player and his chance; he
    # is on no list for that fixture, so he takes no points.
    other = find_player_match("Otra Jornada", ctx.oraculo_index)["_oraculo"]
    assert (other["predictedPoints"], other["chance"]) == (None, 50)


def test_the_blend_reads_sofascore_points_never_the_pages_diario_as():
    """The predictions page is Diario AS. Only players on the SofaScore lists
    keep points; the rest stay matched, with their chance, and no points."""
    page = PREDICTIONS + [
        {
            "playerId": 4,
            "playerName": "Medio",
            "slug": "medio-4",
            "predictedPoints": 4.0,
            "chance": 90,
            "fixtureDate": "2026-09-18T18:00:00+00:00",
        }
    ]
    with ExitStack() as stack:
        _base_patches(stack)
        stack.enter_context(patch(_patch("fetch_picks"), return_value=PICKS_RESULT))
        stack.enter_context(patch(_patch("fetch_predictions"), return_value=page))
        ctx = orchestration.build_context()

    medio = find_player_match("Medio", ctx.oraculo_index)["_oraculo"]
    assert (medio["predictedPoints"], medio["chance"]) == (None, 90)
    punta = find_player_match("Punta", ctx.oraculo_index)["_oraculo"]
    assert punta["predictedPoints"] == 7.4


def test_a_failing_global_scale_degrades_to_jp_alone_without_raising():
    """`oraculo_scale` shares the same broad fallback as `oraculo_index`: a
    provider we treat as optional must never take the whole context down,
    whether it fails on the index or on deriving the scale from it."""
    with ExitStack() as stack:
        _base_patches(stack)
        stack.enter_context(patch(_patch("fetch_picks"), return_value=PICKS_RESULT))
        stack.enter_context(
            patch(_patch("fetch_predictions"), return_value=PREDICTIONS)
        )
        stack.enter_context(
            patch(
                _patch("global_scale"),
                side_effect=KeyError("shape changed"),
            )
        )
        ctx = orchestration.build_context()

    assert ctx.oraculo_index == {}
    assert ctx.oraculo_scale is None
    assert ctx.oraculo_ok is False


def test_an_oraculo_error_leaves_the_index_empty_and_does_not_raise():
    """Level 3 of the design's fallback: unreachable or wrong must degrade to
    JP alone, never break the whole context."""
    with ExitStack() as stack:
        _base_patches(stack)
        stack.enter_context(
            patch(_patch("fetch_picks"), side_effect=OraculoError("boom"))
        )
        ctx = orchestration.build_context()

    assert ctx.oraculo_index == {}
    assert ctx.oraculo_ok is False


def test_an_oraculo_error_from_predictions_is_caught_too():
    with ExitStack() as stack:
        _base_patches(stack)
        stack.enter_context(patch(_patch("fetch_picks"), return_value=PICKS_RESULT))
        stack.enter_context(
            patch(_patch("fetch_predictions"), side_effect=OraculoError("boom"))
        )
        ctx = orchestration.build_context()

    assert ctx.oraculo_index == {}
    assert ctx.oraculo_ok is False


def test_a_shape_change_at_the_provider_is_caught_too():
    """The likely failure: the page still answers, in a shape we cannot read.

    `OraculoError` covers the network. A `KeyError` or `TypeError` out of the
    parsing would otherwise escape `build_context` and take the whole 07:15
    digest with it, for a provider that is meant to be optional.
    """
    with ExitStack() as stack:
        _base_patches(stack)
        stack.enter_context(
            patch(_patch("fetch_picks"), side_effect=KeyError("jugadores"))
        )
        ctx = orchestration.build_context()

    assert ctx.oraculo_index == {}
    assert ctx.oraculo_ok is False


def test_low_points_coverage_is_logged_as_a_warning():
    """One listed player among many rows: the blend cannot run on a full
    table, and the log says so instead of leaving it to be discovered."""
    page = PREDICTIONS + [
        {"playerId": 10 + n, "playerName": f"Resto {n}", "slug": f"resto-{n}"}
        for n in range(8)
    ]
    with ExitStack() as stack:
        _base_patches(stack)
        stack.enter_context(patch(_patch("fetch_picks"), return_value=PICKS_RESULT))
        stack.enter_context(patch(_patch("fetch_predictions"), return_value=page))
        warning = stack.enter_context(patch.object(orchestration.logger, "warning"))
        orchestration.build_context()

    extras = [call.kwargs.get("extra") for call in warning.call_args_list]
    assert {
        "players": len(page),
        "with_points": 1,
        "share": round(1 / len(page), 3),
        "floor": orchestration.config.ORACULO_MIN_COVERAGE,
    } in extras


EVERYONE = [
    {"playerId": 2, "fixtureId": 1, "predictedPoints": 6.1},
    {"playerId": 4, "fixtureId": 1, "predictedPoints": 3.3},
    {"playerId": 4, "fixtureId": 99, "predictedPoints": 9.9},
]


def _page_with_fixtures():
    return [
        {"playerId": 2, "playerName": "Punta", "slug": "punta-2", "fixtureId": 1},
        {"playerId": 4, "playerName": "Medio", "slug": "medio-4", "fixtureId": 1},
        {"playerId": 5, "playerName": "Otro", "slug": "otro-5", "fixtureId": 7},
    ]


def _context_reading_everyone(fantasy_points):
    with ExitStack() as stack:
        _base_patches(stack)
        stack.enter_context(patch.object(orchestration.config, "ORACULO_POINTS", "all"))
        stack.enter_context(patch(_patch("fetch_picks"), return_value=PICKS_RESULT))
        stack.enter_context(
            patch(_patch("fetch_predictions"), return_value=_page_with_fixtures())
        )
        stack.enter_context(patch(_patch("fetch_fantasy_points"), fantasy_points))
        return orchestration.build_context()


def test_every_player_takes_points_from_the_all_player_route():
    """One scale for every row: a listed player reads the all-player number,
    not his list's, and a row for another fixture takes none."""
    ctx = _context_reading_everyone(lambda round_name, season: EVERYONE)

    points = {
        name: find_player_match(name, ctx.oraculo_index)["_oraculo"]["predictedPoints"]
        for name in ("Punta", "Medio", "Otro")
    }
    assert points == {"Punta": 6.1, "Medio": 3.3, "Otro": None}
    assert ctx.oraculo_index["lists_by_slug"]["punta-2"] == ["delanteros"]


def test_a_failed_all_player_read_falls_back_to_the_lists():
    def broken(round_name, season):
        raise OraculoError("boom")

    ctx = _context_reading_everyone(broken)

    assert ctx.oraculo_ok is True
    assert (
        find_player_match("Medio", ctx.oraculo_index)["_oraculo"]["predictedPoints"]
        is None
    )


def test_a_league_under_the_coverage_floor_keeps_the_index_and_drops_the_scale():
    """Too few players with points: the request does not blend (no scale),
    while lists and chances stay readable from the index."""
    with ExitStack() as stack:
        _base_patches(stack)
        stack.enter_context(patch(_patch("fetch_picks"), return_value=PICKS_RESULT))
        stack.enter_context(
            patch(_patch("fetch_predictions"), return_value=PREDICTIONS)
        )
        ctx = orchestration.build_context()

    assert ctx.oraculo_ok is True
    assert ctx.oraculo_scale is None
    assert ctx.oraculo_index["lists_by_slug"]["punta-2"] == ["delanteros"]
