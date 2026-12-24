"""Tests for `api/logic/offers` — recommendation algorithm + tier mapping
+ run_offers_inbox orchestration. The route wiring is tested in
`test_routes.py`."""

from unittest.mock import MagicMock, patch

import pytest

from packages.biwenger_tools.api.logic import auto_bid as ab
from packages.biwenger_tools.api.logic import offers


@pytest.fixture(autouse=True)
def _no_offer_log(monkeypatch):
    """The log writes to Firestore; these tests are about the inbox."""
    logged = MagicMock()
    monkeypatch.setattr(offers, "offers_log", logged)
    return logged


def _p(target):
    return f"packages.biwenger_tools.api.logic.offers.{target}"


# --- Recommendation algorithm — one case per rule branch -------------------


def test_recommend_rejects_star_player():
    """T1 (SF >= TIER_ALL_IN_MIN) is never sold by default."""
    rec, reasons = offers._recommend(
        sf=ab.TIER_ALL_IN_MIN + 50, roi_pct=20.0, vs_market_pct=0.0, is_starter=True
    )
    assert rec == offers.REC_REJECT
    assert any("estrella" in r.lower() or "titular fijo" in r.lower() for r in reasons)


def test_recommend_rejects_t2_starter():
    """T2 + is_starter → RECHAZAR (titular fijo)."""
    rec, _ = offers._recommend(
        sf=ab.TIER_T2_MIN + 10, roi_pct=10.0, vs_market_pct=5.0, is_starter=True
    )
    assert rec == offers.REC_REJECT


def test_recommend_rejects_t2_even_when_not_marked_as_starter():
    """User feedback 25/06: T2 jugador titular fijo, ofrecen 7M tras pagar 14M
    (-50% ROI, vs_market 0%), is_starter=False porque pick_lineup le excluyó
    al no tener SF para esta jornada. Antes caía en DUDOSO; ahora RECHAZA
    igualmente porque T2 ya es señal suficiente."""
    rec, _ = offers._recommend(
        sf=ab.TIER_T2_MIN + 10, roi_pct=-50.0, vs_market_pct=0.0, is_starter=False
    )
    assert rec == offers.REC_REJECT


def test_recommend_rejects_useful_player_with_heavy_loss():
    """T3 (rotación) con pérdida >= 25% sobre lo pagado → RECHAZAR.
    Loss-aversion rule: no aceptes pérdidas grandes en jugadores útiles."""
    rec, reasons = offers._recommend(
        sf=ab.TIER_T3_MIN + 50,
        roi_pct=offers.REJECT_LOSS_PCT - 5,  # peor que -25%
        vs_market_pct=-5.0,
        is_starter=False,
    )
    assert rec == offers.REC_REJECT
    assert any("pérdida" in r.lower() for r in reasons)


def test_recommend_loss_aversion_overridden_by_strong_market_premium():
    """Excepción a la loss-aversion: si el mercado paga sobre cf-base
    aunque tú pierdas mucho vs compra, ACEPTAR (al menos recuperas lo
    que el mercado dice que vale + extra)."""
    rec, reasons = offers._recommend(
        sf=ab.TIER_T3_MIN + 50,
        roi_pct=-40.0,
        vs_market_pct=offers.ACCEPT_OVER_MARKET_PCT + 5,  # +20% sobre cf-base
        is_starter=False,
    )
    assert rec == offers.REC_ACCEPT
    assert any("compensa" in r.lower() for r in reasons)


def test_recommend_star_with_indecent_offer_becomes_doubtful():
    """Override: T1 player with an offer ≥ STAR_OVERRIDE_OVER_MARKET_PCT → DUDOSO."""
    rec, _ = offers._recommend(
        sf=ab.TIER_ALL_IN_MIN + 50,
        roi_pct=50.0,
        vs_market_pct=offers.STAR_OVERRIDE_OVER_MARKET_PCT + 1,
        is_starter=True,
    )
    assert rec == offers.REC_DOUBTFUL


def test_recommend_accepts_bench_warmer_with_profit():
    """Descarte / fondo de armario con plusvalía → ACEPTAR."""
    rec, reasons = offers._recommend(
        sf=100, roi_pct=10.0, vs_market_pct=-5.0, is_starter=False
    )
    assert rec == offers.REC_ACCEPT
    assert any("plusval" in r.lower() or "fondo" in r.lower() for r in reasons)


def test_recommend_accepts_offer_clearly_above_market():
    """Any tier, offer well above cf-base → ACEPTAR."""
    rec, _ = offers._recommend(
        sf=ab.TIER_T3_MIN + 20,
        roi_pct=None,
        vs_market_pct=offers.ACCEPT_OVER_MARKET_PCT + 1,
        is_starter=False,
    )
    assert rec == offers.REC_ACCEPT


def test_recommend_rejects_offer_clearly_below_market():
    """Offer well under cf-base → RECHAZAR (sell publicly)."""
    rec, _ = offers._recommend(
        sf=ab.TIER_T3_MIN + 20,
        roi_pct=None,
        vs_market_pct=offers.REJECT_UNDER_MARKET_PCT - 1,
        is_starter=False,
    )
    assert rec == offers.REC_REJECT


def test_recommend_doubtful_for_rotation_with_fair_offer():
    """T3 (rotación) with offer within +/- a few % → DUDOSO."""
    rec, _ = offers._recommend(
        sf=ab.TIER_T3_MIN + 10, roi_pct=5.0, vs_market_pct=2.0, is_starter=False
    )
    assert rec == offers.REC_DOUBTFUL


def test_recommend_catchall_returns_doubtful():
    """T4/no-tier with ambiguous market data → DUDOSO (catch-all)."""
    rec, _ = offers._recommend(
        sf=ab.TIER_T4_MIN, roi_pct=None, vs_market_pct=None, is_starter=False
    )
    assert rec == offers.REC_DOUBTFUL


# --- Squad depth: what the eleven loses if he goes -------------------------


def test_recommend_rejects_starter_whose_replacement_cannot_cover():
    """The reported case, with its real numbers.

    Dmitrovic — first-choice keeper, SF 404, bought at 3.97M, offered 4.77M
    (+20% ROI, +2% over cf-base), the only other keeper on the books
    projecting 12. Every financial signal says "fine offer", his SF alone
    says "rotación", and selling would have left the goal to a substitute who
    does not play. Scored DUDOSO — `is_starter` was passed to `_recommend`
    and read by no branch in it.
    """
    rec, reasons = offers._recommend(
        sf=404,
        roi_pct=20.0,
        vs_market_pct=2.0,
        is_starter=True,
        xi_loss=390,
        breaks_xi=False,
    )
    assert rec == offers.REC_REJECT
    assert any("390" in r for r in reasons)


def test_recommend_rejects_when_selling_breaks_the_eleven():
    """No valid XI without him → refuse regardless of the money.

    An empty slot is a flat -4 on the round, so there is no offer that
    makes this a good trade.
    """
    rec, reasons = offers._recommend(
        sf=404,
        roi_pct=200.0,
        vs_market_pct=50.0,
        is_starter=True,
        xi_loss=None,
        breaks_xi=True,
    )
    assert rec == offers.REC_REJECT
    assert any("11 legal" in r for r in reasons)


def test_recommend_downgrades_irreplaceable_starter_on_an_indecent_offer():
    """Above the star-override bar the depth rule steps back to DUDOSO —
    the user decides whether the money beats the hole."""
    rec, _ = offers._recommend(
        sf=404,
        roi_pct=20.0,
        vs_market_pct=offers.STAR_OVERRIDE_OVER_MARKET_PCT + 5,
        is_starter=True,
        xi_loss=390,
        breaks_xi=False,
    )
    assert rec == offers.REC_DOUBTFUL


def test_recommend_lets_replaceable_starter_be_sold():
    """Same SF, same money, but the squad covers the position: the depth
    rule must not fire, or it would block every sale the user wants."""
    rec, reasons = offers._recommend(
        sf=404,
        roi_pct=20.0,
        vs_market_pct=2.0,
        is_starter=True,
        xi_loss=5,
        breaks_xi=False,
    )
    assert rec == offers.REC_DOUBTFUL
    assert any("recambio" in r for r in reasons)


def test_recommend_without_depth_signal_keeps_old_behaviour():
    """The signal is best-effort — a Biwenger/optimizer failure must leave
    the money rules exactly as they were, not change the verdict."""
    rec, _ = offers._recommend(
        sf=404, roi_pct=20.0, vs_market_pct=2.0, is_starter=True, xi_loss=None
    )
    assert rec == offers.REC_DOUBTFUL


def _sf_jp(rate):
    return {"predict": [{"type": 2, "rate": rate}]}


def _squad_with_two_keepers():
    """A fieldable squad: two keepers and thirteen outfielders."""
    squad = [
        {"bw_id": 1, "name": "Titular POR", "position_id": 1, "jp_player": _sf_jp(402)},
        {"bw_id": 2, "name": "Fortuño", "position_id": 1, "jp_player": _sf_jp(12)},
    ]
    for i in range(3, 16):
        squad.append(
            {
                "bw_id": i,
                "name": f"J{i}",
                "position_id": 2 + (i % 3),
                "jp_player": _sf_jp(300 + i),
            }
        )
    return squad


def test_xi_impact_prices_a_scarce_position_higher_than_a_covered_one():
    """The whole point of running the optimizer instead of comparing SFs:
    the same projection is worth different amounts at different positions."""
    squad = _squad_with_two_keepers()
    base = offers._xi_baseline(squad)
    impact = offers._xi_impact(squad, 1, base)
    assert impact["breaks_xi"] is False
    # Losing the keeper drops the eleven to a 12-SF substitute.
    assert impact["xi_loss"] >= 300


def test_xi_impact_names_the_player_who_actually_comes_in():
    """The replacement is the man who enters the eleven, not the best squad
    member at that position — that one is usually already on the pitch, and
    naming him printed "tu 11 pierde 95 SF" above a current starter's name."""
    squad = _squad_with_two_keepers()
    base = offers._xi_baseline(squad)
    impact = offers._xi_impact(squad, 1, base)
    assert impact["replacement_name"] == "Fortuño"
    assert impact["replacement_sf"] == 12
    assert impact["replacement_name"] not in [
        row["name"] for row in squad if row["bw_id"] in base["starter_ids"]
    ]


def test_xi_impact_reports_the_replacement_s_displayed_score_not_the_raw_jp_rate():
    """`replacement_sf` feeds the "Recambio: X (SF n)" line the user reads.
    If it kept reading the raw JP rate, that line would show a number the
    projection column no longer displays once the Oráculo blend moved it."""
    squad = _squad_with_two_keepers()
    # The reserve keeper, still behind the starter once blended — a blend is
    # clamped to +/-25% of the JP rate, so a number the rate could never
    # reach would also make him the starter and leave nobody to come on.
    squad[1]["jp_player"] = _sf_jp(200)
    squad[1]["custom_prediction"] = 240
    base = offers._xi_baseline(squad)
    impact = offers._xi_impact(squad, 1, base)
    assert impact["replacement_sf"] == 240


def test_xi_impact_flags_the_squad_that_cannot_field_an_eleven_without_him():
    """One keeper, and he is the one under offer."""
    squad = [
        {"bw_id": 1, "name": "Único POR", "position_id": 1, "jp_player": _sf_jp(4)}
    ]
    for i in range(2, 16):
        squad.append(
            {
                "bw_id": i,
                "name": f"J{i}",
                "position_id": 2 + (i % 3),
                "jp_player": _sf_jp(300),
            }
        )
    base = offers._xi_baseline(squad)
    assert offers._xi_impact(squad, 1, base)["breaks_xi"] is True


def test_xi_impact_survives_an_optimizer_failure():
    """Best-effort: the offer message must still go out."""
    base = {"total_sf": 1, "starter_ids": set()}
    with patch(_p("lineup.xi_snapshot"), side_effect=RuntimeError("boom")):
        impact = offers._xi_impact([{"bw_id": 1}], 1, base)
    assert impact["xi_loss"] is None and impact["breaks_xi"] is False


def test_xi_impact_without_a_baseline_reports_nothing():
    assert offers._xi_impact([{"bw_id": 1}], 1, None)["xi_loss"] is None


def test_xi_impact_respects_the_deadline():
    """Past the budget the signal degrades instead of eating the digest SLO."""
    import time

    squad = _squad_with_two_keepers()
    base = offers._xi_baseline(squad)
    impact = offers._xi_impact(squad, 1, base, deadline=time.monotonic() - 1)
    assert impact == offers._NO_XI_IMPACT


def test_a_non_starter_offer_never_pays_for_the_search():
    """The depth rules all require `is_starter`, so for anyone else the solve
    cannot change the verdict — and it costs ~0.65-3 s each."""
    with patch(_p("_xi_impact")) as impact:
        offers._score_offer(
            {"id": 1, "requestedPlayers": [{"id": 99}], "amount": 1_000_000},
            MagicMock(biwenger_players={}, jp_index={}),
            {},
            starter_ids=set(),
            my_team=[],
            xi_base={"total_sf": 1, "starter_ids": set()},
        )
    impact.assert_not_called()


def test_a_starter_offer_does_pay_for_the_search():
    with patch(_p("_xi_impact"), return_value=dict(offers._NO_XI_IMPACT)) as impact:
        offers._score_offer(
            {"id": 1, "requestedPlayers": [{"id": 99}], "amount": 1_000_000},
            MagicMock(biwenger_players={}, jp_index={}),
            {},
            starter_ids={99},
            my_team=[],
            xi_base={"total_sf": 1, "starter_ids": set()},
        )
    impact.assert_called_once()


def test_score_offer_scores_on_the_displayed_prediction_not_the_raw_jp_rate():
    """`sf` drives both the tier label shown on the card and the accept/
    reject recommendation. Reading the raw JP rate here would rank and
    recommend on a number the row no longer displays once the blend ran —
    the same class of bug the projection table had."""
    scored = offers._score_offer(
        {"id": 1, "requestedPlayers": [{"id": 99}], "amount": 1_000_000},
        MagicMock(biwenger_players={99: {"name": "X", "price": 0}}, jp_index={}),
        {99: {"jp_player": _sf_jp(50), "custom_prediction": ab.TIER_ALL_IN_MIN + 50}},
        starter_ids=set(),
        my_team=[],
        xi_base={"total_sf": 1, "starter_ids": set()},
    )
    assert scored["sf"] == ab.TIER_ALL_IN_MIN + 50


def test_xi_baseline_swallows_an_optimizer_failure():
    with patch(_p("lineup.xi_snapshot"), side_effect=RuntimeError("boom")):
        assert offers._xi_baseline([{"bw_id": 1}]) is None


# --- Tier label boundaries -------------------------------------------------


def test_tier_label_boundaries():
    """Each band names a *projection*, never a squad role.

    These read "Titular fijo" / "Rotación" / "Fondo de armario" — `auto_bid`'s
    acquisition tiers — until a first-choice goalkeeper projecting 404 came
    back labelled "⭐ Rotación" and was recommended for sale. Squad role is
    now its own line, computed from the squad rather than from one number.
    """
    assert "Proyección top" in offers._tier_label(ab.TIER_ALL_IN_MIN)
    assert "Proyección alta" in offers._tier_label(ab.TIER_T2_MIN)
    assert "Proyección media" in offers._tier_label(ab.TIER_T3_MIN)
    assert "Proyección baja" in offers._tier_label(ab.TIER_T4_MIN)
    assert "Sin proyección" in offers._tier_label(ab.TIER_T4_MIN - 1)
    for sf in (ab.TIER_ALL_IN_MIN, ab.TIER_T3_MIN, ab.TIER_T4_MIN - 1):
        label = offers._tier_label(sf)
        assert "Titular" not in label and "Rotación" not in label
        assert str(sf) in label


# --- run_offers_inbox: silent on empty + sends per offer -------------------


def _ctx_with_offers(returned_offers):
    biwenger = MagicMock()
    biwenger.user_id = 1
    biwenger.get_received_offers.return_value = returned_offers
    biwenger.get_manager_squad.return_value = []

    from packages.biwenger_tools.api.logic.orchestration import OrchestratorContext

    return OrchestratorContext(
        biwenger=biwenger,
        biwenger_players={
            26566: {
                "id": 26566,
                "name": "Carlos Romero",
                "position": 2,
                "price": 1_000_000,
            }
        },
        jp_index={"by_name": {}, "by_slug": {}},
    )


def test_run_offers_inbox_silent_when_empty_default():
    """Default (digest mode): empty inbox → no Telegram send."""
    ctx = _ctx_with_offers([])
    with (
        patch(_p("require_telegram"), return_value=("tok", "chat")),
        patch(_p("send_telegram_message")) as mock_send,
    ):
        result = offers.run_offers_inbox(ctx)
    mock_send.assert_not_called()
    assert result == {"sent": 0, "offers": 0}


def test_run_offers_inbox_notifies_when_empty_and_requested():
    """On-demand mode (notify_empty=True): empty inbox → "📭 Sin ofertas
    pendientes" so the user gets a reply instead of staring at "procesando…"."""
    ctx = _ctx_with_offers([])
    with (
        patch(_p("require_telegram"), return_value=("tok", "chat")),
        patch(_p("send_telegram_message")) as mock_send,
    ):
        result = offers.run_offers_inbox(ctx, notify_empty=True)
    mock_send.assert_called_once()
    text = mock_send.call_args.kwargs.get("text", "")
    assert "Sin ofertas" in text
    assert result == {"sent": 1, "offers": 0}


def test_run_offers_inbox_sends_one_message_per_actionable_offer():
    """One message per offer *worth deciding on*.

    It used to be one per offer full stop, which is what made listing a squad
    on the market arrive as fifteen notifications. These two score RECHAZAR
    (a 100K offer on a 1M player), so they collapse into a single digest —
    `test_an_actionable_offer_still_arrives_with_its_buttons` covers the
    other side.
    """
    fake_offer = {
        "id": 99,
        "amount": 100_000,
        "status": "waiting",
        "type": "purchase",
        "from": None,
        "to": {"id": 1},
        "requestedPlayers": [26566],
        "until": 1782450000,
    }
    ctx = _ctx_with_offers([fake_offer, fake_offer])
    with (
        patch(_p("require_telegram"), return_value=("tok", "chat")),
        patch(_p("send_telegram_message")) as mock_send,
        patch(_p("_starter_ids"), return_value=set()),
    ):
        result = offers.run_offers_inbox(ctx)
    assert mock_send.call_count == 1
    assert result == {"sent": 1, "offers": 2, "actionable": 0, "muted": 2}

    # With muting off, both arrive individually and carry their callbacks.
    with (
        patch.object(offers.config, "OFFERS_MUTE_REJECTED", False),
        patch(_p("require_telegram"), return_value=("tok", "chat")),
        patch(_p("send_telegram_message")) as mock_send,
        patch(_p("_starter_ids"), return_value=set()),
    ):
        result = offers.run_offers_inbox(ctx)
    assert mock_send.call_count == 2
    assert result == {"sent": 2, "offers": 2, "actionable": 2, "muted": 0}
    # The keyboard must carry the o:a/r/i callbacks for the offer id.
    markup = mock_send.call_args.kwargs.get("reply_markup")
    callbacks = [
        btn["callback_data"] for row in markup["inline_keyboard"] for btn in row
    ]
    assert callbacks == ["o:a:99", "o:r:99", "o:i:99"]


def test_accept_only_mode_sends_only_the_offers_worth_taking():
    """The digest interrupts for an offer only when the advice is to take it.

    A DUDOSO or a RECHAZAR stays silent there — no message of its own and no
    "descartadas" summary — because `/ofertas` still shows every one on demand.
    """
    inbox = [{"id": 1}, {"id": 2}, {"id": 3}]
    scored = [
        {"offer_id": 1, "recommendation": offers.REC_ACCEPT},
        {"offer_id": 2, "recommendation": offers.REC_DOUBTFUL},
        {"offer_id": 3, "recommendation": offers.REC_REJECT},
    ]
    ctx = _ctx_with_offers(inbox)
    with (
        patch(_p("require_telegram"), return_value=("tok", "chat")),
        patch(_p("send_telegram_message")) as mock_send,
        patch(_p("_starter_ids"), return_value=set()),
        patch(_p("_score_offer"), side_effect=scored),
        patch(
            _p("_format_offer_message"), side_effect=lambda s: f"offer {s['offer_id']}"
        ),
    ):
        result = offers.run_offers_inbox(ctx, only_accept=True)
    assert [c.kwargs["text"] for c in mock_send.call_args_list] == ["offer 1"]
    assert result["sent"] == 1 and result["offers"] == 3


def test_run_offers_inbox_skips_malformed_offer():
    """An offer with empty `requestedPlayers` must be skipped, not crash."""
    bad = {
        "id": 100,
        "amount": 0,
        "status": "waiting",
        "type": "purchase",
        "from": None,
        "to": {"id": 1},
        "requestedPlayers": [],
    }
    ctx = _ctx_with_offers([bad])
    with (
        patch(_p("require_telegram"), return_value=("tok", "chat")),
        patch(_p("send_telegram_message")) as mock_send,
        patch(_p("_starter_ids"), return_value=set()),
    ):
        result = offers.run_offers_inbox(ctx)
    mock_send.assert_not_called()
    assert result == {"sent": 0, "offers": 1, "actionable": 0, "muted": 0}


def test_run_offers_inbox_scores_the_offer_on_the_blended_projection():
    """`my_team` built inside the inbox must carry the same Oráculo blend
    the projection table shows, or a raid on a player it rates highly is
    scored on a raw JP rate nobody sees any more.

    The player's raw JP rate (590) sits just under `TIER_T2_MIN` (600) — a
    survivable T3 loss, DUDOSO. A strong Oráculo opinion blends it past 600,
    which the recommendation cascade treats as a fixed titular and rejects
    outright. The offer is priced exactly at cf-base so no money rule fires
    first: the flip from DUDOSO/actionable to RECHAZAR/muted can only come
    from `sf` reading the blend.
    """
    from packages.biwenger_tools.api.logic import custom_prediction as cp
    from packages.biwenger_tools.api.logic import rows as rows_mod
    from packages.biwenger_tools.api.logic.orchestration import OrchestratorContext
    from packages.biwenger_tools.api.logic.player_matching import build_jp_index

    player_id = 26566
    cf_price = 10_000_000
    jp_index = build_jp_index(
        [{"name": "Rossi", "slug": "rossi", "predict": [{"type": 2, "rate": 590}]}]
    )
    oraculo_index = rows_mod.build_oraculo_index(
        [
            {
                "playerName": "Rossi",
                "slug": "rossi",
                "predictedPoints": 5.0,
                "chance": 90,
            }
        ]
    )
    scale = cp.ProjectionScale(oraculo=(1.0, 5.0), jp=(100.0, 1000.0))

    biwenger = MagicMock()
    biwenger.user_id = 1
    biwenger.get_current_lineup_player_ids.return_value = set()
    biwenger.get_manager_squad.return_value = [{"id": player_id}]
    fake_offer = {
        "id": 1,
        "amount": cf_price,
        "from": None,
        "requestedPlayers": [player_id],
        "until": None,
    }
    biwenger.get_received_offers.return_value = [fake_offer]

    ctx = OrchestratorContext(
        biwenger=biwenger,
        biwenger_players={
            player_id: {
                "id": player_id,
                "name": "Rossi",
                "position": 3,
                "price": cf_price,
            }
        },
        jp_index=jp_index,
        oraculo_index=oraculo_index,
        oraculo_ok=True,
        oraculo_scale=scale,
    )

    with (
        patch(_p("require_telegram"), return_value=("tok", "chat")),
        patch(_p("send_telegram_message")),
    ):
        result = offers.run_offers_inbox(ctx)

    assert result["actionable"] == 0
    assert result["muted"] == 1


# --- run_offer_decision: forwards + posts confirmation ---------------------


def test_run_offer_decision_invalid_raises():
    import pytest

    with pytest.raises(ValueError):
        offers.run_offer_decision(offer_id=1, decision="bogus")


def test_starter_ids_pulls_from_biwenger_lineup_not_pick_lineup():
    """`_starter_ids` MUST hit `BiwengerClient.get_current_lineup_player_ids()`
    (the real lineup the user has saved on Biwenger) instead of computing
    pick_lineup's optimal 11. Regression for 25/06: user only had 1 valid
    player + 10 empty slots in his lineup; pick_lineup returned None, and
    is_starter went False for everyone — including the real starter."""
    biwenger = MagicMock()
    biwenger.user_id = 1
    biwenger.get_current_lineup_player_ids.return_value = {42, 99}

    from packages.biwenger_tools.api.logic.orchestration import OrchestratorContext

    ctx = OrchestratorContext(
        biwenger=biwenger,
        biwenger_players={},
        jp_index={"by_name": {}, "by_slug": {}},
    )

    assert offers._starter_ids(ctx) == {42, 99}
    biwenger.get_current_lineup_player_ids.assert_called_once()


def test_starter_ids_swallows_sdk_failure():
    """If the lineup fetch blows up the recommendation must still work,
    just without the is_starter signal."""
    biwenger = MagicMock()
    biwenger.user_id = 1
    biwenger.get_current_lineup_player_ids.side_effect = RuntimeError("boom")

    from packages.biwenger_tools.api.logic.orchestration import OrchestratorContext

    ctx = OrchestratorContext(
        biwenger=biwenger,
        biwenger_players={},
        jp_index={"by_name": {}, "by_slug": {}},
    )

    assert offers._starter_ids(ctx) == set()


def test_run_offer_decision_stays_quiet_when_biwenger_agrees():
    """It used to send "Oferta Aceptada · id 1657307609 · estado final:
    processed" — a message naming neither the player nor the price, so the
    reader had to correlate an id against the offer above it. The bot now
    writes the verdict onto the offer message itself, so repeating it here
    was noise."""
    biwenger = MagicMock()
    biwenger.decide_offer.return_value = {"id": 1, "status": "processed"}
    with (
        patch(_p("build_biwenger_session"), return_value=biwenger),
        patch(_p("require_telegram"), return_value=("tok", "chat")),
        patch(_p("send_telegram_message")) as mock_send,
    ):
        result = offers.run_offer_decision(offer_id=1, decision="accepted")

    biwenger.decide_offer.assert_called_once_with(1, "accepted")
    assert result["final_status"] == "processed"
    assert result["sent"] == 0
    mock_send.assert_not_called()


def test_run_offer_decision_speaks_up_when_biwenger_settles_elsewhere():
    """The one case the old message existed to catch, now the only case it
    fires on: we asked to accept and Biwenger did something else."""
    biwenger = MagicMock()
    biwenger.decide_offer.return_value = {"id": 1, "status": "expired"}
    with (
        patch(_p("build_biwenger_session"), return_value=biwenger),
        patch(_p("require_telegram"), return_value=("tok", "chat")),
        patch(_p("send_telegram_message")) as mock_send,
    ):
        result = offers.run_offer_decision(offer_id=1, decision="accepted")

    assert result["sent"] == 1
    text = mock_send.call_args.kwargs.get("text", "")
    assert "expired" in text and "accepted" in text


def test_a_rejection_settling_as_rejected_is_not_a_surprise():
    """An accept settles as `processed`, a reject stays `rejected` — the two
    have different expected outcomes and neither should warn."""
    biwenger = MagicMock()
    biwenger.decide_offer.return_value = {"id": 1, "status": "rejected"}
    with (
        patch(_p("build_biwenger_session"), return_value=biwenger),
        patch(_p("require_telegram"), return_value=("tok", "chat")),
        patch(_p("send_telegram_message")) as mock_send,
    ):
        result = offers.run_offer_decision(offer_id=1, decision="rejected")

    assert result["sent"] == 0
    mock_send.assert_not_called()


# --- Muting the offers that were already answered -------------------------


def _scored(name, rec, amount=1_000_000, reasons=("porque no",)):
    """A scored offer with every key the renderer reads."""
    return {
        "offer_id": abs(hash(name)) % 10000,
        "name": name,
        "position": "DEL",
        "offer_amount": amount,
        "acq_price": 900_000,
        "acq_date": None,
        "acq_from": None,
        "roi": 100_000,
        "roi_pct": 11.0,
        "cf_price": 950_000,
        "vs_market": 50_000,
        "vs_market_pct": 5.0,
        "sf": 400,
        "tier_label": "⭐ Proyección media (SF 400)",
        "is_starter": False,
        "xi_loss": None,
        "breaks_xi": False,
        "replacement_name": None,
        "replacement_sf": None,
        "offerer": "🤖 Mercado público",
        "until": None,
        "recommendation": rec,
        "reasons": list(reasons),
    }


def test_a_rejected_offer_does_not_get_its_own_message():
    """Listing a squad returns one offer per player — fifteen notifications
    to say "no" fourteen times."""
    assert offers._is_muted(_scored("X", offers.REC_REJECT)) is True
    assert offers._is_muted(_scored("X", offers.REC_DOUBTFUL)) is False
    assert offers._is_muted(_scored("X", offers.REC_ACCEPT)) is False


def test_muting_can_be_turned_off_without_a_deploy():
    with patch.object(offers.config, "OFFERS_MUTE_REJECTED", False):
        assert offers._is_muted(_scored("X", offers.REC_REJECT)) is False


def test_the_muted_digest_still_names_every_offer_and_its_price():
    """Muted, never dropped: an offer worth taking against the advice has to
    stay visible, or the filter is hiding money."""
    text = offers._format_muted_digest(
        [
            _scored("Fulano", offers.REC_REJECT, 4_000_000, ["es tu titular"]),
            _scored("Mengano", offers.REC_REJECT, 9_000_000, ["pierdes 40%"]),
        ]
    )
    assert "Fulano" in text and "Mengano" in text
    assert "9.000.000" in text and "4.000.000" in text
    assert "es tu titular" in text and "pierdes 40%" in text
    # Highest offer first — the one most likely to be worth overriding.
    assert text.index("Mengano") < text.index("Fulano")
    assert "app de Biwenger" in text


def test_the_muted_digest_replaces_the_per_offer_messages():
    """Overriding a reasoned no should cost a trip to the app rather than a
    mistap in a notification — so the digest carries no buttons."""
    ctx = _ctx_with_offers([{"id": 1}, {"id": 2}])
    with (
        patch(_p("require_telegram"), return_value=("tok", "chat")),
        patch(_p("_starter_ids"), return_value=set()),
        patch(_p("_xi_baseline"), return_value=None),
        patch(
            _p("_score_offer"),
            side_effect=[
                _scored("A", offers.REC_REJECT),
                _scored("B", offers.REC_REJECT),
            ],
        ),
        patch(_p("send_telegram_message")) as send,
    ):
        result = offers.run_offers_inbox(ctx)

    assert result["muted"] == 2 and result["actionable"] == 0
    assert send.call_count == 1  # one digest, not two offers
    assert "reply_markup" not in send.call_args.kwargs


def test_an_actionable_offer_still_arrives_with_its_buttons():
    ctx = _ctx_with_offers([{"id": 1}, {"id": 2}])
    with (
        patch(_p("require_telegram"), return_value=("tok", "chat")),
        patch(_p("_starter_ids"), return_value=set()),
        patch(_p("_xi_baseline"), return_value=None),
        patch(
            _p("_score_offer"),
            side_effect=[
                _scored("Vendible", offers.REC_ACCEPT),
                _scored("No", offers.REC_REJECT),
            ],
        ),
        patch(_p("send_telegram_message")) as send,
    ):
        result = offers.run_offers_inbox(ctx)

    assert result == {"sent": 2, "offers": 2, "actionable": 1, "muted": 1}
    with_buttons = [c for c in send.call_args_list if "reply_markup" in c.kwargs]
    assert len(with_buttons) == 1


# --- one squad: the trader's sells and the minimum squad ---------------------


def _accept(player_id, vs_market_pct=0.0):
    return {
        "offer_id": player_id,
        "player_id": player_id,
        "recommendation": offers.REC_ACCEPT,
        "reasons": ["plusvalía"],
        "vs_market_pct": vs_market_pct,
    }


def test_offers_that_would_take_the_squad_below_its_minimum_are_held_back():
    """The trader already sells two of seventeen; the squad cannot lose more
    without dropping under fifteen, however good each offer looks alone."""
    scored = [_accept(3), _accept(4)]
    offers.apply_squad_floor(scored, squad_size=17, trader_sells={1, 2}, min_squad=15)
    assert [s["recommendation"] for s in scored] == [offers.REC_DOUBTFUL] * 2
    assert all(s["floor_held"] for s in scored)
    assert all(any("15" in r for r in s["reasons"]) for s in scored)


def test_the_floor_is_the_tools_own_and_says_what_it_protects():
    """The league's fifteen is a draft rule only. In season the floor is an
    eleven, three reserves and two spare — at 14 every signing was matched by
    a sale and one injury left a line without cover (11/11) — and the note
    must not read as a league rule."""
    from packages.biwenger_tools.api import config

    assert config.TRADER_MIN_SQUAD == 16
    scored = [_accept(3)]
    offers.apply_squad_floor(scored, squad_size=16, trader_sells=set(), min_squad=16)
    reason = scored[0]["reasons"][-1]
    assert "el mínimo es" not in reason
    assert "suplentes" in reason


def test_the_room_left_goes_to_the_offer_furthest_over_the_market():
    scored = [_accept(3, vs_market_pct=1.0), _accept(4, vs_market_pct=20.0)]
    offers.apply_squad_floor(scored, squad_size=16, trader_sells=set(), min_squad=15)
    by_id = {s["player_id"]: s["recommendation"] for s in scored}
    assert by_id == {3: offers.REC_DOUBTFUL, 4: offers.REC_ACCEPT}


def test_an_offer_for_a_player_the_trader_sells_says_so_and_stays_accepted():
    scored = [_accept(1)]
    offers.apply_squad_floor(scored, squad_size=15, trader_sells={1}, min_squad=15)
    assert scored[0]["recommendation"] == offers.REC_ACCEPT
    assert any("trader" in r for r in scored[0]["reasons"])


def test_offers_held_back_by_the_floor_arrive_as_one_summary_line():
    """25/10: three offers the squad could not take arrived as three cards
    with buttons and distracted. They are worth knowing, not acting on: one
    line names them, and `/ofertas` still shows each in full."""
    held = dict(_accept(2), recommendation=offers.REC_DOUBTFUL, floor_held=True)
    ctx = _ctx_with_offers([{"id": 1}, {"id": 2}])
    with (
        patch(_p("require_telegram"), return_value=("tok", "chat")),
        patch(_p("send_telegram_message")) as mock_send,
        patch(_p("send_rich_message")) as mock_rich,
        patch(_p("_starter_ids"), return_value=set()),
        patch(_p("_score_offer"), side_effect=[_accept(1), held]),
        patch(_p("apply_squad_floor")),
        patch(
            _p("_format_offer_message"), side_effect=lambda s: f"offer {s['offer_id']}"
        ),
    ):
        offers.run_offers_inbox(ctx, only_accept=True)
    texts = [c.kwargs["text"] for c in mock_send.call_args_list]
    assert texts == ["offer 1"]
    parked = mock_rich.call_args.kwargs
    assert (
        "aparcada" in parked["fallback_text"]
        and "offer 2" not in parked["fallback_text"]
    )
    assert "<table" in parked["rich_html"] and parked.get("reply_markup") is None


def test_a_starter_with_cover_is_not_called_squad_filler():
    rec, reasons = offers._recommend(
        sf=395, roi_pct=39.0, vs_market_pct=0.0, is_starter=True, xi_loss=20
    )
    assert rec == offers.REC_ACCEPT
    assert not any("Fondo de armario" in r for r in reasons)
    assert any("Titular con recambio" in r and "20 SF" in r for r in reasons)


def test_an_unread_squad_holds_no_offer_back():
    scored = [_accept(3)]
    offers.apply_squad_floor(scored, squad_size=0, trader_sells=set(), min_squad=15)
    assert scored[0]["recommendation"] == offers.REC_ACCEPT


def test_a_sale_the_trader_already_closed_is_not_counted_twice():
    """Live: the sold player has left the squad read already; he must not be
    subtracted again from the room above the minimum."""
    scored = [_accept(3)]
    offers.apply_squad_floor(
        scored, squad_size=16, trader_sells={1}, min_squad=15, squad_ids={2, 3}
    )
    assert scored[0]["recommendation"] == offers.REC_ACCEPT


def test_the_floor_reason_names_the_trader_only_when_he_sells():
    scored = [_accept(3)]
    offers.apply_squad_floor(scored, squad_size=15, trader_sells=set(), min_squad=15)
    (reason,) = [r for r in scored[0]["reasons"] if "15" in r]
    assert "trader" not in reason and "tienes 15" in reason.lower()


# --- accepting without the tap: OFFERS_AUTO_ACCEPT ---------------------------

from packages.biwenger_tools.api.logic.lineup import DEF, FWD, GK, MID  # noqa: E402


def _row(bw_id, sf, position):
    return {
        "bw_id": bw_id,
        "name": f"P{bw_id}",
        "price": 2_000_000,
        "position_id": position,
        "alt_positions": [],
        "jp_player": {
            "status": "ok",
            "nextMatch": {"status": "pending", "playerInLineup": True},
            "predict": [{"type": 2, "rate": sf}],
        },
    }


def _team():
    """A 4-4-2 eleven, a spare keeper, and a bench of two defenders and two
    midfielders: P40 and P41 cover defence, P50 and P51 midfield."""
    return (
        [_row(1, 500, GK)]
        + [_row(10 + i, 500, DEF) for i in range(4)]
        + [_row(20 + i, 500, MID) for i in range(4)]
        + [_row(30 + i, 500, FWD) for i in range(2)]
        + [_row(2, 100, GK)]
        + [_row(40, 200, DEF), _row(41, 150, DEF)]
        + [_row(50, 200, MID), _row(51, 150, MID)]
    )


def _offer_for(player_id, amount=3_000_000, offer_id=None, pct=10.0):
    return {
        **_accept(player_id, vs_market_pct=pct),
        "offer_id": offer_id or player_id,
        "offer_amount": amount,
        "is_starter": False,
        "name": f"P{player_id}",
    }


def _xi(team):
    from packages.biwenger_tools.api.logic import lineup

    return lineup.xi_snapshot([dict(r) for r in team])["starter_ids"]


def _picks(scored, team=None, min_squad=11, trader_sells=frozenset(), xi=True):
    team = team or _team()
    return offers.auto_accept_picks(
        scored,
        team,
        _xi(team) if xi else None,
        min_squad=min_squad,
        trader_sells=set(trader_sells),
    )


def test_auto_accept_takes_a_bench_player_s_accepted_offer():
    assert [s["offer_id"] for s in _picks([_offer_for(40)])] == [40]


def test_auto_accept_never_takes_an_offer_that_is_not_one_player_sold():
    assert _picks([{**_offer_for(40), "one_player_sale": False}]) == []


@pytest.mark.parametrize(
    "asked",
    [
        {"requestedPlayers": [99, 98], "type": "purchase"},
        {"requestedPlayers": [99], "type": "loan"},
    ],
)
def test_an_offer_for_two_players_or_a_loan_is_left_to_the_owner(asked):
    """Its amount says nothing against the price of the first player alone."""
    ctx = MagicMock()
    ctx.biwenger_players = {99: {"name": "A", "price": 1_000_000, "position": 2}}
    scored = offers._score_offer(
        {"id": 1, "amount": 9_000_000, **asked}, ctx, {}, set()
    )
    assert scored["recommendation"] == offers.REC_DOUBTFUL
    assert "mírala en la app" in scored["reasons"][0]
    assert scored["one_player_sale"] is False


def test_auto_accept_never_takes_a_starter_of_the_best_eleven():
    assert _picks([_offer_for(10)]) == []


def test_auto_accept_never_takes_a_player_in_the_saved_lineup():
    assert _picks([{**_offer_for(40), "is_starter": True}]) == []


def test_auto_accept_never_takes_a_goalkeeper():
    assert _picks([_offer_for(2)]) == []


def test_auto_accept_only_takes_offers_scored_accept_and_not_held():
    doubtful = {**_offer_for(40), "recommendation": offers.REC_DOUBTFUL}
    held = {**_offer_for(41), "floor_held": True}
    assert _picks([doubtful, held]) == []


def test_auto_accept_leaves_the_trader_s_sales_to_the_trader():
    assert _picks([_offer_for(40)], trader_sells={40}) == []


def test_auto_accept_stands_down_without_the_best_eleven():
    assert _picks([_offer_for(40)], xi=False) == []


def test_auto_accept_keeps_the_last_reserve_of_a_line():
    """P40 and P41 both cover defence: one may go, not both."""
    picked = _picks([_offer_for(40, pct=30.0), _offer_for(41, pct=5.0)])
    assert [s["offer_id"] for s in picked] == [40]


def test_auto_accept_rechecks_the_minimum_squad_after_each_sale():
    team = _team()
    picked = _picks(
        [_offer_for(40, pct=30.0), _offer_for(50, pct=20.0)],
        team=team,
        min_squad=len(team) - 1,
    )
    assert [s["offer_id"] for s in picked] == [40]


def test_auto_accept_takes_one_offer_per_player_the_best():
    picked = _picks(
        [
            _offer_for(40, amount=3_000_000, offer_id=7),
            _offer_for(40, amount=3_500_000, offer_id=8),
        ]
    )
    assert [s["offer_id"] for s in picked] == [8]


def _inbox_run(mode, auto_accept=True, decide=None):
    ctx = _ctx_with_offers([{"id": 40}])
    ctx.biwenger.decide_offer.side_effect = decide or (
        lambda *_: {"status": "processed"}
    )
    with (
        patch.object(offers.config, "OFFERS_AUTO_ACCEPT", mode),
        patch.object(offers.config, "TRADER_MIN_SQUAD", 11),
        patch(_p("require_telegram"), return_value=("tok", "chat")),
        patch(_p("send_telegram_message")) as mock_send,
        patch(_p("_starter_ids"), return_value=set()),
        patch(_p("build_squad_rows"), return_value=_team()),
        patch(_p("_score_offer"), side_effect=[_offer_for(40)]),
        patch(
            _p("_format_offer_message"),
            side_effect=lambda s: "card " + " ".join(s["reasons"]),
        ),
    ):
        result = offers.run_offers_inbox(ctx, only_accept=True, auto_accept=auto_accept)
    return ctx, mock_send, result


def test_auto_accept_live_accepts_once_and_says_so_without_buttons():
    ctx, mock_send, result = _inbox_run("live")
    ctx.biwenger.decide_offer.assert_called_once_with(40, offers.DECISION_ACCEPT)
    (call,) = mock_send.call_args_list
    assert "aceptada" in call.kwargs["text"].lower()
    assert call.kwargs.get("reply_markup") is None
    assert result["auto_accepted"] == [40]


def test_an_auto_accepted_offer_is_logged_with_who_decided(_no_offer_log):
    _inbox_run("live")
    _no_offer_log.record.assert_called_once()
    ((args, _),) = _no_offer_log.record_decision.call_args_list
    assert args[:3] == (40, offers.DECISION_ACCEPT, "auto")


def test_auto_accept_dry_run_says_what_it_would_do_and_keeps_the_buttons():
    ctx, mock_send, result = _inbox_run("dry_run")
    ctx.biwenger.decide_offer.assert_not_called()
    (call,) = mock_send.call_args_list
    assert "la aceptaría" in call.kwargs["text"]
    assert call.kwargs.get("reply_markup") is not None
    assert result["auto_accept_would"] == [40]


def test_auto_accept_acts_only_on_exactly_live():
    for mode in ("on", "true", "off", ""):
        ctx, _, _ = _inbox_run(mode)
        ctx.biwenger.decide_offer.assert_not_called()


def test_auto_accept_never_runs_on_demand():
    ctx, _, _ = _inbox_run("live", auto_accept=False)
    ctx.biwenger.decide_offer.assert_not_called()


def test_a_failed_auto_accept_is_tried_once_and_falls_back_to_the_card():
    def boom(*_):
        raise RuntimeError("biwenger down")

    ctx, mock_send, result = _inbox_run("live", decide=boom)
    assert ctx.biwenger.decide_offer.call_count == 1
    (call,) = mock_send.call_args_list
    assert call.kwargs.get("reply_markup") is not None
    assert result["auto_accepted"] == []


def test_selling_the_only_captain_costs_the_eleven_his_armband():
    """The loss is measured in the eleven's value, captain included: without
    the cheap captain the eleven may sum more and still be worth less."""
    from packages.biwenger_tools.api.logic import lineup

    dear = [
        {**_row(1, 500, GK), "price": 5_000_000},
        *[{**_row(10 + i, 500, DEF), "price": 5_000_000} for i in range(4)],
        *[{**_row(20 + i, 500, MID), "price": 5_000_000} for i in range(4)],
        *[{**_row(30 + i, 500, FWD), "price": 5_000_000} for i in range(2)],
        {**_row(34, 480, FWD), "price": 5_000_000},
    ]
    captain = {**_row(40, 470, FWD), "price": 2_000_000}
    team = dear + [captain]
    base = lineup.xi_snapshot(team)
    impact = offers._xi_impact(team, 40, base)
    assert impact["xi_loss"] > 0


def test_the_inbox_and_a_settled_decision_are_logged(_no_offer_log):
    offers.offers_log.record.assert_not_called()
    with (
        patch(_p("require_telegram"), return_value=("t", "c")),
        patch(_p("build_biwenger_session")) as session,
        patch(_p("send_telegram_message")),
    ):
        session.return_value.decide_offer.return_value = {"status": "processed"}
        offers.run_offer_decision(11, offers.DECISION_ACCEPT)
    ((args, _),) = _no_offer_log.record_decision.call_args_list
    assert args[:3] == (11, offers.DECISION_ACCEPT, "owner")


def test_parked_offers_go_as_a_table_with_amounts_that_do_not_break():
    parked = [
        {"name": "Copete", "offer_amount": 2_223_600},
        {"name": "R&R", "offer_amount": 3_000_000},
    ]
    rich = offers._format_parked_rich(parked, 15)
    assert "2 ofertas aparcadas" in rich and "<table striped compact>" in rich
    assert rich.index("R&amp;R") < rich.index("Copete")
    assert "2.223.600\u00a0€" in rich
