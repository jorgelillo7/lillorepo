"""Tests for the draft state machine: snake ordering, budgets, squad
composition, pick validation/application, name resolution and CSV loading.

All pure — no HTTP, no Firestore, no Telegram. `players` fixtures below only
need the two keys `validate_pick`/`apply_pick` actually read: `price` and
`position` (GK/DEF/MID/FWD, from `lineup.py`).
"""

import pytest

from packages.biwenger_tools.api.logic.draft import (
    BUDGET_OVERRIDES,
    DEFAULT_ORDER,
    NUM_ROUNDS,
    DraftError,
    DraftState,
    Pick,
    apply_pick,
    build_budgets,
    composition_ok,
    composition_reachable,
    draft_composition_ok,
    draft_composition_reachable,
    draft_order_sequence,
    join_market_to_biwenger,
    load_market_csv,
    new_draft_state,
    pick_number_to_slot,
    resolve_order,
    resolve_player_name,
    slot_to_pick_number,
    state_from_dict,
    state_to_dict,
    validate_pick,
    whose_turn,
)
from packages.biwenger_tools.api.logic.lineup import DEF, FWD, GK, MID

ORDER = [1, 2, 3, 4, 5, 6, 7]


# --- snake ordering: global pick number <-> (round, position, manager) ----


def test_pick_number_to_slot_round_1_matches_order():
    for i, manager in enumerate(ORDER, start=1):
        assert pick_number_to_slot(i, ORDER) == (1, i, manager)


def test_pick_number_to_slot_round_2_is_reversed():
    for i, manager in enumerate(reversed(ORDER), start=1):
        assert pick_number_to_slot(7 + i, ORDER) == (2, i, manager)


def test_pick_number_to_slot_round_3_follows_order_again():
    for i, manager in enumerate(ORDER, start=1):
        assert pick_number_to_slot(14 + i, ORDER) == (3, i, manager)


def test_pick_number_to_slot_round_boundary_off_by_one():
    """The snake pivots at the round boundary, it doesn't restart: pick 7
    (round 1, last position) and pick 8 (round 2, first position) belong to
    the SAME manager — the classic off-by-one this rule is built around."""
    assert pick_number_to_slot(7, ORDER) == (1, 7, 7)
    assert pick_number_to_slot(8, ORDER) == (2, 1, 7)
    assert pick_number_to_slot(14, ORDER) == (2, 7, 1)
    assert pick_number_to_slot(15, ORDER) == (3, 1, 1)


def test_pick_number_to_slot_rejects_non_positive():
    with pytest.raises(ValueError):
        pick_number_to_slot(0, ORDER)


def test_slot_to_pick_number_is_inverse_of_pick_number_to_slot():
    n = len(ORDER)
    for global_pick in range(1, n * NUM_ROUNDS + 1):
        round_num, position, _ = pick_number_to_slot(global_pick, ORDER)
        assert slot_to_pick_number(round_num, position, n) == global_pick


def test_draft_order_sequence_alternates_direction_each_round():
    seq = draft_order_sequence(ORDER, rounds=3)
    assert seq[0:7] == list(ORDER)
    assert seq[7:14] == list(reversed(ORDER))
    assert seq[14:21] == list(ORDER)


def test_draft_order_sequence_length_matches_managers_times_rounds():
    seq = draft_order_sequence(ORDER)
    assert len(seq) == len(ORDER) * NUM_ROUNDS


# --- resolve_order / default season order ----------------------------------


def test_resolve_order_matches_case_and_accent_insensitively():
    members = {1: "Ruben", 2: "Javi"}
    assert resolve_order(["rubén", "JAVI"], members) == [1, 2]


def test_resolve_order_raises_on_unknown_name():
    with pytest.raises(ValueError):
        resolve_order(["Nobody"], {1: "Ruben"})


def test_resolve_order_raises_on_ambiguous_name():
    with pytest.raises(ValueError):
        resolve_order(["Manu"], {1: "Manu", 2: "Manu"})


def test_default_order_resolves_seven_distinct_managers():
    assert len(DEFAULT_ORDER) == 7
    assert len(set(DEFAULT_ORDER)) == 7


# --- budgets -----------------------------------------------------------


def test_build_budgets_applies_override_on_top_of_base():
    budgets = build_budgets([10, 20, 30], base=50_000_000, overrides={20: 52_000_000})
    assert budgets == {10: 50_000_000, 20: 52_000_000, 30: 50_000_000}


def test_build_budgets_defaults_to_base_with_no_overrides():
    budgets = build_budgets([1, 2], base=50_000_000, overrides={})
    assert budgets == {1: 50_000_000, 2: 50_000_000}


def test_default_budget_overrides_apply_to_exactly_one_manager():
    assert len(BUDGET_OVERRIDES) == 1
    assert list(BUDGET_OVERRIDES.values()) == [52_000_000]


# --- squad composition: the fifteen must field some legal XI ----------------


def _lines(gk=0, d=0, m=0, f=0, hybrids=()):
    """Eligibility sets for a squad. `hybrids` takes explicit line tuples."""
    squad = [frozenset({GK})] * gk
    squad += [frozenset({DEF})] * d
    squad += [frozenset({MID})] * m
    squad += [frozenset({FWD})] * f
    return squad + [frozenset(h) for h in hybrids]


def test_composition_ok_true_when_some_formation_fits():
    # 4-4-2 needs 1 GK, 4 DEF, 4 MID, 2 FWD.
    assert composition_ok(_lines(gk=1, d=4, m=4, f=2)) is True


def test_one_goalkeeper_is_enough():
    """Only the eleven are checked, and eleven need one keeper. The reglamento
    allows a single-keeper squad — it just makes him unclausable all season."""
    assert composition_ok(_lines(gk=1, d=4, m=4, f=2)) is True
    assert composition_ok(_lines(gk=0, d=5, m=4, f=2)) is False


def test_a_squad_with_no_forward_is_legal():
    """`4-6-0` is a formation Biwenger accepts, so zero forwards is a shape,
    not a broken squad."""
    assert composition_ok(_lines(gk=1, d=4, m=6, f=0)) is True


def test_composition_ok_false_when_a_line_can_never_be_filled():
    # Defence is the only line with a floor above one: every formation
    # Biwenger offers fields at least three, so two can never clear it.
    assert composition_ok(_lines(gk=1, d=2, m=5, f=4)) is False


def test_a_single_midfielder_is_legal_because_5_1_4_exists():
    """This exact shape was rejected until the formation list was completed.

    Biwenger's picker offers 5-1-4, so a squad with one midfielder fields a
    legal XI. Declaring it impossible is how a draft pick gets blocked for a
    rule the game does not have.
    """
    assert composition_ok(_lines(gk=1, d=5, m=1, f=4)) is True


def test_multi_position_players_cover_the_line_that_is_short():
    """The regression that blocked a live pick: five forwards who can all play
    midfield are not five forwards, and counting them as such declared a legal
    squad impossible."""
    pure = _lines(gk=1, d=4, m=0, f=6)
    hybrid = _lines(gk=1, d=4, hybrids=[(FWD, MID)] * 6)

    assert composition_ok(pure) is False
    assert composition_ok(hybrid) is True


def test_composition_reachable_from_scratch_needs_only_the_eleven():
    """An empty squad needs eleven more players, not fifteen: the four on the
    bench can be anybody."""
    assert composition_reachable([], 11) is True
    assert composition_reachable([], 10) is False


def test_composition_reachable_false_with_negative_slots():
    assert composition_reachable(_lines(gk=2, d=5, m=5, f=5), -1) is False


def test_composition_reachable_true_when_already_valid_with_zero_slots_left():
    assert composition_reachable(_lines(gk=1, d=4, m=5, f=2), 0) is True


# --- the draft's fifteen: an eleven plus a bench of every line ------------


def test_a_draft_squad_needs_a_bench_with_every_line():
    """The reglamento fills all fifteen slots: any XI Biwenger accepts, plus a
    bench of one keeper, one defender, one midfielder and one forward."""
    assert draft_composition_ok(_lines(gk=2, d=5, m=5, f=3)) is True
    assert draft_composition_ok(_lines(gk=1, d=5, m=5, f=4)) is False
    assert draft_composition_ok(_lines(gk=2, d=4, m=7, f=2)) is True


def test_a_4_6_0_eleven_still_needs_a_forward_on_the_bench():
    assert draft_composition_ok(_lines(gk=2, d=5, m=7, f=1)) is True
    assert draft_composition_ok(_lines(gk=2, d=5, m=8, f=0)) is False


def test_a_multi_position_player_fills_a_bench_line():
    squad = _lines(gk=2, d=5, m=5, f=2, hybrids=[(MID, FWD)])
    assert draft_composition_ok(squad) is True


def test_an_empty_draft_squad_needs_all_fifteen():
    assert draft_composition_reachable([], 15) is True
    assert draft_composition_reachable([], 14) is False


def test_validate_pick_rejects_a_last_pick_that_leaves_no_reserve_keeper():
    """Fourteen held, one keeper among them: the last slot must be a keeper."""
    held = {800: GK}
    held.update({800 + i: DEF for i in range(1, 6)})
    held.update({810 + i: MID for i in range(5)})
    held.update({820 + i: FWD for i in range(3)})
    state = DraftState(
        order=[1, 2],
        budgets={1: 50_000_000, 2: 50_000_000},
        picks=[],
        squads={1: list(held), 2: []},
        spent={1: 0, 2: 0},
    )
    players = {pid: {"price": 0, "position": pos} for pid, pos in held.items()}
    players[998] = {"price": 0, "position": FWD}
    players[999] = {"price": 0, "position": GK}

    rejected = validate_pick(state, manager_id=1, player_id=998, players=players)
    accepted = validate_pick(state, manager_id=1, player_id=999, players=players)
    assert rejected.error is DraftError.COMPOSITION_INFEASIBLE
    assert accepted.ok is True


# --- validate_pick / apply_pick ------------------------------------------


def test_validate_pick_rejects_wrong_turn():
    state = new_draft_state(order=[1, 2])
    players = {101: {"price": 1_000_000, "position": GK}}
    result = validate_pick(state, manager_id=2, player_id=101, players=players)
    assert result.ok is False
    assert result.error is DraftError.NOT_YOUR_TURN
    assert result.message


def test_validate_pick_rejects_unknown_player():
    state = new_draft_state(order=[1, 2])
    result = validate_pick(state, manager_id=1, player_id=9999, players={})
    assert result.ok is False
    assert result.error is DraftError.PLAYER_UNKNOWN


def test_validate_pick_rejects_player_already_taken():
    state = DraftState(
        order=[1, 2],
        budgets={1: 50_000_000, 2: 50_000_000},
        picks=[],
        squads={1: [], 2: [55]},
        spent={1: 0, 2: 0},
    )
    players = {55: {"price": 100, "position": GK}}
    result = validate_pick(state, manager_id=1, player_id=55, players=players)
    assert result.ok is False
    assert result.error is DraftError.PLAYER_ALREADY_TAKEN


def test_validate_pick_rejects_when_squad_already_full():
    state = DraftState(
        order=[1, 2],
        budgets={1: 50_000_000, 2: 50_000_000},
        picks=[],
        squads={1: list(range(1, 16)), 2: []},
        spent={1: 0, 2: 0},
    )
    players = {999: {"price": 100, "position": GK}}
    result = validate_pick(state, manager_id=1, player_id=999, players=players)
    assert result.ok is False
    assert result.error is DraftError.SQUAD_FULL


def test_validate_pick_rejects_insufficient_budget():
    state = new_draft_state(order=[1, 2], budgets={1: 1_000, 2: 1_000})
    players = {1: {"price": 2_000, "position": GK}}
    result = validate_pick(state, manager_id=1, player_id=1, players=players)
    assert result.ok is False
    assert result.error is DraftError.INSUFFICIENT_BUDGET


def test_validate_pick_rejects_budget_infeasible_near_end_of_draft():
    """The pick is affordable on its own, but spending this much would leave
    less than `remaining_slots * cheapest_available_price` — bricking the
    squad one pick before the end. This is the check the rule exists for."""
    state = DraftState(
        order=[1, 2],
        budgets={1: 100_000, 2: 50_000_000},
        picks=[],
        # Manager 1 already has 13 filler players; one more slot after this.
        squads={1: list(range(900, 913)), 2: []},
        spent={1: 99_100, 2: 0},
    )
    players = {
        1: {"price": 900, "position": GK},  # the pick under test
        2: {"price": 200, "position": DEF},  # cheapest remaining alternative
        3: {"price": 500, "position": MID},
    }
    result = validate_pick(state, manager_id=1, player_id=1, players=players)
    assert result.ok is False
    assert result.error is DraftError.BUDGET_INFEASIBLE


def test_validate_pick_accepts_when_budget_feasibility_holds():
    # Manager 1 already holds 2 GK, 4 DEF, 4 MID, 3 FWD (13 players); this
    # pick is a 5th DEF, leaving 1 slot — reachable via formation 5-3-2.
    filler_positions = {
        900: GK,
        901: GK,
        902: DEF,
        903: DEF,
        904: DEF,
        905: DEF,
        906: MID,
        907: MID,
        908: MID,
        909: MID,
        910: FWD,
        911: FWD,
        912: FWD,
    }
    state = DraftState(
        order=[1, 2],
        budgets={1: 100_000, 2: 50_000_000},
        picks=[],
        squads={1: list(filler_positions), 2: []},
        spent={1: 98_900, 2: 0},
    )
    players = {
        pid: {"price": 0, "position": pos} for pid, pos in filler_positions.items()
    }
    players[1] = {"price": 900, "position": DEF}  # the pick under test
    players[2] = {"price": 200, "position": MID}  # cheapest remaining alternative

    result = validate_pick(state, manager_id=1, player_id=1, players=players)
    assert result.ok is True
    assert result.error is None


def test_validate_pick_rejects_composition_infeasible_on_final_slot():
    """Last pick of the draft (0 slots remain after it): the squad must already
    field a legal XI on its own."""
    state = DraftState(
        order=[1, 2],
        budgets={1: 50_000_000, 2: 50_000_000},
        picks=[],
        # 14 filler DEF-only players: no formation has DEF>=15, so no amount
        # of GK/MID/FWD in the last slot can complete a valid squad.
        squads={1: list(range(900, 914)), 2: []},
        spent={1: 0, 2: 0},
    )
    players = {pid: {"price": 0, "position": DEF} for pid in range(900, 914)}
    players[999] = {"price": 0, "position": GK}
    result = validate_pick(state, manager_id=1, player_id=999, players=players)
    assert result.ok is False
    assert result.error is DraftError.COMPOSITION_INFEASIBLE


def test_validate_pick_rejects_after_draft_complete():
    order = [1, 2]
    total = len(order) * NUM_ROUNDS
    dummy_picks = [
        Pick(round=1, position=1, global_pick=i, manager_id=1, player_id=i, price=0)
        for i in range(1, total + 1)
    ]
    state = DraftState(
        order=order,
        budgets={1: 0, 2: 0},
        picks=dummy_picks,
        squads={1: [], 2: []},
        spent={1: 0, 2: 0},
    )
    assert whose_turn(state) is None
    result = validate_pick(state, manager_id=1, player_id=1, players={})
    assert result.ok is False
    assert result.error is DraftError.DRAFT_COMPLETE


def test_validate_pick_accepts_first_pick_of_a_fresh_draft():
    state = new_draft_state(order=ORDER)
    players = {
        101: {"price": 5_000_000, "position": GK},
        102: {"price": 100, "position": DEF},
    }
    result = validate_pick(state, manager_id=1, player_id=101, players=players)
    assert result.ok is True
    assert result.error is None


def test_apply_pick_returns_new_state_without_mutating_the_original():
    state = new_draft_state(order=[1, 2])
    players = {
        101: {"price": 1_000_000, "position": GK},
        102: {"price": 100, "position": DEF},
    }
    new_state, result = apply_pick(state, manager_id=1, player_id=101, players=players)

    assert result.ok is True
    assert state.picks == []
    assert state.squads[1] == []
    assert new_state.picks[0] == Pick(
        round=1, position=1, global_pick=1, manager_id=1, player_id=101, price=1_000_000
    )
    assert new_state.squads[1] == [101]
    assert new_state.spent[1] == 1_000_000
    assert whose_turn(new_state) == 2


def test_apply_pick_does_not_mutate_state_on_rejection():
    state = new_draft_state(order=[1, 2])
    players = {101: {"price": 1_000_000, "position": GK}}
    new_state, result = apply_pick(state, manager_id=2, player_id=101, players=players)
    assert result.ok is False
    assert result.error is DraftError.NOT_YOUR_TURN
    assert new_state is state


# --- state serialisation --------------------------------------------------


def test_state_round_trips_through_dict():
    state = new_draft_state(order=[1, 2])
    players = {
        101: {"price": 1_000_000, "position": GK},
        102: {"price": 500_000, "position": DEF},
    }
    state, _ = apply_pick(state, manager_id=1, player_id=101, players=players)
    state, _ = apply_pick(state, manager_id=2, player_id=102, players=players)

    restored = state_from_dict(state_to_dict(state))

    assert restored == state


def test_state_to_dict_uses_string_keys_for_firestore():
    state = new_draft_state(order=[1, 2])
    data = state_to_dict(state)
    assert set(data["budgets"].keys()) == {"1", "2"}
    assert set(data["squads"].keys()) == {"1", "2"}
    assert set(data["spent"].keys()) == {"1", "2"}


# --- free-text player name resolution --------------------------------------

MARKET_ROWS = [
    {
        "team": "Real Madrid",
        "name": "Vinicius Junior",
        "position": FWD,
        "points": 300,
        "price": 40_000_000,
    },
    {
        "team": "Barcelona",
        "name": "Robert Lewandowski",
        "position": FWD,
        "points": 280,
        "price": 30_000_000,
    },
    {
        "team": "Atletico Madrid",
        "name": "Antoine Griezmann",
        "position": FWD,
        "points": 250,
        "price": 20_000_000,
    },
    {
        "team": "Atletico Madrid",
        "name": "Alvaro Morata",
        "position": FWD,
        "points": 200,
        "price": 15_000_000,
    },
]


def test_resolve_player_name_exact_match():
    result = resolve_player_name("Robert Lewandowski", MARKET_ROWS)
    assert result.ok is True
    assert result.row["name"] == "Robert Lewandowski"


def test_resolve_player_name_prefix_shorthand_resolves_uniquely():
    result = resolve_player_name("lewa", MARKET_ROWS)
    assert result.ok is True
    assert result.row["name"] == "Robert Lewandowski"


def test_resolve_player_name_first_name_token_resolves_uniquely():
    result = resolve_player_name("vinicius", MARKET_ROWS)
    assert result.ok is True
    assert result.row["name"] == "Vinicius Junior"


def test_resolve_player_name_matches_shorthand_prefix_of_first_name():
    result = resolve_player_name("vini", MARKET_ROWS)
    assert result.ok is True
    assert result.row["name"] == "Vinicius Junior"


def test_resolve_player_name_ambiguous_team_hint_returns_ranked_candidates():
    result = resolve_player_name("el 9 del atletico", MARKET_ROWS)
    assert result.ok is False
    assert result.row is None
    names = {c["name"] for c in result.candidates}
    assert names == {"Antoine Griezmann", "Alvaro Morata"}


def test_resolve_player_name_no_match_returns_empty_candidates():
    result = resolve_player_name("goalkeeper of neverland", MARKET_ROWS)
    assert result.ok is False
    assert result.candidates == []


# --- frozen-market CSV loading ----------------------------------------------


def _write_csv(tmp_path, content: str):
    path = tmp_path / "market.csv"
    path.write_bytes(("﻿" + content).encode("utf-8"))
    return str(path)


def test_load_market_csv_parses_bom_and_semicolons(tmp_path):
    content = (
        "Equipo;Jugador;Posición;Puntos;Precio;Extra\n"
        "Real Madrid;Vinicius Junior;Delantero;300;40000000;ignored\n"
        "Barcelona;Robert Lewandowski;Delantero;280;30000000;ignored\n"
    )
    rows = load_market_csv(_write_csv(tmp_path, content))

    assert len(rows) == 2
    assert rows[0] == {
        "team": "Real Madrid",
        "name": "Vinicius Junior",
        "position": FWD,
        "points": 300,
        "price": 40_000_000,
    }


def test_load_market_csv_skips_rows_without_a_player_name(tmp_path):
    content = (
        "Equipo;Jugador;Posición;Puntos;Precio\n"
        "Sevilla;;Defensa;0;0\n"
        "Sevilla;Jesus Navas;Defensa;100;1000000\n"
    )
    rows = load_market_csv(_write_csv(tmp_path, content))
    assert len(rows) == 1
    assert rows[0]["name"] == "Jesus Navas"


def test_load_market_csv_defaults_unparseable_numbers_to_zero(tmp_path):
    content = (
        "Equipo;Jugador;Posición;Puntos;Precio\nSevilla;Jesus Navas;Defensa;-;n/a\n"
    )
    rows = load_market_csv(_write_csv(tmp_path, content))
    assert rows[0]["points"] == 0
    assert rows[0]["price"] == 0


# --- CSV row -> Biwenger id join --------------------------------------------


def test_join_market_to_biwenger_matches_by_normalised_name():
    rows = [
        {
            "team": "Real Madrid",
            "name": "Vinícius Júnior",
            "position": FWD,
            "points": 300,
            "price": 40_000_000,
        }
    ]
    biwenger_players = {
        77: {"id": 77, "name": "Vinicius Junior", "position": FWD, "price": 41_000_000}
    }
    matched, unmatched = join_market_to_biwenger(rows, biwenger_players)
    assert unmatched == []
    assert matched[0]["player_id"] == 77


def test_join_market_to_biwenger_reports_unmatched_rows_instead_of_dropping():
    rows = [
        {"team": "X", "name": "Nobody Real", "position": FWD, "points": 0, "price": 0}
    ]
    matched, unmatched = join_market_to_biwenger(rows, {})
    assert matched == []
    assert unmatched == rows


def test_join_market_to_biwenger_reports_ambiguous_names_as_unmatched():
    rows = [
        {"team": "X", "name": "Juan Garcia", "position": MID, "points": 0, "price": 0}
    ]
    biwenger_players = {
        1: {"id": 1, "name": "Juan Garcia", "position": MID, "price": 1},
        2: {"id": 2, "name": "Juan Garcia", "position": MID, "price": 2},
    }
    matched, unmatched = join_market_to_biwenger(rows, biwenger_players)
    assert matched == []
    assert unmatched == rows


# --- advice for the manager on turn: what a pick leaves, what to pick ---


def test_lines_still_needed_counts_the_bench_too():
    from packages.biwenger_tools.api.logic.draft import lines_still_needed

    # An empty squad needs at least 2 keepers, 4 defenders, 4 midfielders
    # (some formation has 3 of each in the XI, plus the bench) and 1 forward
    # (`4-6-0` exists, plus the bench forward).
    needs = lines_still_needed([])
    assert needs[GK] == 2
    assert needs[FWD] == 1
    assert GK not in lines_still_needed(_lines(gk=2))


def test_a_hybrid_counts_for_every_line_it_can_play():
    from packages.biwenger_tools.api.logic.draft import lines_still_needed

    needs = lines_still_needed(_lines(hybrids=[(MID, FWD)]))
    assert FWD not in needs
    assert needs[MID] == lines_still_needed([])[MID] - 1


def test_describe_needs_names_lines_in_order():
    from packages.biwenger_tools.api.logic.draft import describe_needs

    assert describe_needs({FWD: 1, GK: 2}) == "2 POR · 1 DEL"
    assert describe_needs({}) == "nada obligatorio"


def test_after_pick_reports_money_left_and_lines_still_needed():
    from packages.biwenger_tools.api.logic.draft import after_pick

    state = new_draft_state(order=ORDER)
    players = {101: {"price": 5_000_000, "position": GK}}
    money, needs = after_pick(state, 1, 101, players)
    assert money == state.budgets[1] - 5_000_000
    assert needs[GK] == 1


def _market(n_per_line=6):
    players = {}
    pid = 100
    for line in (GK, DEF, MID, FWD):
        for k in range(n_per_line):
            pid += 1
            players[pid] = {"price": 1_000_000 * (k + 1), "position": line}
    return players


def test_max_spend_keeps_back_the_cheapest_rest_of_the_squad():
    from packages.biwenger_tools.api.logic.draft import (
        SQUAD_SIZE,
        DraftError,
        max_spend,
    )

    state = new_draft_state(order=ORDER)
    players = _market()
    money = state.budgets[1]
    ceiling = max_spend(state, 1, players)
    # Every line has a 1M player, so the second-cheapest free price is 1M too.
    assert ceiling == money - (SQUAD_SIZE - 1) * 1_000_000
    players[998] = {"price": ceiling, "position": MID}
    assert validate_pick(state, 1, 998, players).ok
    players[999] = {"price": ceiling + 1, "position": MID}
    assert validate_pick(state, 1, 999, players).error is DraftError.BUDGET_INFEASIBLE


def test_max_spend_holds_when_the_pick_is_the_one_cheapest_player():
    """`validate_pick` reserves at the cheapest *other* price, so a unique
    cheapest player raises the reserve; nothing priced within the ceiling
    may then be refused for budget."""
    from packages.biwenger_tools.api.logic.draft import DraftError, max_spend

    state = new_draft_state(order=ORDER)
    players = {
        pid: {**row, "price": row["price"] + 1_000_000}
        for pid, row in _market().items()
    }
    players[500] = {"price": 100_000, "position": MID}
    state.spent[1] = state.budgets[1] - 20_000_000
    ceiling = max_spend(state, 1, players)
    within = [pid for pid, p in players.items() if p["price"] <= ceiling]
    for pid in within:
        error = validate_pick(state, 1, pid, players).error
        assert error is not DraftError.BUDGET_INFEASIBLE, pid


def test_max_spend_on_the_last_pick_is_all_the_money():
    from packages.biwenger_tools.api.logic.draft import SQUAD_SIZE, max_spend

    state = new_draft_state(order=ORDER)
    state.squads[1] = list(range(1, SQUAD_SIZE))
    state.spent[1] = state.budgets[1] - 3_000_000
    assert max_spend(state, 1, _market()) == 3_000_000


def test_max_spend_never_goes_below_zero():
    from packages.biwenger_tools.api.logic.draft import max_spend

    state = new_draft_state(order=ORDER)
    state.spent[1] = state.budgets[1]
    assert max_spend(state, 1, _market()) == 0
