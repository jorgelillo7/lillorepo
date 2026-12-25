"""Tests for `logic/auto_bid.py` — tier table + multi-bid loop.

The tier rules are pinned to the user's spec exactly (memory
`project_market_autobid`). Touching the tier numbers should fail one
of these tests on purpose so a future change is forced to re-read the
contract.
"""

from datetime import datetime
from unittest.mock import MagicMock, patch

import pytest
import requests

from packages.biwenger_tools.api.logic import auto_bid
from packages.biwenger_tools.api.logic import custom_prediction as cp
from packages.biwenger_tools.api.logic import rows as rows_mod
from packages.biwenger_tools.api.logic.player_matching import build_jp_index

# --- tier_bid -------------------------------------------------------------
#
# Every tier carries a random 0-BID_JITTER_MAX € offset (anti-pattern), so
# expected bid values are checked as RANGES, not exact equalities. The few
# tests that need determinism patch `auto_bid._jitter` to a fixed return.


J = auto_bid.BID_JITTER_MAX


# Each tier bids a flat share over the price, set for value from the season's
# priced auctions. See the auto-bid spec for the measurement.


@pytest.mark.parametrize(
    "sf,price,expected,tier",
    [
        (910, 26_000_000, 29_900_000, "T1"),  # +15 %
        (620, 14_300_000, 15_444_000, "T2"),  # +8 %
        (500, 10_000_000, 10_600_000, "T3"),  # +6 %
        (350, 1_000_000, 1_050_000, "T4"),  # +5 %
    ],
)
def test_each_tier_bids_its_share_over_the_price(sf, price, expected, tier):
    bid, label = auto_bid.tier_bid(sf=sf, price=price, remaining_cash=100_000_000)
    assert expected <= bid <= expected + J
    assert tier in label


@pytest.mark.parametrize("sf", [910, 620, 500, 350])
def test_no_tier_empties_the_wallet_when_short_of_cash(sf):
    """No tier bids the whole wallet any more. Every tier's bid comes back
    whole and the caller skips it for lack of cash — the market loses an
    auction, the squad keeps its money."""
    cash = 10_100_000
    bid, label = auto_bid.tier_bid(sf=sf, price=10_000_000, remaining_cash=cash)
    assert bid > cash
    assert "todo el saldo" not in label


@pytest.mark.parametrize("sf", [910, 620])
def test_a_wallet_below_the_price_is_not_bid_as_a_whole(sf):
    """The market takes no bid under the asking price, so a wallet that does
    not reach it is skipped rather than offered whole."""
    bid, label = auto_bid.tier_bid(sf=sf, price=8_000_000, remaining_cash=3_000_000)
    assert bid > 3_000_000
    assert "todo el saldo" not in label


def test_a_top_tier_with_no_cash_is_left_to_the_caller():
    bid, _ = auto_bid.tier_bid(sf=850, price=10_000_000, remaining_cash=0)
    assert bid > 0


def test_tier_below_floor_returns_none():
    """SF < 300 → skip (T4 floor, inclusive)."""
    bid, reason = auto_bid.tier_bid(sf=299, price=1_000_000, remaining_cash=50_000_000)
    assert bid is None
    assert "300" in reason


@pytest.mark.parametrize(
    "sf,expected_band",
    [
        (701, "T1"),
        (700, "T1"),  # 700 inclusive — lands in T1, not T2
        (699, "T2"),
        (551, "T2"),
        (550, "T2"),  # 550 inclusive — T2, not T3
        (549, "T3"),
        (401, "T3"),
        (400, "T3"),  # 400 inclusive — T3, not T4 (user-requested boundary)
        (399, "T4"),
        (301, "T4"),
        (300, "T4"),  # 300 inclusive — T4, not skip
        (299, None),  # below T4 floor → skip
    ],
)
def test_tier_boundaries(sf, expected_band):
    """Pin the boundary semantics: thresholds are inclusive on the lower
    end (`>=`). A player at exactly TIER_X_MIN lands in that tier."""
    bid, label = auto_bid.tier_bid(sf=sf, price=1_000_000, remaining_cash=50_000_000)
    if expected_band is None:
        assert bid is None
    else:
        assert expected_band in label


def test_tier_jitter_is_within_advertised_range():
    """Sample the jitter empirically; it must never escape [0, BID_JITTER_MAX].
    SF 500 at 3M is T3: 3M × 1.06 = 3.18M nominal."""
    seen = set()
    for _ in range(500):
        bid, _ = auto_bid.tier_bid(sf=500, price=3_000_000, remaining_cash=50_000_000)
        seen.add(bid - 3_180_000)
    assert all(0 <= delta <= J for delta in seen)
    assert len(seen) > 10


# --- _build_candidates ----------------------------------------------------


def _bw(player_id, name, price):
    return {"id": player_id, "name": name, "price": price}


def _sale(player_id, user=None):
    sale = {"player": {"id": player_id}}
    if user is not None:
        sale["user"] = user
    return sale


def _jp_with_sf(name, sf):
    return {"name": name, "slug": name.lower(), "predict": [{"type": 2, "rate": sf}]}


def test_build_candidates_drops_user_listings_and_unmatched_players():
    market = [
        _sale(1),  # daily-market (computer-owned) → kept
        _sale(2, user={"id": 999}),  # user listing → dropped
        _sale(3),  # daily-market but no JP match → kept with sf=0
        _sale(4),  # daily-market but missing from biwenger_players → dropped
    ]
    biwenger_players = {
        1: _bw(1, "Vinicius", 10_000_000),
        3: _bw(3, "Unknown", 1_000_000),
    }
    jp_index = {
        "by_name": {"vinicius": _jp_with_sf("Vinicius", 900)},
        "by_slug": {"vinicius": _jp_with_sf("Vinicius", 900)},
    }
    candidates = auto_bid._build_candidates(market, biwenger_players, jp_index)
    ids = [c["player_id"] for c in candidates]
    assert ids == [1, 3]  # sorted SF desc (900, 0)
    assert candidates[0]["sf"] == 900
    assert candidates[1]["sf"] == 0


def test_build_candidates_keeps_valid_after_unmatched_player():
    """An unmatched player mid-list is skipped without aborting the scan: a
    valid candidate *after* it still makes the cut. Guards the `continue`
    against being weakened to a `break` (which would drop later actionable
    rows the moment one player is missing from the Biwenger map)."""
    market = [_sale(1), _sale(2)]  # id 1 absent from the map, id 2 present
    biwenger_players = {2: _bw(2, "Valid", 1_000_000)}
    jp = {"by_name": {"valid": _jp_with_sf("Valid", 500)}, "by_slug": {}}
    candidates = auto_bid._build_candidates(market, biwenger_players, jp)
    assert [c["player_id"] for c in candidates] == [2]


def test_build_candidates_sorts_by_sf_descending():
    market = [_sale(i) for i in (10, 20, 30)]
    biwenger_players = {i: _bw(i, f"P{i}", 1_000_000) for i in (10, 20, 30)}
    jp = {
        "by_name": {
            "p10": _jp_with_sf("P10", 500),
            "p20": _jp_with_sf("P20", 900),
            "p30": _jp_with_sf("P30", 700),
        },
        "by_slug": {},
    }
    candidates = auto_bid._build_candidates(market, biwenger_players, jp)
    assert [c["player_id"] for c in candidates] == [20, 30, 10]


# --- _format_telegram_text -----------------------------------------------


def test_format_telegram_text_renders_placed_skipped_and_totals():
    placed = [
        {"name": "Vinicius", "bid": 30_000_000, "tier_label": "T1 all-in (SF 910)"},
        {
            "name": "Lewandowski",
            "bid": 13_000_000,
            "tier_label": "T2 precio+5M (SF 620)",
        },
    ]
    skipped = [
        {
            "name": "Bellingham",
            "kind": "no_cash",
            "sf": 650,
            "tier_label": "T2 (SF 650)",
            "bid": 14_000_000,
            "cash": 3_000_000,
        },
    ]
    text = auto_bid._format_telegram_text(
        day="2026-05-23",
        placed=placed,
        skipped=skipped,
        total_bid=43_000_000,
        remaining_cash=3_000_000,
    )
    assert "Vinicius" in text
    assert "30.000.000 €" in text
    assert "Lewandowski" in text
    assert "Bellingham" in text
    assert "Total pujado: <b>43.000.000 €</b>" in text
    assert "Cash restante: <b>3.000.000 €</b>" in text


def test_a_digest_run_that_bids_nothing_is_one_line():
    skipped = [
        {
            "name": "Copete",
            "kind": "no_cash",
            "sf": 430,
            "tier_label": "T3",
            "bid": 1_791_730,
            "cash": 243_355,
        },
        {"name": "Loureiro", "kind": "tier_low", "reason": "SF 276 < 300"},
        {"name": "Padilla", "kind": "second_keeper", "keeper": "Ryan"},
        {"name": "Juanmi", "kind": "unavailable", "sf": 2},
    ]
    text = auto_bid._format_telegram_text(
        day="2026-12-03",
        placed=[],
        skipped=skipped,
        total_bid=0,
        remaining_cash=243_355,
        brief=True,
    )
    assert text == (
        "💸 <b>Pujas</b>: ninguna. <b>Copete</b> no cabe en el saldo: puja desde"
        " 1.791.730 €, tienes 243.355 €. 3 más descartados."
    )


def _brief(skipped, candidates):
    return auto_bid._format_telegram_text(
        day="2026-12-03",
        placed=[],
        skipped=skipped,
        total_bid=0,
        remaining_cash=243_355,
        brief=True,
        candidates=candidates,
    )


def test_a_digest_run_that_bids_nothing_says_how_many_it_looked_at():
    low = {"name": "Loureiro", "kind": "tier_low", "reason": "SF 276 < 300"}
    assert _brief([low, low], 15) == (
        "💸 <b>Pujas</b>: ninguna (15 mirados, 2 descartados)."
    )
    assert _brief([], 0) == ("💸 <b>Pujas</b>: ninguna. Sin candidatos en el mercado.")


def test_a_digest_run_with_a_bid_already_waiting_does_not_say_there_is_none():
    waiting = {"name": "Gavi", "kind": "already_bid"}
    assert _brief([waiting], 4) == (
        "💸 <b>Pujas</b>: ninguna nueva, 1 ya puesta (4 mirados, 0 descartados)."
    )


def test_a_digest_run_whose_bids_biwenger_refused_warns():
    refused = [
        {"name": "Gavi", "kind": "biwenger_reject"},
        {"name": "A<b", "kind": "biwenger_reject"},
        {"name": "Loureiro", "kind": "tier_low", "reason": "SF 276 < 300"},
    ]
    assert _brief(refused, 9) == (
        "⚠️ <b>Pujas</b>: ninguna. Biwenger rechazó las pujas por <b>Gavi</b> y"
        " <b>A&lt;b</b>. 1 más descartado."
    )


def _left_out_for_cash(player_id, name):
    return {
        "player_id": player_id,
        "name": name,
        "kind": "no_cash",
        "sf": 450,
        "tier_label": "T3 +6% (SF 450)",
        "bid": 3_200_000,
        "cash": 2_400_000,
    }


def test_the_trader_s_bid_is_named_beside_the_player_cash_left_out():
    """Auto-bid never bids above the cash and the trader may: without its bid
    the summary reads as if nobody bid for him."""
    skipped = [_left_out_for_cash(5, "Casillas"), _left_out_for_cash(6, "Pedri")]
    report = {
        "day": "2026-10-05",
        "skipped": skipped,
        "total_bid": 0,
        "remaining_cash": 2_400_000,
        "brief": True,
        "trader_bids": {5: 3_000_000, 9: 1_000_000},
    }
    placed = [{"name": "Raúl", "bid": 1_100_000, "tier_label": "T3"}]
    full = auto_bid._format_telegram_text(placed=placed, **report).splitlines()
    casillas = next(line for line in full if "Casillas" in line)
    pedri = next(line for line in full if "Pedri" in line)
    assert casillas.endswith("el mercado automático sí puja: <b>3.000.000 €</b>")
    assert "mercado automático" not in pedri

    line = auto_bid._format_telegram_text(placed=[], **report)
    assert (
        "Por <b>Casillas</b> el mercado automático sí puja: <b>3.000.000 €</b>." in line
    )
    assert "Por <b>Pedri</b>" not in line


def test_a_digest_run_that_bids_keeps_the_full_summary():
    placed = [{"name": "Copete", "bid": 1_000_000, "tier_label": "T3"}]
    text = auto_bid._format_telegram_text(
        day="2026-12-03",
        placed=placed,
        skipped=[],
        total_bid=1_000_000,
        remaining_cash=0,
        brief=True,
    )
    assert "Pujas automáticas en el mercado" in text and "✅ Pujado" in text


def test_format_telegram_text_no_cash_skip_shows_sf_and_tier():
    """The whole point of `kind=no_cash`: the user can tell what a richer
    wallet would have grabbed. Tier label + SF live in the skip line,
    and the icon is 💸 (not ⏭️) so it's visually distinct from a
    tier_low skip in the same message."""
    skipped = [
        {
            "name": "Bellingham",
            "kind": "no_cash",
            "sf": 650,
            "tier_label": "T2 (SF 650)",
            "bid": 14_000_000,
            "cash": 3_000_000,
        }
    ]
    text = auto_bid._format_telegram_text(
        day="2026-05-23",
        placed=[],
        skipped=skipped,
        total_bid=0,
        remaining_cash=3_000_000,
    )
    assert "💸 Sin pasta para <b>Bellingham</b>" in text
    assert "T2 (SF 650)" in text
    # `>` gets HTML-escaped to `&gt;` so Telegram's HTML parser doesn't
    # read it as a tag start (this is the 2026-05-24 regression).
    assert "puja 14.000.000 € &gt; cash 3.000.000 €" in text


def test_format_telegram_text_renders_each_skip_kind_with_own_icon():
    """Every kind branch renders a distinct icon. tier_low keeps the
    legacy ⏭️ + bare reason so a SF 280 skip still looks unchanged."""
    skipped = [
        {"name": "AlreadyBid", "kind": "already_bid"},
        {"name": "Reject", "kind": "biwenger_reject"},
        {"name": "LowTier", "kind": "tier_low", "sf": 280, "reason": "SF 280 < 300"},
    ]
    text = auto_bid._format_telegram_text(
        day="2026-05-23",
        placed=[],
        skipped=skipped,
        total_bid=0,
        remaining_cash=1_000_000,
    )
    assert "🔁 Ya pujado <b>AlreadyBid</b>" in text
    assert "⚠️ Biwenger rechazó <b>Reject</b>" in text
    assert "⏭️ Saltado <b>LowTier</b> (SF 280 &lt; 300)" in text


def test_format_telegram_text_html_escapes_user_content():
    """Regression for the 2026-05-24 silent fail: a skip reason like
    `"bid 1.000.000 € > cash 500.000 €"` contains a literal `>` which
    Telegram's HTML parser reads as a tag start → 400 Bad Request →
    the whole message is dropped. Every dynamic value must be escaped."""
    placed = [
        {
            # Name with `<` and `&` — the kind of edge case real-world
            # data can include.
            "name": "<Player & Co>",
            "bid": 1_000_000,
            "tier_label": "T3 precio+2M (SF 500)",
        }
    ]
    skipped = [
        {
            "name": "Bellingham",
            "kind": "no_cash",
            "sf": 650,
            # Tier label is rendered as-is; if it ever carries `<` or `&`
            # the escape must catch it.
            "tier_label": "T2 (SF 650)",
            "bid": 14_000_000,
            "cash": 3_000_000,
        }
    ]
    text = auto_bid._format_telegram_text(
        day="2026-05-24",
        placed=placed,
        skipped=skipped,
        total_bid=1_000_000,
        remaining_cash=3_000_000,
    )
    # Raw user-controlled `<`, `>`, `&` must NOT appear anywhere outside
    # of our intentional `<b>...</b>` wrappers.
    assert "&lt;Player &amp; Co&gt;" in text
    # `>` inside the no_cash line is the literal "bid > cash" separator.
    assert "puja 14.000.000 € &gt; cash 3.000.000 €" in text
    assert text.count("<b>") == text.count("</b>")  # balanced template tags
    assert "> cash" not in text  # no unescaped `>` left in the payload


def test_format_telegram_text_handles_no_candidates():
    text = auto_bid._format_telegram_text(
        day="2026-05-23",
        placed=[],
        skipped=[],
        total_bid=0,
        remaining_cash=10_000_000,
    )
    assert "Sin candidatos" in text
    assert "auto_bid_log/2026-05-23" in text


# --- run_auto_bid (end-to-end with mocks) --------------------------------


def _patches(target):
    return f"packages.biwenger_tools.api.logic.auto_bid.{target}"


@pytest.fixture
def run_env():
    """Pre-baked collaborator doubles for `run_auto_bid`.

    Use as: `run_env(market_players=..., biwenger_players=..., jp_players=...,
    cash=..., already_bid_ids=..., bid_side_effect=..., telegram=...)`. Yields
    `(biwenger_mock, send_mock)` after wiring every external dependency.
    """
    from contextlib import ExitStack

    def _enter(
        *,
        market_players,
        biwenger_players,
        jp_players,
        cash,
        already_bid_ids=None,
        bid_side_effect=None,
        telegram=True,
        squad=None,
        oraculo_index=None,
        pending_bids=None,
        price_history=None,
        round_data=None,
        board=None,
        round_league=None,
    ):
        stack = ExitStack()
        stack.enter_context(
            patch(
                _patches("price_history_store.recent"),
                return_value=list(price_history or []),
            )
        )
        mock_cfg = stack.enter_context(patch(_patches("config")))
        # `build_context()` returns the full orchestration context — patch
        # it once and feed a mock-Biwenger through. Beats patching the four
        # individual JP / Biwenger setup calls separately.
        biwenger = MagicMock()
        from packages.biwenger_tools.api.logic.orchestration import (
            OrchestratorContext,
        )
        from packages.biwenger_tools.api.logic.player_matching import build_jp_index

        ctx = OrchestratorContext(
            biwenger=biwenger,
            biwenger_players=biwenger_players,
            jp_index=build_jp_index(jp_players),
            oraculo_index=oraculo_index,
        )
        stack.enter_context(patch(_patches("build_context"), return_value=ctx))
        stack.enter_context(
            patch(
                _patches("_already_bid_ids"),
                return_value=set(already_bid_ids or []),
            )
        )
        stack.enter_context(patch(_patches("_log_bid")))
        stack.enter_context(patch(_patches("_snapshot_market")))
        stack.enter_context(patch(_patches("_contenders"), return_value={}))
        # Pin jitter to 0 so the run-level assertions can stay on exact euros.
        # The jitter behaviour itself is covered by the tier_bid-level tests.
        stack.enter_context(patch(_patches("_jitter"), return_value=0))
        mock_send = stack.enter_context(
            patch(_patches("send_telegram_message_or_raise"))
        )

        mock_cfg.MARKET_URL = "x"
        mock_cfg.USER_SQUAD_URL = "x"
        mock_cfg.TELEGRAM_BOT_TOKEN = "tok" if telegram else ""
        mock_cfg.TELEGRAM_CHAT_ID = "chat" if telegram else ""
        mock_cfg.MAX_PLAYERS_PER_CLUB = 3

        biwenger.get_market_players.return_value = market_players
        # Default to an empty squad: the depth guard is exercised by its
        # own tests, and a MagicMock here would make every other test log
        # a swallowed TypeError from `build_squad_rows`.
        biwenger.get_manager_squad.return_value = squad or []
        biwenger.get_account_state.return_value = {"cash": cash, "max_bid": cash}
        biwenger.get_my_pending_bids.return_value = pending_bids or []
        biwenger.get_round.return_value = round_data or {}
        biwenger.get_board_messages.return_value = {"data": board or []}
        biwenger.get_round_league.return_value = round_league or {}
        biwenger.user_id = 7
        if bid_side_effect is not None:
            biwenger.place_market_bid.side_effect = bid_side_effect
        else:
            biwenger.place_market_bid.return_value = {
                "id": 999,
                "status": "waiting",
            }
        return biwenger, mock_send, stack

    with ExitStack() as outer:

        def factory(**kwargs):
            biwenger, mock_send, stack = _enter(**kwargs)
            # Defer cleanup to the outer stack so the test can call the factory
            # once and read the mocks without leaking patches.
            outer.callback(stack.close)
            return biwenger, mock_send

        yield factory


def test_run_auto_bid_places_tiered_bids_and_stops_when_cash_runs_out(run_env):
    """Realistic end-to-end: 3 candidates. The T1 bid (12M × 1.15 = 13.8M)
    leaves 1.2M, which covers neither Lewa's T2 bid (8.64M) nor Pedri's T3
    bid (3.15M), so both are skipped for cash."""
    market = [_sale(1), _sale(2), _sale(3)]
    biwenger_players = {
        1: _bw(1, "Vinicius", 12_000_000),
        2: _bw(2, "Lewa", 8_000_000),
        3: _bw(3, "Pedri", 3_000_000),
    }
    jp_players = [
        _jp_with_sf("Vinicius", 910),
        _jp_with_sf("Lewa", 620),
        _jp_with_sf("Pedri", 500),
    ]
    biwenger, mock_send = run_env(
        market_players=market,
        biwenger_players=biwenger_players,
        jp_players=jp_players,
        cash=15_000_000,
    )
    result = auto_bid.run_auto_bid()

    biwenger.place_market_bid.assert_called_once_with(player_id=1, amount=13_800_000)
    assert result["bid_count"] == 1
    assert result["total_bid_eur"] == 13_800_000
    assert result["remaining_cash_eur"] == 1_200_000
    assert result["skipped_count"] == 2  # Lewa + Pedri don't fit
    assert result["sent"] == 1
    mock_send.assert_called_once()


def test_a_player_falling_two_days_is_bid_his_price_and_a_crumb(run_env):
    """A falling player keeps falling (86 % of a 10-day cut), and the tier's
    share bought Joan García and Koski on the way down, ~20 % lost each. He
    is bid his price plus `FALLING_OVERBID`, never the bare price: a bid at
    exactly the value is what everyone else bids."""
    market = [_sale(1)]
    biwenger_players = {1: _bw(1, "Vinicius", 12_000_000)}
    biwenger, _ = run_env(
        market_players=market,
        biwenger_players=biwenger_players,
        jp_players=[_jp_with_sf("Vinicius", 910)],
        cash=20_000_000,
        price_history=[{1: 12_400_000}, {1: 12_200_000}],
    )
    auto_bid.run_auto_bid()

    biwenger.place_market_bid.assert_called_once_with(player_id=1, amount=12_120_000)


def test_one_day_down_is_not_a_fall(run_env):
    market = [_sale(1)]
    biwenger_players = {1: _bw(1, "Vinicius", 12_000_000)}
    biwenger, _ = run_env(
        market_players=market,
        biwenger_players=biwenger_players,
        jp_players=[_jp_with_sf("Vinicius", 910)],
        cash=20_000_000,
        price_history=[{1: 11_900_000}, {1: 12_200_000}],
    )
    auto_bid.run_auto_bid()

    biwenger.place_market_bid.assert_called_once_with(player_id=1, amount=13_800_000)


def test_a_retry_does_not_count_today_twice(run_env):
    """The trader stores today's prices after auto-bid runs; on a retried
    digest they are already there, and adding them again would read as a flat
    day and hide the fall."""
    market = [_sale(1)]
    biwenger_players = {1: _bw(1, "Vinicius", 12_000_000)}
    biwenger, _ = run_env(
        market_players=market,
        biwenger_players=biwenger_players,
        jp_players=[_jp_with_sf("Vinicius", 910)],
        cash=20_000_000,
        price_history=[{1: 12_400_000}, {1: 12_200_000}, {1: 12_000_000}],
    )
    auto_bid.run_auto_bid()

    biwenger.place_market_bid.assert_called_once_with(player_id=1, amount=12_120_000)


def test_no_price_history_bids_the_tier_as_before(run_env):
    market = [_sale(1)]
    biwenger_players = {1: _bw(1, "Vinicius", 12_000_000)}
    biwenger, _ = run_env(
        market_players=market,
        biwenger_players=biwenger_players,
        jp_players=[_jp_with_sf("Vinicius", 910)],
        cash=20_000_000,
    )
    with patch(
        _patches("price_history_store.recent"), side_effect=RuntimeError("down")
    ):
        auto_bid.run_auto_bid()

    biwenger.place_market_bid.assert_called_once_with(player_id=1, amount=13_800_000)


def test_tier_bid_names_the_fall():
    with patch.object(auto_bid, "_jitter", return_value=0):
        amount, label = auto_bid.tier_bid(910, 10_000_000, 50_000_000, falls=3)
    assert amount == 10_100_000
    assert "cae 3 días" in label


_CLOSED_ROUND = {"id": 4910, "games": [{"status": "finished"}, {"status": "finished"}]}
_ROUND_12 = {
    "league": {
        "settings": {"bonusPoint": 75_000},
        "standings": [
            {"id": 1, "lineup": {"points": 90}},
            {"id": 7, "lineup": {"points": 43}},
        ],
    }
}


def test_a_closed_round_not_yet_paid_counts_its_prize_as_cash(run_env):
    """The round's prize lands hours after the last match, before tomorrow's
    07:00 settles any bid placed now: 9/11, Aubameyang skipped at 9.6 M with
    4.25 M free and ~6.6 M due that afternoon."""
    market = [_sale(1)]
    biwenger, mock_send = run_env(
        market_players=market,
        biwenger_players={1: _bw(1, "Vinicius", 12_000_000)},
        jp_players=[_jp_with_sf("Vinicius", 910)],
        cash=10_000_000,
        round_data=_CLOSED_ROUND,
        round_league=_ROUND_12,
    )
    result = auto_bid.run_auto_bid()

    biwenger.place_market_bid.assert_called_once_with(player_id=1, amount=13_800_000)
    assert result["pending_prize_eur"] == 90 * 75_000
    assert "premio" in mock_send.call_args.kwargs["text"]


def test_a_round_that_ended_days_ago_adds_nothing_whatever_the_board_shows(run_env):
    """The board read is one page: in a break its payout scrolls off it while
    the round is still the current one, and the prize must not count twice."""
    import time as _time

    long_ago = _time.time() - 3 * 24 * 3600
    biwenger, _ = run_env(
        market_players=[_sale(1)],
        biwenger_players={1: _bw(1, "Vinicius", 12_000_000)},
        jp_players=[_jp_with_sf("Vinicius", 910)],
        cash=10_000_000,
        round_data={
            "id": 4910,
            "games": [
                {"status": "finished", "date": long_ago - 3600},
                {"status": "finished", "date": long_ago},
            ],
        },
        round_league=_ROUND_12,
    )
    result = auto_bid.run_auto_bid()

    assert result["pending_prize_eur"] == 0


def test_a_split_matchday_paid_under_its_other_id_adds_nothing(run_env):
    """J8's last game is 5202, "(aplazada)"; the league pays the matchday
    once, and the board may stamp it with 4906."""
    biwenger, _ = run_env(
        market_players=[_sale(1)],
        biwenger_players={1: _bw(1, "Vinicius", 12_000_000)},
        jp_players=[_jp_with_sf("Vinicius", 910)],
        cash=10_000_000,
        round_data={
            "id": 5202,
            "name": "Jornada 8 (aplazada)",
            "games": [{"status": "finished"}],
            "season": {
                "rounds": [
                    {"id": 4906, "name": "Jornada 8"},
                    {"id": 5202, "name": "Jornada 8 (aplazada)"},
                ]
            },
        },
        board=[{"type": "roundFinished", "content": {"round": {"id": 4906}}}],
        round_league=_ROUND_12,
    )
    result = auto_bid.run_auto_bid()

    assert result["pending_prize_eur"] == 0


def test_a_paid_round_or_one_still_playing_adds_nothing(run_env):
    for round_data, board in (
        (
            _CLOSED_ROUND,
            [{"type": "roundFinished", "content": {"round": {"id": 4910}}}],
        ),
        ({"id": 4910, "games": [{"status": "finished"}, {"status": "pending"}]}, []),
    ):
        biwenger, _ = run_env(
            market_players=[_sale(1)],
            biwenger_players={1: _bw(1, "Vinicius", 12_000_000)},
            jp_players=[_jp_with_sf("Vinicius", 910)],
            cash=10_000_000,
            round_data=round_data,
            board=board,
            round_league=_ROUND_12,
        )
        result = auto_bid.run_auto_bid()

        biwenger.place_market_bid.assert_not_called()
        assert result["pending_prize_eur"] == 0


def test_a_player_with_a_bid_already_waiting_is_not_bid_again(run_env):
    """After the trader's sales, auto-bid runs a second time; the trader's
    own bids that morning are not in auto-bid's log, and bidding again would
    replace the trader's price with a tier's."""
    biwenger, _ = run_env(
        market_players=[_sale(3)],
        biwenger_players={3: _bw(3, "Pedri", 3_000_000)},
        jp_players=[_jp_with_sf("Pedri", 500)],
        cash=10_000_000,
        pending_bids=[{"amount": 3_090_000, "requestedPlayers": [3]}],
    )
    result = auto_bid.run_auto_bid()

    biwenger.place_market_bid.assert_not_called()
    assert result["skipped_count"] == 1


def test_cash_already_promised_to_waiting_bids_is_not_bid_again(run_env):
    """Biwenger leaves waiting bids in the balance. A duplicate delivery of the
    digest read the full balance again and bid it a second time, so the bids
    waiting on the market come off the cash before the ladder starts."""
    market = [_sale(3)]
    biwenger_players = {3: _bw(3, "Pedri", 3_000_000)}
    jp_players = [_jp_with_sf("Pedri", 500)]
    biwenger, _ = run_env(
        market_players=market,
        biwenger_players=biwenger_players,
        jp_players=jp_players,
        cash=5_000_000,
        pending_bids=[{"amount": 3_000_000, "requestedPlayers": [99]}],
    )
    result = auto_bid.run_auto_bid()

    biwenger.place_market_bid.assert_not_called()
    assert result["remaining_cash_eur"] == 2_000_000


def test_run_auto_bid_first_too_expensive_does_not_block_cheaper_next(run_env):
    """Edge case the user asked about: 3 candidates by SF desc, the
    most expensive is unaffordable but the next one fits — the loop
    must keep going and bid the second one. Without the `continue` on
    `target_bid > remaining_cash`, the whole batch would be aborted.

    Setup:
    - cash = 5M.
    - P1 (SF 650, price 8M) → T2 bid 8.64M → no_cash skip.
    - P2 (SF 620, price 2M) → T2 bid 2.16M → placed.
    - P3 (SF 280) → tier_low skip (below SF 300 floor, but >200 so it
      lands in the summary).
    """
    market = [_sale(1), _sale(2), _sale(3)]
    biwenger_players = {
        1: _bw(1, "Expensive", 8_000_000),
        2: _bw(2, "Cheaper", 2_000_000),
        3: _bw(3, "LowSf", 500_000),
    }
    jp_players = [
        _jp_with_sf("Expensive", 650),
        _jp_with_sf("Cheaper", 620),
        _jp_with_sf("LowSf", 280),
    ]
    biwenger, mock_send = run_env(
        market_players=market,
        biwenger_players=biwenger_players,
        jp_players=jp_players,
        cash=5_000_000,
    )
    result = auto_bid.run_auto_bid()

    # Only the cheaper player gets a bid. The expensive one is skipped
    # by budget; the low-SF one is skipped by tier floor.
    biwenger.place_market_bid.assert_called_once_with(player_id=2, amount=2_160_000)
    assert result["bid_count"] == 1
    assert result["skipped_count"] == 2

    # Telegram message must visually distinguish the two skips: 💸 for
    # the budget skip (with SF + tier), ⏭️ for the irrelevant skip.
    text = mock_send.call_args.kwargs["text"]
    assert "💸 Sin pasta para <b>Expensive</b>" in text
    assert "T2 +8% (SF 650)" in text
    assert "⏭️ Saltado <b>LowSf</b>" in text


def test_run_auto_bid_sf_200_boundary_for_summary_line(run_env):
    """Boundary: a below-floor miss is surfaced in the summary only for
    SF > 200 (borderline-interesting), so SF exactly 200 is silently dropped
    to keep the message short while SF 201 shows up. Pins the `>` against a
    `>=` slip."""
    biwenger_players = {1: _bw(1, "Edge", 1_000_000)}
    for sf, expected_skips in ((200, 0), (201, 1)):
        biwenger, _ = run_env(
            market_players=[_sale(1)],
            biwenger_players=biwenger_players,
            jp_players=[_jp_with_sf("Edge", sf)],
            cash=30_000_000,
        )
        result = auto_bid.run_auto_bid()
        assert result["bid_count"] == 0
        assert result["skipped_count"] == expected_skips, f"SF {sf}"


def test_run_auto_bid_zero_account_cash_places_no_bid(run_env):
    """The account-state cash fallback (`get("cash") or 0`): a zero/falsy cash
    must resolve to 0, so any target is skipped for no_cash rather
    than bidding a stray euro off a `or 1`-style slip."""
    biwenger, _ = run_env(
        market_players=[_sale(1)],
        biwenger_players={1: _bw(1, "Star", 5_000_000)},
        jp_players=[_jp_with_sf("Star", 910)],
        cash=0,
    )
    result = auto_bid.run_auto_bid()

    biwenger.place_market_bid.assert_not_called()
    assert result["bid_count"] == 0
    assert result["skipped_count"] == 1  # no_cash


def test_run_auto_bid_skips_already_bid_today(run_env):
    """Cloud Scheduler retry on 5xx: the player already in today's log is
    not re-bid even though they still match the tier rule."""
    market = [_sale(1)]
    biwenger_players = {1: _bw(1, "Vinicius", 5_000_000)}
    jp_players = [_jp_with_sf("Vinicius", 910)]
    biwenger, _ = run_env(
        market_players=market,
        biwenger_players=biwenger_players,
        jp_players=jp_players,
        cash=30_000_000,
        already_bid_ids={1},
    )
    result = auto_bid.run_auto_bid()

    biwenger.place_market_bid.assert_not_called()
    assert result["bid_count"] == 0
    assert result["skipped_count"] == 1


def test_run_auto_bid_continues_when_biwenger_rejects_a_bid(run_env):
    """A 4xx on one bid must not abort the loop — the next candidate still
    gets its chance. Mirrors set_lineup's "log + continue" stance.

    Both candidates are SF 620 at price 1M → T2 bid = 1M × 1.08 = 1.08M."""
    market = [_sale(1), _sale(2)]
    biwenger_players = {
        1: _bw(1, "Vinicius", 1_000_000),
        2: _bw(2, "Lewa", 1_000_000),
    }
    jp_players = [
        _jp_with_sf("Vinicius", 620),  # T2 → bid 1.08M
        _jp_with_sf("Lewa", 620),  # T2 → bid 1.08M
    ]
    err = requests.HTTPError("409 conflict", response=MagicMock(status_code=409))
    biwenger, _ = run_env(
        market_players=market,
        biwenger_players=biwenger_players,
        jp_players=jp_players,
        cash=30_000_000,
        bid_side_effect=[err, {"id": 1, "status": "waiting"}],
    )
    result = auto_bid.run_auto_bid()

    assert biwenger.place_market_bid.call_count == 2
    assert result["bid_count"] == 1  # Vinicius rejected, Lewa accepted
    assert result["skipped_count"] == 1
    # Cash only decremented by the successful 1.08M bid (jitter pinned to 0
    # in run_env, so the math is exact here).
    assert result["remaining_cash_eur"] == 30_000_000 - 1_080_000


@pytest.mark.parametrize(
    "lost",
    [
        requests.exceptions.ReadTimeout(),
        requests.HTTPError("503", response=MagicMock(status_code=503)),
    ],
)
def test_a_bid_with_no_answer_keeps_its_money_aside(run_env, lost):
    """It may have gone in: the next one must not count on that cash."""
    run_env(
        market_players=[_sale(1)],
        biwenger_players={1: _bw(1, "Vinicius", 1_000_000)},
        jp_players=[_jp_with_sf("Vinicius", 620)],
        cash=30_000_000,
        bid_side_effect=[lost],
    )
    result = auto_bid.run_auto_bid()
    assert result["bid_count"] == 0
    assert result["remaining_cash_eur"] == 30_000_000 - 1_080_000


def test_run_auto_bid_skips_send_when_telegram_creds_missing(run_env):
    """No bot token → no Telegram call (still returns full summary)."""
    market = [_sale(1)]
    biwenger_players = {1: _bw(1, "Vinicius", 5_000_000)}
    jp_players = [_jp_with_sf("Vinicius", 910)]
    _, mock_send = run_env(
        market_players=market,
        biwenger_players=biwenger_players,
        jp_players=jp_players,
        cash=30_000_000,
        telegram=False,
    )
    result = auto_bid.run_auto_bid()

    mock_send.assert_not_called()
    assert result["sent"] == 0
    assert result["bid_count"] == 1


def test_run_auto_bid_raises_when_telegram_send_fails(run_env):
    """Regression for the silent fail: when Telegram refuses the summary
    (4xx parse error → `send_telegram_message_or_raise` raises
    TelegramDeliveryError), `run_auto_bid` must let it propagate so the
    route returns 500 and the bot can surface the failure to the user.
    Otherwise "⏳ procesando…" hangs forever and the user is blind."""
    from core.sdk.telegram import TelegramDeliveryError

    market = [_sale(1)]
    biwenger_players = {1: _bw(1, "Vinicius", 5_000_000)}
    jp_players = [_jp_with_sf("Vinicius", 910)]
    _, mock_send = run_env(
        market_players=market,
        biwenger_players=biwenger_players,
        jp_players=jp_players,
        cash=30_000_000,
    )
    # Bids will have been placed by the time we hit the notify step —
    # the Firestore log keeps the audit trail.
    mock_send.side_effect = TelegramDeliveryError("delivery failed")

    with pytest.raises(TelegramDeliveryError):
        auto_bid.run_auto_bid()

    mock_send.assert_called_once()


# --- _log_bid + _already_bid_ids smoke -----------------------------------


def test_already_bid_ids_returns_empty_set_on_firestore_error():
    """Defensive: a Firestore outage must not stop the run silently. We
    return an empty dedup set (worst case: a rare double-bid on a retry)
    rather than skip every candidate."""
    with patch(
        _patches("firestore.list_documents"),
        side_effect=RuntimeError("firestore down"),
    ):
        assert auto_bid._already_bid_ids("2026-05-23") == set()


def test_log_bid_writes_expected_document():
    """`_log_bid` must persist the player id (as doc id) plus bid metadata
    so a retry can deduplicate against it."""
    candidate = {"player_id": 42, "name": "Vinicius", "sf": 910, "price": 12_000_000}
    offer = {"id": 99, "status": "waiting"}
    with patch.object(auto_bid.firestore, "set_document") as mock_set:
        auto_bid._log_bid("2026-05-23", candidate, 30_000_000, offer)
    assert mock_set.call_count == 1
    call_args = mock_set.call_args
    collection_path = call_args.args[0]
    doc_id = call_args.args[1]
    payload = call_args.args[2]
    assert collection_path == "auto_bid_log/2026-05-23/bids"
    assert doc_id == "42"
    assert payload["player_id"] == 42
    assert payload["name"] == "Vinicius"
    assert payload["bid"] == 30_000_000
    assert payload["offer_id"] == 99
    assert payload["status"] == "waiting"
    assert "created_at" in payload
    # Firestore TTL contract: expires_at must be exactly _LOG_TTL_DAYS in the
    # future, so the TTL policy on the `bids` collection-group gardens the
    # docs after the chosen retention window.
    from datetime import datetime, timedelta

    expires = payload["expires_at"]
    created = datetime.fromisoformat(payload["created_at"])
    assert expires - created == timedelta(days=auto_bid._LOG_TTL_DAYS)


# Quiet unused import warning when running just this file.
_ = MagicMock


# --- Suplentes: availability + squad depth guards -------------------------


def _jp_bench(name, sf):
    """A JP entry with a high score whom JP leaves out of its projected XI."""
    jp = _jp_with_sf(name, sf)
    jp["nextMatch"] = {"status": "pending", "playerInLineup": False}
    return jp


def _jp_injured(name, sf):
    jp = _jp_with_sf(name, sf)
    jp["status"] = "injured"
    return jp


def test_build_candidates_flags_bench_and_unavailable_players():
    """The two states JP scores highly and the tier ladder could not see."""
    market = [_sale(1), _sale(2), _sale(3)]
    biwenger_players = {
        1: _bw(1, "Titular", 5_000_000),
        2: _bw(2, "Banquillo", 5_000_000),
        3: _bw(3, "Lesionado", 5_000_000),
    }
    jp = {
        "by_name": {
            "titular": _jp_with_sf("Titular", 850),
            "banquillo": _jp_bench("Banquillo", 850),
            "lesionado": _jp_injured("Lesionado", 850),
        },
        "by_slug": {},
    }
    by_id = {
        c["player_id"]: c
        for c in auto_bid._build_candidates(market, biwenger_players, jp)
    }
    assert by_id[1]["uncalled"] is False and by_id[1]["unavailable"] is False
    assert by_id[2]["uncalled"] is True
    assert by_id[3]["unavailable"] is True


def _jp_sanctioned(name, info):
    jp = _jp_with_sf(name, 0)
    jp["status"] = "sanctioned"
    jp["statusInfo"] = info
    jp["nextMatch"] = {"status": "finished", "playerInLineup": True}
    return jp


def _bw_with_output(player_id, name, price, points, games):
    return {**_bw(player_id, name, price), "points": points, "playedHome": games}


def test_a_player_out_for_a_card_is_valued_for_his_return():
    """Jornada Perfecta zeroes a player banned for a card; he misses one game,
    so he is valued at his points per game, weighted, and stays a candidate."""
    market = [_sale(1), _sale(2), _sale(3)]
    biwenger_players = {
        1: _bw_with_output(1, "Roja", 4_000_000, 84, 14),
        2: _bw_with_output(2, "Amarillas", 2_000_000, 40, 10),
        3: _bw_with_output(3, "Sancion", 2_000_000, 60, 10),
    }
    jp = {
        "by_name": {
            "roja": _jp_sanctioned("Roja", "Roja directa"),
            "amarillas": _jp_sanctioned("Amarillas", "Acumulación de amarillas"),
            "sancion": _jp_sanctioned("Sancion", ""),
        },
        "by_slug": {},
    }
    by_id = {
        c["player_id"]: c
        for c in auto_bid._build_candidates(market, biwenger_players, jp)
    }
    weight = auto_bid.SANCTION_RETURN_WEIGHT
    assert by_id[1]["unavailable"] is False
    assert by_id[1]["back_from_sanction"] is True
    assert by_id[1]["sf"] == round(6.0 * 100 * weight)
    assert by_id[2]["sf"] == round(4.0 * 100 * weight)
    # A ban Biwenger does not explain may be long: still unavailable.
    assert by_id[3]["unavailable"] is True
    assert by_id[3]["back_from_sanction"] is False


def test_a_returning_player_without_season_output_stays_unavailable():
    row = {
        "jp_player": _jp_sanctioned("Nuevo", "Roja directa"),
        "points_per_game": None,
    }
    assert auto_bid.back_from_sanction(row) is None


def test_a_returning_player_with_few_games_stays_unavailable():
    """One good game is not a points-per-game to pay a premium on."""
    market = [_sale(1)]
    biwenger_players = {1: _bw_with_output(1, "Debut", 3_000_000, 8, 1)}
    jp = {"by_name": {"debut": _jp_sanctioned("Debut", "Roja directa")}, "by_slug": {}}
    candidate = auto_bid._build_candidates(market, biwenger_players, jp)[0]
    assert candidate["unavailable"] is True
    assert candidate["back_from_sanction"] is False


def test_the_lineup_search_fields_a_returning_player():
    """The bench-depth check asks the lineup search; it must see him fit."""
    from packages.biwenger_tools.api.logic import lineup

    row = {
        "jp_player": _jp_sanctioned("Roja", "Roja directa"),
        "points_per_game": 6.0,
        "games": 14,
        "custom_prediction": 0,
    }
    assert lineup.projected_sf(row) == 0
    assert lineup.projected_sf(auto_bid.back_from_sanction(row)) > 0


def test_bid_sf_caps_a_benched_star_out_of_the_all_in_tier():
    """The expensive half of the bug: `tier_bid` reads one number, and JP
    gives a benched star a T1 number, and T1 pays the highest share."""
    candidate = {"sf": 850, "uncalled": True}
    priced, reason = auto_bid.bid_sf(candidate, would_be_bench=False)
    assert priced < auto_bid.TIER_T2_MIN
    assert "suplente" in reason
    bid, label = auto_bid.tier_bid(priced, 5_000_000, 30_000_000, label_sf=850)
    assert "T3" in label and "850" in label  # priced as depth, reported honestly
    assert bid < 30_000_000


def test_bid_sf_caps_a_signing_who_would_sit_on_our_bench():
    candidate = {"sf": 850, "uncalled": False}
    priced, reason = auto_bid.bid_sf(candidate, would_be_bench=True)
    assert priced < auto_bid.TIER_T2_MIN
    assert "tu plantilla" in reason


def test_bid_sf_leaves_a_real_signing_alone():
    candidate = {"sf": 850, "uncalled": False}
    assert auto_bid.bid_sf(candidate, would_be_bench=False) == (850, None)


def test_bid_sf_does_not_annotate_a_player_already_below_the_cap():
    """Clamping a T3 to T3 changes no bid; saying so would put a
    bewildering note on a bid that never moved."""
    candidate = {"sf": 450, "uncalled": True}
    assert auto_bid.bid_sf(candidate, would_be_bench=True) == (450, None)


def test_would_be_bench_needs_every_position_covered():
    """A versatile player needs one door open, not all of them."""
    # DEF is stacked, MID is not.
    by_pos = {2: [700] * 6, 3: [100] * 6}
    versatile = {"sf": 400, "position_id": 2, "alt_positions": [3]}
    assert auto_bid._would_be_bench(versatile, by_pos) is False
    pure_def = {"sf": 400, "position_id": 2, "alt_positions": []}
    assert auto_bid._would_be_bench(pure_def, by_pos) is True


def test_would_be_bench_is_false_when_the_position_is_thin():
    by_pos = {1: [700]}  # one keeper owned, slots say 2
    assert auto_bid._would_be_bench({"sf": 10, "position_id": 1}, by_pos) is False


def test_would_be_bench_is_false_without_a_position():
    """A signal we do not have must not suppress a bid."""
    assert auto_bid._would_be_bench({"sf": 800, "position_id": None}, {}) is False


def test_run_auto_bid_skips_the_injured_and_does_not_all_in_the_benched(run_env):
    """End-to-end: the wallet survives a market of high-SF non-players."""
    market = [_sale(1), _sale(2)]
    biwenger_players = {
        1: _bw(1, "Lesionado", 5_000_000),
        2: _bw(2, "Banquillo", 5_000_000),
    }
    jp_players = [_jp_injured("Lesionado", 900), _jp_bench("Banquillo", 900)]
    biwenger, mock_send = run_env(
        market_players=market,
        biwenger_players=biwenger_players,
        jp_players=jp_players,
        cash=30_000_000,
    )
    result = auto_bid.run_auto_bid()

    assert biwenger.place_market_bid.call_count == 1  # only the benched one
    bid = biwenger.place_market_bid.call_args.kwargs["amount"]
    assert bid == 5_300_000  # clamped to T3: 5M × 1.06
    assert result["remaining_cash_eur"] == 24_700_000
    text = mock_send.call_args.kwargs["text"]
    assert "🚑 No disponible" in text
    assert "rebajado" in text


# --- the market and the squad are measured with one ruler ------------------


def _oraculo_entry(name, slug, points):
    return {"playerName": name, "slug": slug, "predictedPoints": points, "chance": 90}


def _keeper(bw_id, name, price=1_000_000):
    return {"id": bw_id, "name": name, "position": 1, "price": price}


def test_the_market_and_the_squad_are_ranked_on_one_scale():
    """`_would_be_bench` compares a market candidate's projection against the
    squad's. Blending one side and not the other prices raw market numbers
    against blended squad ones, and every bid tilts the same way without
    anything in the output saying so.

    Raw JP ranks the candidate below both keepers already owned, so he is
    bench and no bid goes out. Oráculo rates him far above them; once both
    sides are blended he breaks into the depth chart.
    """
    entries = [
        _oraculo_entry("Newcomer", "newcomer-1", 9.0),
        _oraculo_entry("Owned A", "owned-a-2", 1.0),
        _oraculo_entry("Owned B", "owned-b-3", 0.9),
    ]
    oraculo_index = rows_mod.build_oraculo_index(entries)
    jp_index = build_jp_index(
        [
            {"name": n, "slug": s, "predict": [{"type": 2, "rate": r}]}
            for n, s, r in [
                ("Newcomer", "newcomer", 400),
                ("Owned A", "owned-a", 450),
                ("Owned B", "owned-b", 440),
            ]
        ]
    )
    biwenger_players = {
        1: _keeper(1, "Newcomer"),
        2: _keeper(2, "Owned A"),
        3: _keeper(3, "Owned B"),
    }
    scale = cp.build_scale(
        [
            {
                "oraculo_matched": True,
                "oraculo_points": pts,
                "jp_player": {"predict": [{"type": 2, "rate": rate}]},
            }
            for pts, rate in [(9.0, 500), (1.0, 300), (0.9, 290)]
        ]
    )

    squad = [{"id": 2}, {"id": 3}]
    market = [{"player": {"id": 1}}]

    raw_by_pos = auto_bid._squad_sf_by_position(
        rows_mod.build_squad_rows(squad, biwenger_players, jp_index)
    )
    raw = auto_bid._build_candidates(market, biwenger_players, jp_index)[0]
    assert auto_bid._would_be_bench(raw, raw_by_pos) is True

    blended_by_pos = auto_bid._squad_sf_by_position(
        rows_mod.build_squad_rows(
            squad,
            biwenger_players,
            jp_index,
            oraculo_index=oraculo_index,
            oraculo_scale=scale,
        )
    )
    blended = auto_bid._build_candidates(
        market,
        biwenger_players,
        jp_index,
        oraculo_index=oraculo_index,
        oraculo_scale=scale,
    )[0]
    assert blended["sf"] > raw["sf"]
    assert auto_bid._would_be_bench(blended, blended_by_pos) is False


def test_without_a_scale_every_projection_stays_raw_jp():
    """The Oráculo read fails often enough that this is the normal path, and
    it bids real money: no scale must mean byte-identical behaviour."""
    jp_index = build_jp_index(
        [{"name": "Solo", "slug": "solo", "predict": [{"type": 2, "rate": 420}]}]
    )
    biwenger_players = {1: _keeper(1, "Solo")}
    market = [{"player": {"id": 1}}]
    assert auto_bid._build_candidates(
        market, biwenger_players, jp_index, oraculo_index=None, oraculo_scale=None
    ) == auto_bid._build_candidates(market, biwenger_players, jp_index)
    assert (
        auto_bid._build_candidates(market, biwenger_players, jp_index)[0]["sf"] == 420
    )


# --- the chollos trade: buy cheap, let it rise, sell ------------------------


def _chollo_candidate(player_id, price, sf=100, chollo=True):
    return {
        "player_id": player_id,
        "name": f"Chollo {player_id}",
        "price": price,
        "sf": sf,
        "position_id": 3,
        "alt_positions": [],
        "unavailable": False,
        "uncalled": False,
        "chollo": chollo,
    }


def test_a_chollo_is_carried_off_the_shortlist_onto_the_candidate():
    entries = [
        {"playerName": "Ganga", "slug": "ganga-1", "predictedPoints": 2.0, "chance": 80}
    ]
    index = rows_mod.build_oraculo_index(entries, lists={"chollos": ["ganga-1"]})
    jp = build_jp_index(
        [{"name": "Ganga", "slug": "ganga", "predict": [{"type": 2, "rate": 100}]}]
    )
    candidates = auto_bid._build_candidates(
        [{"player": {"id": 1}}],
        {1: {"id": 1, "name": "Ganga", "position": 3, "price": 900_000}},
        jp,
        oraculo_index=index,
    )
    assert candidates[0]["chollo"] is True


def test_the_reserve_is_sized_on_the_day_s_own_chollos():
    """A fixed figure is wrong on both a quiet day and a busy one."""
    quiet = [_chollo_candidate(1, 500_000)]
    busy = [_chollo_candidate(i, 1_000_000) for i in range(1, 6)]
    assert (
        auto_bid._chollo_reserve(quiet, 50_000_000) == 500_000 + auto_bid.CHOLLO_MARGIN
    )
    # Never more than the day's bid allowance, however many are on offer.
    assert auto_bid._chollo_reserve(busy, 50_000_000) == auto_bid.CHOLLO_MAX_BIDS * (
        1_000_000 + auto_bid.CHOLLO_MARGIN
    )
    assert auto_bid._chollo_reserve([], 50_000_000) == 0


def test_the_reserve_never_exceeds_the_wallet():
    lots = [_chollo_candidate(i, 9_000_000) for i in range(1, 6)]
    assert auto_bid._chollo_reserve(lots, 1_000_000) == 1_000_000


def test_a_chollo_bid_is_the_asking_price_plus_a_thin_margin():
    """Weak on purpose: the market sells to the highest offer, so anyone who
    actually wants him outbids this. The ones that land are the ones nobody
    else bid on, which is the whole premise of the trade."""
    with patch.object(auto_bid, "_jitter", return_value=0):
        bid, label = auto_bid.chollo_bid(_chollo_candidate(1, 800_000))
    assert bid == 800_000 + auto_bid.CHOLLO_MARGIN
    assert "chollo" in label.lower()


def test_a_chollo_never_reaches_the_expensive_tiers():
    """The ladder is bypassed rather than loosened. `BENCH_PRICED_SF` exists
    because the ladder once went all-in on a benched star; a chollo is the
    same shape and a different bet, so it gets its own flat path instead of
    a clamp that would have to be weakened for everybody."""
    rich = _chollo_candidate(1, 20_000_000, sf=900)
    with patch.object(auto_bid, "_jitter", return_value=0):
        bid, _ = auto_bid.chollo_bid(rich)
    assert bid == 20_000_000 + auto_bid.CHOLLO_MARGIN


def _chollo_index(*names):
    return rows_mod.build_oraculo_index(
        [
            {
                "playerName": n,
                "slug": f"{n.lower()}-s",
                "predictedPoints": 2.0,
                "chance": 80,
            }
            for n in names
        ],
        lists={"chollos": [f"{n.lower()}-s" for n in names]},
    )


def test_a_chollo_is_bought_with_cash_the_ladder_left_reserved(run_env):
    """The ladder spends best-first, so "whatever is left" is usually nothing
    and the trade would only fire on days it was not needed. The reserve is
    held back before the ladder starts."""
    market = [_sale(1), _sale(2)]
    biwenger_players = {1: _bw(1, "Lewa", 2_000_000), 2: _bw(2, "Ganga", 800_000)}
    jp_players = [_jp_with_sf("Lewa", 620), _jp_with_sf("Ganga", 100)]
    biwenger, _ = run_env(
        market_players=market,
        biwenger_players=biwenger_players,
        jp_players=jp_players,
        cash=5_000_000,
        oraculo_index=_chollo_index("Ganga"),
    )
    auto_bid.run_auto_bid()

    bids = {
        c.kwargs["player_id"]: c.kwargs["amount"]
        for c in biwenger.place_market_bid.call_args_list
    }
    assert bids[2] == 800_000 + auto_bid.CHOLLO_MARGIN
    assert 1 in bids  # the ladder still got its man


def test_a_top_tier_short_of_cash_is_skipped_not_paid_with_the_wallet(run_env):
    """A T1 that wants more than the wallet (25M × 1.15 = 28.75M against 28M)
    is skipped rather than bid all of it; the speculation still goes ahead."""
    market = [_sale(1), _sale(2)]
    biwenger_players = {1: _bw(1, "Vini", 25_000_000), 2: _bw(2, "Ganga", 800_000)}
    jp_players = [_jp_with_sf("Vini", 910), _jp_with_sf("Ganga", 100)]
    biwenger, _ = run_env(
        market_players=market,
        biwenger_players=biwenger_players,
        jp_players=jp_players,
        cash=28_000_000,
        oraculo_index=_chollo_index("Ganga"),
    )
    auto_bid.run_auto_bid()

    biwenger.place_market_bid.assert_called_once_with(
        player_id=2, amount=800_000 + auto_bid.CHOLLO_MARGIN
    )


def test_a_good_chollos_day_cannot_turn_the_wallet_into_bench_filler(run_env):
    """The daily ceiling. The owner cancels what does not convince in the
    app, so this is the safety net rather than the control."""
    names = ["G1", "G2", "G3", "G4", "G5"]
    market = [_sale(i) for i in range(1, 6)]
    biwenger_players = {i: _bw(i, n, 500_000) for i, n in enumerate(names, start=1)}
    jp_players = [_jp_with_sf(n, 100) for n in names]
    biwenger, _ = run_env(
        market_players=market,
        biwenger_players=biwenger_players,
        jp_players=jp_players,
        cash=50_000_000,
        oraculo_index=_chollo_index(*names),
    )
    auto_bid.run_auto_bid()
    assert biwenger.place_market_bid.call_count == auto_bid.CHOLLO_MAX_BIDS


def test_the_reserve_yields_rather_than_block_a_real_signing(run_env):
    """Skipping a signing to keep three lottery tickets alive is the trade
    backwards. With room for only one of them, the ladder wins."""
    market = [_sale(1), _sale(2)]
    biwenger_players = {1: _bw(1, "Lewa", 2_000_000), 2: _bw(2, "Ganga", 800_000)}
    jp_players = [_jp_with_sf("Lewa", 620), _jp_with_sf("Ganga", 100)]
    biwenger, _ = run_env(
        market_players=market,
        biwenger_players=biwenger_players,
        jp_players=jp_players,
        cash=2_800_000,
        oraculo_index=_chollo_index("Ganga"),
    )
    auto_bid.run_auto_bid()

    # The 2.16M T2 bid does not fit beside the 0.95M reserve; the reserve yields.
    biwenger.place_market_bid.assert_called_once_with(player_id=1, amount=2_160_000)


def test_the_trade_can_be_switched_off_without_a_deploy(run_env):
    """It spends money on players nobody intends to field, so the off switch
    must not require shipping code."""
    market = [_sale(1)]
    biwenger_players = {1: _bw(1, "Ganga", 800_000)}
    biwenger, _ = run_env(
        market_players=market,
        biwenger_players=biwenger_players,
        jp_players=[_jp_with_sf("Ganga", 100)],
        cash=50_000_000,
        oraculo_index=_chollo_index("Ganga"),
    )
    with patch.object(auto_bid, "CHOLLO_MAX_BIDS", 0):
        auto_bid.run_auto_bid()
    biwenger.place_market_bid.assert_not_called()


def test_the_reserve_holds_against_a_bottom_tier_signing(run_env):
    """T4 is squad filler — SF 300-399, bid at 1.05x. A lottery ticket with an
    explicit exit is worth more than a marginal body, so the reserve that
    gives way to a real signing holds against this one."""
    market = [_sale(1), _sale(2)]
    biwenger_players = {1: _bw(1, "Relleno", 2_000_000), 2: _bw(2, "Ganga", 800_000)}
    jp_players = [_jp_with_sf("Relleno", 350), _jp_with_sf("Ganga", 100)]
    biwenger, _ = run_env(
        market_players=market,
        biwenger_players=biwenger_players,
        jp_players=jp_players,
        cash=3_000_000,
        oraculo_index=_chollo_index("Ganga"),
    )
    auto_bid.run_auto_bid()

    # The T4 bid (2.1M) fits the wallet but not beside the reserve, and is not
    # worth breaking it for. The chollo is bought instead.
    biwenger.place_market_bid.assert_called_once_with(
        player_id=2, amount=800_000 + auto_bid.CHOLLO_MARGIN
    )


def test_the_reserve_still_yields_to_a_third_tier_signing(run_env):
    """The line is T3: at SF 400 and above the player is worth the wallet."""
    market = [_sale(1), _sale(2)]
    biwenger_players = {1: _bw(1, "Util", 2_000_000), 2: _bw(2, "Ganga", 800_000)}
    jp_players = [_jp_with_sf("Util", 450), _jp_with_sf("Ganga", 100)]
    biwenger, _ = run_env(
        market_players=market,
        biwenger_players=biwenger_players,
        jp_players=jp_players,
        cash=2_500_000,
        oraculo_index=_chollo_index("Ganga"),
    )
    auto_bid.run_auto_bid()

    # The 2.12M T3 bid (2M × 1.06) needs part of the reserve, and gets it.
    biwenger.place_market_bid.assert_called_once_with(player_id=1, amount=2_120_000)


def test_a_chollo_is_bid_on_before_oraculo_has_projected_anybody(run_env):
    """Monday through Wednesday the projections are nearly empty while the
    shortlists are already out. Requiring a projection meant the trade only
    ever fired on Thursday and Friday, losing most of the week's market."""
    index = rows_mod.build_oraculo_index(
        [],  # no projections yet
        lists={"chollos": ["ganga-7"]},
        shortlist_entries=[
            {"playerName": "Ganga", "slug": "ganga-7", "predictedPoints": 3.8}
        ],
    )
    biwenger, _ = run_env(
        market_players=[_sale(1)],
        biwenger_players={1: _bw(1, "Ganga", 800_000)},
        jp_players=[_jp_with_sf("Ganga", 100)],
        cash=10_000_000,
        oraculo_index=index,
    )
    auto_bid.run_auto_bid()
    biwenger.place_market_bid.assert_called_once_with(
        player_id=1, amount=800_000 + auto_bid.CHOLLO_MARGIN
    )


# --- no more than three players from one club --------------------------------


def _club_player(player_id, name, team_id, price=3_000_000):
    return {
        "id": player_id,
        "name": name,
        "price": price,
        "position": 3,
        "teamID": team_id,
    }


def _eleven_with(club_starters):
    """A full eleven whose first `club_starters` midfielders play for club 7,
    every other starter for a club of his own."""
    shape = [1] + [2] * 4 + [3] * 4 + [4] * 2
    biwenger_players, jp_players, mids = {}, [], 0
    for i, pos in enumerate(shape, start=1):
        team = 100 + i
        if pos == 3 and mids < club_starters:
            team, mids = 7, mids + 1
        biwenger_players[i] = {
            "id": i,
            "name": f"Starter{i}",
            "price": 1_000_000,
            "position": pos,
            "teamID": team,
        }
        jp_players.append(_jp_starter(f"Starter{i}", 600))
    return biwenger_players, jp_players, [{"id": i} for i in range(1, 12)]


def test_a_club_already_three_deep_in_the_squad_gets_no_bid(run_env):
    """A bad day for one club costs every starter you own from it."""
    biwenger_players, jp_players, squad = _eleven_with(3)
    biwenger_players[30] = _club_player(30, "SameClub", team_id=7)
    biwenger_players[31] = _club_player(31, "OtherClub", team_id=8)
    jp_players += [_jp_starter("SameClub", 700), _jp_starter("OtherClub", 700)]
    biwenger, mock_send = run_env(
        market_players=[_sale(30), _sale(31)],
        biwenger_players=biwenger_players,
        jp_players=jp_players,
        cash=30_000_000,
        squad=squad,
    )
    auto_bid.run_auto_bid()

    bid_ids = [c.kwargs["player_id"] for c in biwenger.place_market_bid.call_args_list]
    assert bid_ids == [31]
    assert "Tope por equipo <b>SameClub</b>" in mock_send.call_args.kwargs["text"]


def test_bids_placed_in_the_same_run_count_towards_the_club(run_env):
    biwenger_players, jp_players, squad = _eleven_with(2)
    biwenger_players[30] = _club_player(30, "First", team_id=7)
    biwenger_players[31] = _club_player(31, "Second", team_id=7)
    jp_players += [_jp_starter("First", 720), _jp_starter("Second", 700)]
    biwenger, _ = run_env(
        market_players=[_sale(30), _sale(31)],
        biwenger_players=biwenger_players,
        jp_players=jp_players,
        cash=30_000_000,
        squad=squad,
    )
    auto_bid.run_auto_bid()

    bid_ids = [c.kwargs["player_id"] for c in biwenger.place_market_bid.call_args_list]
    assert bid_ids == [30]


def test_without_the_squad_the_club_cap_does_not_hold_bids_back(run_env):
    """A signal we could not read must not quietly suppress a bid."""
    biwenger_players = {10: _club_player(10, "SameClub", team_id=7)}
    biwenger, _ = run_env(
        market_players=[_sale(10)],
        biwenger_players=biwenger_players,
        jp_players=[_jp_with_sf("SameClub", 500)],
        cash=30_000_000,
    )
    biwenger.get_manager_squad.side_effect = RuntimeError("down")
    auto_bid.run_auto_bid()

    assert biwenger.place_market_bid.call_count == 1


def _jp_starter(name, sf):
    return {
        "name": name,
        "slug": name.lower(),
        "status": "ok",
        "nextMatch": {"status": "pending", "playerInLineup": True},
        "predict": [{"type": 2, "rate": sf}],
    }


def test_bench_players_from_a_club_do_not_fill_its_cap(run_env):
    """Three weak reserves from a club must not cost the bid on a good one:
    only the starters of the best eleven count."""
    shape = [1] + [2] * 4 + [3] * 4 + [4] * 2
    biwenger_players, jp_players = {}, []
    for i, pos in enumerate(shape, start=1):
        biwenger_players[i] = {
            "id": i,
            "name": f"Starter{i}",
            "price": 1_000_000,
            "position": pos,
            "teamID": 100 + i,
        }
        jp_players.append(_jp_starter(f"Starter{i}", 450))
    for i in (20, 21, 22):
        biwenger_players[i] = _club_player(i, f"Reserve{i}", team_id=7, price=500_000)
        jp_players.append(_jp_starter(f"Reserve{i}", 50))
    biwenger_players[30] = _club_player(30, "GoodOne", team_id=7)
    jp_players.append(_jp_starter("GoodOne", 500))

    biwenger, _ = run_env(
        market_players=[_sale(30)],
        biwenger_players=biwenger_players,
        jp_players=jp_players,
        cash=30_000_000,
        squad=[{"id": i} for i in list(range(1, 12)) + [20, 21, 22]],
    )
    auto_bid.run_auto_bid()

    assert biwenger.place_market_bid.call_count == 1


# --- one keeper: a second can be claused, and exposes the first ----------------


def _keeper(player_id, name, price=3_000_000):
    return {"id": player_id, "name": name, "price": price, "position": 1}


def test_a_keeper_who_would_not_start_gets_no_bid(run_env):
    """A manager's only keeper cannot be claused. Signing a second one who
    sits behind him buys a bench body and exposes both."""
    biwenger_players, jp_players, squad = _eleven_with(0)
    biwenger_players[30] = _keeper(30, "Reserva")
    jp_players.append(_jp_starter("Reserva", 500))
    biwenger, mock_send = run_env(
        market_players=[_sale(30)],
        biwenger_players=biwenger_players,
        jp_players=jp_players,
        cash=30_000_000,
        squad=squad,
    )
    auto_bid.run_auto_bid()

    assert biwenger.place_market_bid.call_count == 0
    assert "Segundo portero <b>Reserva</b>" in mock_send.call_args.kwargs["text"]


def test_a_keeper_who_would_start_is_bid_on_and_the_other_is_named(run_env):
    """Worth it only to replace the current keeper, who the trader then sells."""
    biwenger_players, jp_players, squad = _eleven_with(0)
    biwenger_players[30] = _keeper(30, "Mejor")
    jp_players.append(_jp_starter("Mejor", 700))
    biwenger, mock_send = run_env(
        market_players=[_sale(30)],
        biwenger_players=biwenger_players,
        jp_players=jp_players,
        cash=30_000_000,
        squad=squad,
    )
    auto_bid.run_auto_bid()

    assert biwenger.place_market_bid.call_count == 1
    assert "sustituye a Starter1" in mock_send.call_args.kwargs["text"]


def test_a_chollo_keeper_who_would_not_start_gets_no_bid_either(run_env):
    biwenger_players, jp_players, squad = _eleven_with(0)
    biwenger_players[30] = _keeper(30, "Ganga", price=800_000)
    jp_players.append(_jp_starter("Ganga", 100))
    biwenger, _ = run_env(
        market_players=[_sale(30)],
        biwenger_players=biwenger_players,
        jp_players=jp_players,
        cash=30_000_000,
        squad=squad,
        oraculo_index=_chollo_index("Ganga"),
    )
    auto_bid.run_auto_bid()

    assert biwenger.place_market_bid.call_count == 0


def test_without_the_squad_a_keeper_is_still_bid_on(run_env):
    """A signal we could not read must not quietly suppress a bid."""
    biwenger, _ = run_env(
        market_players=[_sale(30)],
        biwenger_players={30: _keeper(30, "Portero")},
        jp_players=[_jp_with_sf("Portero", 500)],
        cash=30_000_000,
    )
    biwenger.get_manager_squad.side_effect = RuntimeError("down")
    auto_bid.run_auto_bid()

    assert biwenger.place_market_bid.call_count == 1


# --- a T4 behind the whole depth chart buys nothing ------------------------


def _depth_squad(extra_defenders):
    biwenger_players, jp_players, squad = _eleven_with(0)
    for i in range(extra_defenders):
        pid = 40 + i
        biwenger_players[pid] = {
            "id": pid,
            "name": f"Reserve{pid}",
            "price": 1_000_000,
            "position": 2,
            "teamID": 200 + i,
        }
        jp_players.append(_jp_starter(f"Reserve{pid}", 400))
        squad.append({"id": pid})
    return biwenger_players, jp_players, squad


def test_a_bottom_tier_player_behind_every_owned_one_gets_no_bid(run_env):
    """23/10: 9.65M went on Cucurella (SF 307), Moncayola and Cepeda, each
    behind all six owned at his line — bench bodies at T4 prices."""
    biwenger_players, jp_players, squad = _depth_squad(2)
    biwenger_players[30] = {
        "id": 30,
        "name": "Relleno",
        "price": 5_700_000,
        "position": 2,
        "teamID": 300,
    }
    jp_players.append(_jp_starter("Relleno", 320))
    biwenger, mock_send = run_env(
        market_players=[_sale(30)],
        biwenger_players=biwenger_players,
        jp_players=jp_players,
        cash=30_000_000,
        squad=squad,
    )
    auto_bid.run_auto_bid()

    assert biwenger.place_market_bid.call_count == 0
    assert "Banquillo <b>Relleno</b>" in mock_send.call_args.kwargs["text"]


def test_a_bottom_tier_player_who_would_start_is_still_bid_on(run_env):
    """Rule A: a T3/T4 is bid on when he would make the best eleven — here
    over a defender projecting 100."""
    biwenger_players, jp_players, squad = _depth_squad(0)
    jp_players[1] = _jp_starter("Starter2", 100)
    biwenger_players[30] = {
        "id": 30,
        "name": "Relleno",
        "price": 1_000_000,
        "position": 2,
        "teamID": 300,
    }
    jp_players.append(_jp_starter("Relleno", 320))
    biwenger, _ = run_env(
        market_players=[_sale(30)],
        biwenger_players=biwenger_players,
        jp_players=jp_players,
        cash=30_000_000,
        squad=squad,
    )
    auto_bid.run_auto_bid()

    assert biwenger.place_market_bid.call_count == 1


def test_a_player_below_the_bid_floor_is_not_reported_as_bench(run_env):
    """24/10: thirteen "Banquillo" lines, most for SF 15-50 players who were
    never going to get a bid. The note is for those who would have."""
    biwenger_players, jp_players, squad = _depth_squad(2)
    biwenger_players[30] = {
        "id": 30,
        "name": "Nadie",
        "price": 500_000,
        "position": 2,
        "teamID": 300,
    }
    jp_players.append(_jp_starter("Nadie", 40))
    biwenger, mock_send = run_env(
        market_players=[_sale(30)],
        biwenger_players=biwenger_players,
        jp_players=jp_players,
        cash=30_000_000,
        squad=squad,
    )
    auto_bid.run_auto_bid()

    assert "Banquillo" not in mock_send.call_args.kwargs["text"]


def test_run_auto_bid_uses_the_context_it_is_handed(run_env):
    """The digest hands over its own session: no second login, no second
    read of the players map, JP or Oráculo."""
    run_env(market_players=[], biwenger_players={}, jp_players=[], cash=0)
    from packages.biwenger_tools.api.logic.orchestration import OrchestratorContext

    handed = OrchestratorContext(
        biwenger=MagicMock(), biwenger_players={}, jp_index={}, oraculo_index={}
    )
    handed.biwenger.get_market_players.return_value = []
    handed.biwenger.get_manager_squad.return_value = []
    handed.biwenger.get_account_state.return_value = {"cash": 0}
    with patch(_patches("build_context")) as fresh:
        auto_bid.run_auto_bid(handed)

    fresh.assert_not_called()
    handed.biwenger.get_market_players.assert_called_once()


# --- a better captain under the 3M cap is worth the next tier's share --------


def _row(sf, price, uncalled=False):
    jp = {"predict": [{"type": 2, "rate": sf}], "status": "ok"}
    if uncalled:
        jp["nextMatch"] = {"playerInLineup": False}
    return {"bw_id": sf, "price": price, "jp_player": jp}


def test_a_captain_upgrade_is_bid_the_next_tiers_share():
    """9/11: only Rioja (1.62 M, SF 383) and Koski (2.37 M, SF 315) were under
    the league's 3 M captain cap, so the eleven's captain was a 383. A T3
    under the cap who would captain better is worth T2's share."""
    with patch.object(auto_bid, "_jitter", return_value=0):
        amount, label = auto_bid.tier_bid(412, 2_690_000, 50_000_000, captain=True)
    assert amount == round(2_690_000 * (1 + auto_bid.TIER_T2_OVERBID))
    assert "capitán" in label


def test_a_falling_price_still_wins_over_the_captain_upgrade():
    with patch.object(auto_bid, "_jitter", return_value=0):
        amount, _ = auto_bid.tier_bid(412, 2_690_000, 50_000_000, falls=2, captain=True)
    assert amount == round(2_690_000 * (1 + auto_bid.FALLING_OVERBID))


def test_the_best_captain_is_the_highest_eligible_projection_in_the_squad():
    squad = [_row(539, 3_840_000), _row(383, 1_620_000), _row(315, 2_370_000)]

    assert auto_bid.best_captain_sf(squad) == 383


def test_only_a_better_captain_under_the_cap_gets_the_upgrade():
    squad = [_row(383, 1_620_000)]

    better = {"sf": 412, "price": 2_690_000, "uncalled": False}
    worse = {"sf": 370, "price": 2_000_000, "uncalled": False}
    dear = {"sf": 600, "price": 3_010_000, "uncalled": False}
    benched = {"sf": 450, "price": 2_000_000, "uncalled": True}

    assert auto_bid.captain_upgrade(better, squad) is True
    assert auto_bid.captain_upgrade(worse, squad) is False
    assert auto_bid.captain_upgrade(dear, squad) is False
    assert auto_bid.captain_upgrade(benched, squad) is False
    assert auto_bid.captain_upgrade(better, None) is False


def test_a_better_captain_on_the_market_is_bid_the_tier_above(run_env):
    """End to end: the squad's only captain under the cap is Rioja at 383;
    Pedrosa at 2.69 M and SF 412, who walks into a weak back line, is bid
    T2's share, not T3's."""
    squad = {
        10: ("Portero", 1, 500, 5_000_000),
        11: ("Def A", 2, 300, 4_000_000),
        12: ("Def B", 2, 300, 4_000_000),
        13: ("Def C", 2, 300, 4_000_000),
        14: ("Med A", 3, 500, 5_000_000),
        15: ("Med B", 3, 500, 5_000_000),
        16: ("Med C", 3, 500, 5_000_000),
        5: ("Rioja", 3, 383, 1_620_000),
        17: ("Del A", 4, 500, 5_000_000),
        18: ("Del B", 4, 500, 5_000_000),
        19: ("Del C", 4, 500, 5_000_000),
    }
    biwenger_players = {
        1: {**_bw(1, "Pedrosa", 2_690_000), "position": 2},
        **{
            pid: {**_bw(pid, name, price), "position": pos}
            for pid, (name, pos, _, price) in squad.items()
        },
    }
    jp_players = [_jp_with_sf("Pedrosa", 412)] + [
        _jp_with_sf(name, sf) for name, _, sf, _ in squad.values()
    ]
    biwenger, _ = run_env(
        market_players=[_sale(1)],
        biwenger_players=biwenger_players,
        jp_players=jp_players,
        cash=20_000_000,
        squad=[{"id": pid} for pid in squad],
    )
    auto_bid.run_auto_bid()

    biwenger.place_market_bid.assert_called_once_with(
        player_id=1, amount=round(2_690_000 * (1 + auto_bid.TIER_T2_OVERBID))
    )


def test_a_quiet_run_that_bids_nothing_sends_nothing(run_env):
    """The second pass after the trader's sales repeats the first summary
    when it bids nothing — the same skips, word for word (10/11)."""
    biwenger, mock_send = run_env(
        market_players=[_sale(3)],
        biwenger_players={3: _bw(3, "Pedri", 3_000_000)},
        jp_players=[_jp_with_sf("Pedri", 200)],
        cash=10_000_000,
    )
    result = auto_bid.run_auto_bid(quiet_if_idle=True)

    mock_send.assert_not_called()
    assert result["sent"] == 0


def test_a_quiet_run_whose_bid_is_refused_says_so(run_env):
    biwenger, mock_send = run_env(
        market_players=[_sale(3)],
        biwenger_players={3: _bw(3, "Pedri", 3_000_000)},
        jp_players=[_jp_with_sf("Pedri", 500)],
        cash=10_000_000,
    )
    biwenger.place_market_bid.side_effect = requests.HTTPError("409")
    auto_bid.run_auto_bid(quiet_if_idle=True)

    mock_send.assert_called_once()
    assert "Biwenger rechazó la puja por" in mock_send.call_args.kwargs["text"]


def test_a_summary_that_leaves_someone_out_for_cash_can_be_held(run_env):
    """Held, it is sent once, by `send_held`, with the trader's bid; the bids
    themselves do not wait."""
    biwenger, mock_send = run_env(
        market_players=[_sale(3), _sale(4)],
        biwenger_players={
            3: _bw(3, "Pedri", 9_000_000),
            4: _bw(4, "Gavi", 1_000_000),
        },
        jp_players=[_jp_with_sf("Pedri", 500), _jp_with_sf("Gavi", 450)],
        cash=5_000_000,
    )
    result = auto_bid.run_auto_bid(brief=True, hold_no_cash=True)

    mock_send.assert_not_called()
    assert [b["player_id"] for b in result["bids"]] == [4]
    assert biwenger.place_market_bid.call_count == 1

    assert auto_bid.send_held(result["held"], {3: 9_270_000}) == 1
    assert "9.270.000 €" in mock_send.call_args.kwargs["text"]
    assert mock_send.call_count == 1
    assert biwenger.place_market_bid.call_count == 1


def test_a_summary_with_nobody_left_out_for_cash_is_not_held(run_env):
    _, mock_send = run_env(
        market_players=[_sale(4)],
        biwenger_players={4: _bw(4, "Gavi", 1_000_000)},
        jp_players=[_jp_with_sf("Gavi", 450)],
        cash=5_000_000,
    )
    result = auto_bid.run_auto_bid(brief=True, hold_no_cash=True)

    mock_send.assert_called_once()
    assert "held" not in result


def test_a_quiet_run_that_bids_still_reports(run_env):
    biwenger, mock_send = run_env(
        market_players=[_sale(3)],
        biwenger_players={3: _bw(3, "Pedri", 3_000_000)},
        jp_players=[_jp_with_sf("Pedri", 500)],
        cash=10_000_000,
    )
    auto_bid.run_auto_bid(quiet_if_idle=True)

    mock_send.assert_called_once()


def test_a_captain_target_must_not_score_less_than_the_squad_s_captain():
    """Points per game, where both have played enough, veto an upgrade the
    projection alone would grant."""
    squad = [{**_row(383, 1_620_000), "points_per_game": 6.0, "games": 10}]
    weaker = {
        "sf": 412,
        "price": 2_690_000,
        "uncalled": False,
        "row": {"points_per_game": 3.0, "games": 10},
    }
    stronger = {
        "sf": 412,
        "price": 2_690_000,
        "uncalled": False,
        "row": {"points_per_game": 7.0, "games": 10},
    }
    unproven = {
        "sf": 412,
        "price": 2_690_000,
        "uncalled": False,
        "row": {"points_per_game": 3.0, "games": 2},
    }
    assert auto_bid.captain_upgrade(weaker, squad) is False
    assert auto_bid.captain_upgrade(stronger, squad) is True
    assert auto_bid.captain_upgrade(unproven, squad) is True


# --- what the market showed, and what was done with it ---------------------


class _SnapFs:
    """Merges like Firestore with a list of field paths: each named path is
    replaced whole, everything else is kept."""

    def __init__(self):
        self.docs = {}

    def set_document(self, path, doc_id, data, merge=False):
        assert isinstance(merge, list), "the snapshot names the fields it writes"
        doc = self.docs.setdefault((path, doc_id), {})
        for field in merge:
            parts = [p.strip("`") for p in field.split(".")]
            src, dst = data, doc
            for part in parts[:-1]:
                src = src[part]
                dst = dst.setdefault(part, {})
            dst[parts[-1]] = src[parts[-1]]


def test_the_day_s_market_is_kept_with_what_was_done_with_each_listing():
    """A skip reason lives only in that morning's Telegram message; without it
    no bidding rule can be checked against the players it let go."""
    fs = _SnapFs()
    market = [
        {"player": {"id": 1}, "price": 5_000_000, "date": 1_796_000_000, "user": None},
        {
            "player": {"id": 2},
            "price": 900_000,
            "date": 1_796_000_100,
            "user": {"id": 8},
        },
        {"player": {"id": 3}, "price": 2_000_000, "date": 1_796_000_000, "user": None},
    ]
    candidates = [{"player_id": 1, "sf": 640}, {"player_id": 3, "sf": 300}]
    placed = [{"player_id": 1, "bid": 5_500_000, "tier_label": "T2"}]
    skipped = [
        {"player_id": 3, "kind": "no_cash", "tier_label": "T3", "bid": 2_100_000}
    ]

    auto_bid._snapshot_market("2026-12-06", market, candidates, placed, skipped, fs=fs)

    doc = fs.docs[("market_snapshots", "2026-12-06")]
    listing = {"listed_at": 1_796_000_000, "seller_id": None, "contenders": None}
    assert doc["listings"] == {
        "1": {**listing, "price": 5_000_000, "sf": 640},
        "2": {
            **listing,
            "price": 900_000,
            "listed_at": 1_796_000_100,
            "seller_id": 8,
            "sf": None,
        },
        "3": {**listing, "price": 2_000_000, "sf": 300},
    }
    assert doc["outcomes"] == {
        "1": {"kind": "bid", "bid": 5_500_000, "tier_label": "T2"},
        "3": {"kind": "no_cash", "bid": 2_100_000, "tier_label": "T3"},
    }
    assert "expires_at" in doc


def test_a_second_pass_does_not_overwrite_the_first_pass_s_bid():
    fs = _SnapFs()
    market = [{"player": {"id": 1}, "price": 5, "date": 1, "user": None}]
    candidates = [{"player_id": 1, "sf": 640}]
    auto_bid._snapshot_market(
        "d",
        market,
        candidates,
        [{"player_id": 1, "bid": 6, "tier_label": "T2"}],
        [],
        fs=fs,
    )
    auto_bid._snapshot_market(
        "d", market, candidates, [], [{"player_id": 1, "kind": "already_bid"}], fs=fs
    )
    assert fs.docs[("market_snapshots", "d")]["outcomes"]["1"] == {
        "kind": "bid",
        "bid": 6,
        "tier_label": "T2",
    }


def test_a_later_pass_adds_to_the_day_and_replaces_only_its_own_players():
    """A pass with nothing new to say, or a smaller market, must not wipe what
    an earlier pass recorded; a player it does report is replaced whole."""
    fs = _SnapFs()
    market = [
        {"player": {"id": 1}, "price": 5, "date": 1, "user": None},
        {"player": {"id": 2}, "price": 7, "date": 1, "user": None},
    ]
    candidates = [{"player_id": 1, "sf": 640}, {"player_id": 2, "sf": 500}]
    auto_bid._snapshot_market(
        "d",
        market,
        candidates,
        [{"player_id": 1, "bid": 6, "tier_label": "T2"}],
        [{"player_id": 2, "kind": "no_cash", "bid": 8, "tier_label": "T3"}],
        fs=fs,
    )
    auto_bid._snapshot_market("d", [], [], [], [], fs=fs)
    auto_bid._snapshot_market(
        "d",
        market[1:],
        candidates[1:],
        [],
        [{"player_id": 2, "kind": "club_full"}],
        fs=fs,
    )

    doc = fs.docs[("market_snapshots", "d")]
    assert set(doc["listings"]) == {"1", "2"}
    assert doc["outcomes"]["1"]["kind"] == "bid"
    assert doc["outcomes"]["2"] == {"kind": "club_full"}


def test_a_failed_market_snapshot_never_stops_the_bids():
    class _Down:
        def set_document(self, *a, **k):
            raise RuntimeError("down")

    auto_bid._snapshot_market("d", [], [], [], [], fs=_Down())


def test_each_listing_carries_the_rivals_who_could_want_him():
    fs = _SnapFs()
    auto_bid._snapshot_market(
        "d",
        [{"player": {"id": 1}, "price": 5, "date": 1, "user": None}],
        [{"player_id": 1, "sf": 640}],
        [],
        [],
        contenders={1: [8, 9]},
        fs=fs,
    )
    assert fs.docs[("market_snapshots", "d")]["listings"]["1"]["contenders"] == [8, 9]


def test_unreadable_snapshots_leave_the_contenders_empty_and_the_bids_alone():
    ctx = MagicMock()
    with patch(_patches("rival_contenders.latest"), side_effect=RuntimeError("down")):
        assert auto_bid._contenders(ctx, [{"player_id": 1}]) == {}


def test_the_bid_log_keeps_the_tier_and_lasts_a_season():
    """90 days lost October's bids before the season's review."""
    with patch(_patches("firestore")) as fs:
        auto_bid._log_bid(
            "2026-12-06",
            {"player_id": 1, "name": "X", "sf": 640, "price": 5},
            6,
            {"id": 9, "status": "waiting"},
            label="T2",
        )
    doc = fs.set_document.call_args.args[2]
    assert doc["tier_label"] == "T2"
    assert (doc["expires_at"] - datetime.fromisoformat(doc["created_at"])).days == 400
