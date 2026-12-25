"""Unit tests for `api/logic/digests.run_daily` — the cron orchestration.

Covers the credential-missing short-circuit, the auto-bid chaining and
its swallow-on-failure behaviour. The HTTP route is tested in
`test_routes.py`.
"""

from contextlib import ExitStack
from datetime import datetime
from unittest.mock import MagicMock, patch

import pytest

from core.constants import MADRID_TZ
from packages.biwenger_tools.api.logic import actions, projection_ledger_store


def _patches(target):
    return f"packages.biwenger_tools.api.logic.digests.{target}"


@pytest.fixture(autouse=True)
def runs():
    """The day is free unless a test says otherwise; nothing reaches Firestore."""
    with (
        patch(_patches("digest_runs.claim"), return_value=True) as claim,
        patch(_patches("digest_runs.finish")) as finish,
    ):
        yield claim, finish


def test_a_second_delivery_on_the_same_day_does_nothing(runs):
    claim, finish = runs
    claim.return_value = False
    with patch(_patches("_run_daily_inner")) as inner:
        from packages.biwenger_tools.api.logic import digests

        result = digests.run_daily()
    inner.assert_not_called()
    finish.assert_not_called()
    assert result == {"sent": 0, "reason": "already_ran"}


def test_a_run_is_marked_done_when_it_completes(runs):
    _, finish = runs
    with patch(_patches("_run_daily_inner"), return_value={"sent": 2}):
        from packages.biwenger_tools.api.logic import digests

        digests.run_daily()
    assert finish.call_args.kwargs["ok"] is True


def test_a_run_that_raises_is_marked_failed_so_it_can_be_retried(runs):
    _, finish = runs
    with (
        patch(_patches("_run_daily_inner"), side_effect=RuntimeError("boom")),
        patch(_patches("_notify_digest_failure")),
        pytest.raises(RuntimeError),
    ):
        from packages.biwenger_tools.api.logic import digests

        digests.run_daily()
    assert finish.call_args.kwargs["ok"] is False


def _build_ctx(biwenger):
    """Wrap a Biwenger mock in an OrchestratorContext for `build_context` to
    return. Pulled out so every test stays on the same wiring."""
    from packages.biwenger_tools.api.logic.orchestration import OrchestratorContext

    return OrchestratorContext(
        biwenger=biwenger,
        biwenger_players={},
        jp_index={"by_name": {}, "by_slug": {}},
    )


def test_run_daily_skips_send_when_telegram_creds_missing():
    biwenger = MagicMock()
    biwenger.user_id = 1
    with (
        patch(_patches("config")) as mock_cfg,
        patch(_patches("build_context"), return_value=_build_ctx(biwenger)),
        patch(_patches("require_telegram"), return_value=None) as mock_creds,
        patch(_patches("send_image_or_text_fallback")) as mock_send,
    ):
        mock_cfg.USER_SQUAD_URL = "x/{manager_id}"
        mock_cfg.MARKET_URL = "x"

        from packages.biwenger_tools.api.logic import digests

        result = digests.run_daily()
    assert result["sent"] == 0
    assert result["reason"] == "telegram_credentials_missing"
    mock_send.assert_not_called()
    mock_creds.assert_called_once()


def _digest_env(
    *,
    auto_bid_result=None,
    auto_bid_raises=None,
    offers_result=None,
    offers_raises=None,
    paused_until="",
    round_data=None,
    round_raises=None,
    rounds_by_id=None,
):
    """Helper: wire `run_daily`'s collaborators so only the varying step changes.

    `round_data`/`round_raises` control `biwenger.get_round()` for the
    projection ledger step; left unset, it returns `None`, which
    `projection_ledger.target_round` treats as "cannot confirm a kickoff" —
    the step skips, exactly as it did before this step existed.
    `rounds_by_id` answers `get_round(id)`, the round read whole.
    """
    stack = ExitStack()
    mock_cfg = stack.enter_context(patch(_patches("config")))
    biwenger = MagicMock()
    biwenger.user_id = 1
    biwenger.get_manager_squad.return_value = []
    biwenger.get_market_players.return_value = []
    if round_raises is not None:
        biwenger.get_round.side_effect = round_raises
    elif rounds_by_id is not None:
        biwenger.get_round.side_effect = lambda round_id=None: (
            round_data if round_id is None else rounds_by_id.get(round_id)
        )
    else:
        biwenger.get_round.return_value = round_data
    stack.enter_context(
        patch(_patches("build_context"), return_value=_build_ctx(biwenger))
    )
    # `require_telegram` reads orchestration.config — patch the helper itself
    # to dodge the cross-module config indirection.
    stack.enter_context(
        patch(_patches("require_telegram"), return_value=("tok", "chat"))
    )
    mock_send = stack.enter_context(
        patch(_patches("send_image_or_text_fallback"), return_value=True)
    )
    # `build_table_image` runs synchronously before `_send_image` — patching
    # the renderer avoids matplotlib choking on the empty-row stub data.
    stack.enter_context(patch(_patches("build_table_image"), return_value=b""))
    if auto_bid_raises is not None:
        mock_auto_bid = stack.enter_context(
            patch(_patches("auto_bid.run_auto_bid"), side_effect=auto_bid_raises)
        )
    else:
        mock_auto_bid = stack.enter_context(
            patch(_patches("auto_bid.run_auto_bid"), return_value=auto_bid_result or {})
        )

    # The offers inbox step. Default: silent (empty inbox).
    if offers_raises is not None:
        mock_offers = stack.enter_context(
            patch(_patches("offers.run_offers_inbox"), side_effect=offers_raises)
        )
    else:
        mock_offers = stack.enter_context(
            patch(
                _patches("offers.run_offers_inbox"),
                return_value=offers_result or {"sent": 0, "offers": 0},
            )
        )

    # The trading step writes Firestore; tests that need it re-patch it.
    stack.enter_context(patch(_patches("trader_run.run"), return_value={}))
    stack.enter_context(patch(_patches("daily_record.run"), return_value={}))
    # Firestore is each store's own test's subject; unpatched, a store builds a
    # real client that waits out the metadata server's timeout.
    stack.enter_context(patch(_patches("digest_runs.claim"), return_value=True))
    stack.enter_context(patch(_patches("digest_runs.finish")))
    ledger = (
        "packages.biwenger_tools.api.logic.projection_ledger_capture"
        ".projection_ledger_store"
    )
    stack.enter_context(patch(f"{ledger}.read", return_value=None))
    stack.enter_context(patch(f"{ledger}.list_all", return_value=[]))

    mock_cfg.USER_SQUAD_URL = "x/{manager_id}"
    mock_cfg.MARKET_URL = "x"
    mock_cfg.AUTO_BID_PAUSED_UNTIL = paused_until
    return stack, mock_send, mock_auto_bid, mock_offers


def test_run_daily_chains_auto_bid_after_sending_images():
    """`run_daily` must call `auto_bid.run_auto_bid()` exactly once, after
    both PNGs have been sent — that's what gives the chat a clean
    squad → market → bids ordering."""
    stack, mock_send, mock_auto_bid, _ = _digest_env(
        auto_bid_result={"bid_count": 2, "skipped_count": 3, "total_bid_eur": 4_000_000}
    )
    try:
        from packages.biwenger_tools.api.logic import digests

        result = digests.run_daily()
    finally:
        stack.close()

    mock_auto_bid.assert_called_once()
    # 2 image sends happened first (my team + market).
    assert mock_send.call_count == 2
    assert result["sent"] == 2
    assert result["auto_bid"]["bid_count"] == 2


def test_run_daily_swallows_auto_bid_failure_and_still_returns_digest_summary():
    """A broken auto-bid run must not lose the digest we already sent. The
    summary surfaces the error, but the route stays 200 OK."""
    stack, mock_send, mock_auto_bid, _ = _digest_env(
        auto_bid_raises=RuntimeError("biwenger 503")
    )
    mock_text = stack.enter_context(patch(_patches("send_telegram_message")))
    try:
        from packages.biwenger_tools.api.logic import digests

        result = digests.run_daily()
    finally:
        stack.close()

    mock_auto_bid.assert_called_once()
    assert mock_send.call_count == 2
    assert result["sent"] == 2
    assert "error" in result["auto_bid"]
    assert "biwenger 503" in result["auto_bid"]["error"]
    warnings = [
        c.kwargs["text"]
        for c in mock_text.call_args_list
        if "pujas automáticas han fallado" in c.kwargs["text"]
    ]
    assert len(warnings) == 1


def test_run_daily_continues_to_auto_bid_when_first_photo_fails():
    """Regression for 22–23/06/2026 incidents: sendPhoto stalled past the
    gunicorn timeout, the digest died at the first image, and auto-bid
    never ran. The fix: photo failure is now caught per-image, replaced
    by a text fallback, and the rest of the digest (mercado + auto-bid)
    continues to run."""
    stack, mock_send, mock_auto_bid, _ = _digest_env(
        auto_bid_result={"bid_count": 1, "skipped_count": 0, "total_bid_eur": 1_000_000}
    )
    mock_send.return_value = False  # both photos fail
    try:
        from packages.biwenger_tools.api.logic import digests

        result = digests.run_daily()
    finally:
        stack.close()

    assert mock_send.call_count == 2
    mock_auto_bid.assert_called_once()
    assert result["sent"] == 0
    assert result["auto_bid"]["bid_count"] == 1


def test_run_daily_writes_the_projection_ledger_for_the_round_it_targets():
    """The current round has already kicked off (the usual 07:15 state
    under *jornada única*), so the snapshot is written for `next`, the
    round the lineup pick actually lands on — not `get_round()`'s own `id`."""
    now = datetime.now(MADRID_TZ)
    past = int(now.timestamp()) - 3600
    future = int(now.timestamp()) + 3600
    round_data = {
        "id": 4901,
        "name": "Jornada 3",
        "games": [{"status": "finished", "date": past}],
        "next": {"id": 4904, "name": "Jornada 6", "games": [{"date": future}]},
    }
    whole = {"id": 4904, "name": "Jornada 6", "games": [{"date": future}]}
    stack, mock_send, _, _ = _digest_env(
        round_data=round_data, rounds_by_id={4904: whole}
    )
    capture_store = (
        "packages.biwenger_tools.api.logic.projection_ledger_capture"
        ".projection_ledger_store.write"
    )
    try:
        with patch(capture_store) as mock_write:
            from packages.biwenger_tools.api.logic import digests

            digests.run_daily()
    finally:
        stack.close()

    # Once, not twice: the digest chains the lineup pick, and the capture
    # hangs off that pick rather than off the digest as well.
    mock_write.assert_called_once()
    written = mock_write.call_args[0][0]
    assert written["round_id"] == 4904
    assert written["round_name"] == "Jornada 6"


def test_run_daily_skips_the_projection_ledger_when_the_round_cannot_be_confirmed():
    """No games data for either round: writing would be a guess about
    whether the matchday has started, so nothing is written."""
    stack, mock_send, _, _ = _digest_env(round_data={"id": 4901, "games": []})
    capture_store = (
        "packages.biwenger_tools.api.logic.projection_ledger_capture"
        ".projection_ledger_store.write"
    )
    try:
        with patch(capture_store) as mock_write:
            from packages.biwenger_tools.api.logic import digests

            digests.run_daily()
    finally:
        stack.close()

    mock_write.assert_not_called()


def test_run_daily_swallows_a_projection_ledger_failure():
    """A broken round read must not cost the digest already sent, or the
    lineup / auto-bid steps that follow it."""
    stack, mock_send, mock_auto_bid, _ = _digest_env(
        round_raises=RuntimeError("biwenger 503"),
        auto_bid_result={"bid_count": 0, "skipped_count": 0, "total_bid_eur": 0},
    )
    try:
        from packages.biwenger_tools.api.logic import digests

        result = digests.run_daily()
    finally:
        stack.close()

    assert mock_send.call_count == 2
    mock_auto_bid.assert_called_once()
    assert result is not None


def test_send_image_or_text_fallback_sends_text_on_telegram_delivery_error():
    """When `sendPhoto` raises, the helper must post a text fallback so the
    user still sees the section landed even if Telegram refused the image."""
    from core.sdk.telegram import TelegramDeliveryError
    from packages.biwenger_tools.api.logic import orchestration

    orch = "packages.biwenger_tools.api.logic.orchestration."
    with (
        patch(
            orch + "send_telegram_photo_or_raise",
            side_effect=TelegramDeliveryError("boom"),
        ),
        patch(orch + "send_telegram_message") as mock_text,
        patch(orch + "time.sleep"),
    ):
        ok = orchestration.send_image_or_text_fallback(
            "tok", "chat", b"img", "Mi equipo"
        )

    assert ok is False
    mock_text.assert_called_once()
    text = mock_text.call_args.kwargs.get("text", "")
    assert "Mi equipo" in text
    assert "no salió" in text


def test_run_daily_notifies_telegram_when_inner_raises():
    """A top-level failure (e.g. Biwenger 5xx during build_context) must
    surface a Telegram message before propagating, so the user doesn't
    suffer silent failures like the 22–23/06 incidents."""
    from packages.biwenger_tools.api.logic import digests

    with (
        patch(_patches("_run_daily_inner"), side_effect=RuntimeError("biwenger 503")),
        patch(_patches("require_telegram"), return_value=("tok", "chat")),
        patch(_patches("send_telegram_message")) as mock_send,
    ):
        try:
            digests.run_daily()
        except RuntimeError:
            pass

    mock_send.assert_called_once()
    text = mock_send.call_args.kwargs.get("text", "")
    assert "Digest diario falló" in text
    assert "biwenger 503" in text


# --- section resilience -----------------------------------------------------


def test_run_daily_market_survives_team_section_failure():
    """A broken "Mi equipo" section (fetch, rows or render) must not kill
    the market image nor the auto-bid step — the chat gets a short
    failure note for the dead section and the digest continues."""

    def _boom_on_team(rows, title, extra_cols=None, show_total_value=False):
        if title == "Mi equipo":
            raise RuntimeError("render boom")
        return b""

    stack, mock_send, mock_auto_bid, _ = _digest_env(
        auto_bid_result={"bid_count": 0, "skipped_count": 0}
    )
    stack.enter_context(patch(_patches("build_table_image"), side_effect=_boom_on_team))
    mock_text = stack.enter_context(patch(_patches("send_telegram_message")))
    try:
        from packages.biwenger_tools.api.logic import digests

        result = digests.run_daily()
    finally:
        stack.close()

    # Only the market image went out; the team section degraded to a note.
    assert mock_send.call_count == 1
    assert mock_send.call_args.args[3] == "Mercado"
    mock_auto_bid.assert_called_once()
    assert result["sent"] == 1
    notes = [c.kwargs.get("text", "") for c in mock_text.call_args_list]
    assert any("Mi equipo" in n for n in notes)


# --- auto-bid pause ----------------------------------------------------------


def test_run_daily_skips_auto_bid_while_paused():
    """While today < AUTO_BID_PAUSED_UNTIL the digest must not bid; it posts
    a pause note instead and the summary carries the resume date."""
    stack, mock_send, mock_auto_bid, mock_offers = _digest_env(
        paused_until="2999-01-01"
    )
    mock_text = stack.enter_context(patch(_patches("send_telegram_message")))
    try:
        from packages.biwenger_tools.api.logic import digests

        result = digests.run_daily()
    finally:
        stack.close()

    mock_auto_bid.assert_not_called()
    mock_offers.assert_called_once()  # offers analysis stays active
    assert mock_send.call_count == 2  # team + market images still sent
    assert result["auto_bid"] == {"paused_until": "2999-01-01"}
    note = mock_text.call_args.kwargs.get("text", "")
    assert "pausadas" in note
    assert "/pujar" in note


def test_run_daily_runs_auto_bid_once_pause_expired():
    """A past AUTO_BID_PAUSED_UNTIL re-enables bidding with no deploy."""
    stack, _, mock_auto_bid, _ = _digest_env(
        paused_until="2000-01-01", auto_bid_result={"bid_count": 1}
    )
    try:
        from packages.biwenger_tools.api.logic import digests

        result = digests.run_daily()
    finally:
        stack.close()

    mock_auto_bid.assert_called_once()
    assert result["auto_bid"]["bid_count"] == 1


def test_run_daily_ignores_malformed_pause_date():
    """A typo in AUTO_BID_PAUSED_UNTIL must never disable bidding."""
    stack, _, mock_auto_bid, _ = _digest_env(
        paused_until="septiembre", auto_bid_result={"bid_count": 0}
    )
    try:
        from packages.biwenger_tools.api.logic import digests

        digests.run_daily()
    finally:
        stack.close()

    mock_auto_bid.assert_called_once()


# --- offers inbox chained at the end --------------------------------------


def test_run_daily_chains_offers_inbox_after_auto_bid():
    """The offers step runs after auto-bid and its result is surfaced in
    the returned summary."""
    stack, _, mock_auto_bid, mock_offers = _digest_env(
        offers_result={"sent": 2, "offers": 2}
    )
    try:
        from packages.biwenger_tools.api.logic import digests

        result = digests.run_daily()
    finally:
        stack.close()

    mock_auto_bid.assert_called_once()
    mock_offers.assert_called_once()
    assert result["offers"] == {"sent": 2, "offers": 2}
    # The morning only interrupts for an offer worth taking; `/ofertas` shows all.
    assert mock_offers.call_args.kwargs.get("only_accept") is True


def test_run_daily_sends_no_league_value_snapshot():
    """Squad values are on demand (`/comparar`), not a daily message: the
    digest pays for no squad reads to rank the league."""
    stack, _, _, _ = _digest_env()
    try:
        from packages.biwenger_tools.api.logic import digests

        with patch(
            "packages.biwenger_tools.api.logic.league_compare.collect_cached"
        ) as mock_collect:
            result = digests.run_daily()
    finally:
        stack.close()

    mock_collect.assert_not_called()
    assert "league_values" not in result


def test_run_daily_runs_the_clause_summary_and_survives_its_failure():
    """The clause summary sits between the bids and the offers; if it
    raises, the offers step still runs."""
    stack, _, _, mock_offers = _digest_env()
    try:
        from packages.biwenger_tools.api.logic import digests

        with patch(
            _patches("actions.run_clause_summary"),
            side_effect=RuntimeError("board down"),
        ) as mock_watch:
            result = digests.run_daily()
    finally:
        stack.close()

    mock_watch.assert_called_once()
    mock_offers.assert_called_once()
    assert "error" in result["clauses"]


def test_run_daily_swallows_offers_inbox_failure():
    """A blown offers step must not break the digest — the auto-bid summary
    is already delivered."""
    stack, _, mock_auto_bid, mock_offers = _digest_env(
        offers_raises=RuntimeError("offers boom")
    )
    try:
        from packages.biwenger_tools.api.logic import digests

        result = digests.run_daily()
    finally:
        stack.close()

    mock_auto_bid.assert_called_once()
    mock_offers.assert_called_once()
    assert "error" in result["offers"]
    assert "offers boom" in result["offers"]["error"]


# --- the observation window is wider than the squad ------------------------


def test_the_market_is_observed_too():
    """`observe` saw ~20 squad rows while its own disagreement rate was
    measured across the whole league — roughly one sighting per two dozen
    lineups. The market rows are already built every morning, so watching them
    costs no extra Biwenger call and multiplies the sample."""
    from packages.biwenger_tools.api.logic import digests

    rows = [{"name": "X", "bw_id": 1, "jp_player": {"status": "ok"}}]
    with (
        patch.object(digests, "build_market_rows", return_value=rows),
        patch.object(digests.provider_watch, "observe") as mock_observe,
    ):
        digests._observed_market_rows(MagicMock(), object(), {}, {})
    mock_observe.assert_called_once_with(rows)


def test_a_failing_observer_never_costs_the_market_section():
    """The observer is a bystander. If it throws, the digest still sends."""
    from packages.biwenger_tools.api.logic import digests

    rows = [{"name": "X"}]
    with (
        patch.object(digests, "build_market_rows", return_value=rows),
        patch.object(
            digests.provider_watch, "observe", side_effect=RuntimeError("boom")
        ),
    ):
        assert digests._observed_market_rows(MagicMock(), object(), {}, {}) == rows


# --- the ledger follows the lineup pick, not the digest ---------------------


def test_forcing_a_lineup_pick_captures_the_projection_too():
    """`/alinear` is the button pressed when the owner wants to refine before
    the round closes — which is exactly when the projection is worth keeping.
    Hanging the capture off the digest alone meant forcing a pick recorded
    nothing."""
    from packages.biwenger_tools.api.logic import projection_ledger_capture as cap

    base = "packages.biwenger_tools.api.logic.actions"
    ctx = MagicMock()
    with (
        patch(f"{base}.projection_ledger_capture.capture") as capture,
        patch(f"{base}.require_telegram", return_value=None),
    ):
        actions.run_auto_pick_lineup(dry_run=True, ctx=ctx)

    assert capture.called, "a forced lineup pick must capture the projection"
    assert cap is not None


def test_the_digest_captures_once_not_twice():
    """The digest chains the lineup pick, so a second capture of its own
    would write the same document twice every morning."""
    import inspect

    from packages.biwenger_tools.api.logic import digests as digests_module

    source = inspect.getsource(digests_module)
    assert "projection_ledger_capture.capture" not in source, (
        "the digest must not capture separately — it chains the lineup pick, "
        "which captures"
    )


# --- collecting a finished round's outcome, without a human ----------------


def test_the_lineup_pick_also_collects_one_finished_round():
    """Depending on somebody remembering to run a script is how a ledger ends
    up half empty. One round per run, so a backlog drains a round a day
    instead of spending the morning's request budget in a spike."""
    from packages.biwenger_tools.api.logic import projection_ledger_capture as cap

    ctx = MagicMock()
    ctx.biwenger.get_round.return_value = {
        "id": 10,
        "games": [],
        "season": {"rounds": [{"id": 8, "status": "finished"}]},
    }
    stored = [{"season": "26-27", "round_id": 8, "blended_xi": {}, "jp_only_xi": {}}]
    base = "packages.biwenger_tools.api.logic.projection_ledger_capture"
    with (
        patch(f"{base}.projection_ledger_store.list_all", return_value=stored),
        patch(f"{base}._outcome_for", return_value=({"applied_total": 41}, [])),
        patch(f"{base}.projection_ledger_store.write_actual") as write_actual,
    ):
        cap.collect(ctx)

    write_actual.assert_called_once()
    assert write_actual.call_args[0][1] == 8


def test_collecting_never_costs_the_lineup():
    """It runs beside a step that applies a lineup unattended; a rate limit
    on a reporting read must not reach it."""
    from packages.biwenger_tools.api.logic import projection_ledger_capture as cap

    ctx = MagicMock()
    ctx.biwenger.get_round.side_effect = RuntimeError("429")
    assert "error" in cap.collect(ctx)


# --- the images carry no calendar column ---------------------------------------


def test_the_digest_market_and_squad_carry_no_calendar_column():
    """Biwenger stopped publishing fixture difficulty: the column is gone
    rather than an empty "Calendario" on every row."""
    stack, _, _, _ = _digest_env()
    try:
        from packages.biwenger_tools.api.logic import digests

        mock_image = stack.enter_context(
            patch(_patches("build_table_image"), return_value=b"")
        )
        digests.run_daily()
    finally:
        stack.close()

    by_title = {c.args[1]: c.kwargs for c in mock_image.call_args_list}
    assert not by_title["Mercado"].get("extra_cols")
    assert not by_title["Mi equipo"].get("extra_cols")


# --- the trading step ----------------------------------------------------------


def test_the_trader_plans_on_the_rows_and_rounds_the_digest_already_read():
    """No second squad, market or calendar read: the step reuses them."""
    stack, _, _, _ = _digest_env(round_data={"id": 1, "season": {"rounds": []}})
    try:
        from packages.biwenger_tools.api.logic import digests

        with patch(_patches("trader_run.run"), return_value={"mode": "dry_run"}) as run:
            result = digests.run_daily()
    finally:
        stack.close()

    run.assert_called_once()
    _, squad_rows, market_rows, rounds = run.call_args.args
    assert squad_rows == [] and market_rows == []
    assert rounds == [{"id": 1, "season": {"rounds": []}}]
    assert result["trader"] == {"mode": "dry_run"}


def test_without_the_squad_the_day_s_prices_are_still_stored():
    """The prices come from the catalogue, not the squad: a failed squad read
    must not leave a hole in the history the streaks are read from."""
    from packages.biwenger_tools.api.logic import digests

    ctx = MagicMock()
    with (
        patch(_patches("trader_run.run")) as run,
        patch(_patches("trader_run.store_prices")) as store,
    ):
        result = digests._safe_run_trader(ctx, {"squad": None}, [], "t", "c")

    run.assert_not_called()
    store.assert_called_once_with(ctx, [])
    assert result == {"skipped": "squad rows unavailable"}


def test_a_failing_trader_never_costs_the_digest():
    stack, _, _, mock_offers = _digest_env()
    try:
        from packages.biwenger_tools.api.logic import digests

        with patch(_patches("trader_run.run"), side_effect=RuntimeError("fs down")):
            result = digests.run_daily()
    finally:
        stack.close()

    mock_offers.assert_called_once()
    assert "fs down" in result["trader"]["error"]


def test_the_trader_runs_before_the_offers_and_hands_them_its_sells():
    """The offers step must know who the trader is selling, or the two can
    sell the squad below its minimum between them."""
    stack, _, _, mock_offers = _digest_env()
    order = []
    mock_offers.side_effect = lambda *a, **k: order.append("offers") or {}
    try:
        from packages.biwenger_tools.api.logic import digests

        with patch(
            _patches("trader_run.run"),
            side_effect=lambda *a, **k: order.append("trader") or {"selling": [7, 8]},
        ):
            digests.run_daily()
    finally:
        stack.close()

    assert order == ["trader", "offers"]
    assert mock_offers.call_args.kwargs["trader_sells"] == {7, 8}


def test_auto_bid_runs_again_with_the_money_the_trader_raised():
    """9/11: Aubameyang was skipped for cash at 07:15, then the trader sold
    Lemar for 4.17 M a moment later and the money sat unused until the next
    morning. A sale is followed by a second auto-bid pass; the first pass's
    bids are in its log, so it does not repeat them."""
    stack, _, mock_auto_bid, _ = _digest_env()
    try:
        from packages.biwenger_tools.api.logic import digests

        with patch(_patches("trader_run.run"), return_value={"sold": [11196]}):
            result = digests.run_daily()
    finally:
        stack.close()

    assert mock_auto_bid.call_count == 2
    assert mock_auto_bid.call_args.kwargs == {"quiet_if_idle": True}
    assert "auto_bid_after_sales" in result


def _digest_with_a_held_summary(trader, send_raises=None):
    """Run the digest with auto-bid holding its summary; `(result, sends)`."""
    stack, _, _, _ = _digest_env(
        auto_bid_result={"bid_count": 0, "sent": 0, "held": {"day": "d"}}
    )
    try:
        from packages.biwenger_tools.api.logic import digests

        with (
            patch(_patches("trader_run.run"), side_effect=trader),
            patch(
                _patches("auto_bid.send_held"), return_value=1, side_effect=send_raises
            ) as send,
        ):
            result = digests.run_daily()
    finally:
        stack.close()
    return result, send


def test_the_held_auto_bid_summary_goes_out_with_the_trader_s_bids():
    result, send = _digest_with_a_held_summary(
        lambda *a, **k: {"bid": [5], "bid_amounts": [3_000_000]}
    )
    send.assert_called_once_with({"day": "d"}, {5: 3_000_000})
    assert result["auto_bid"] == {"bid_count": 0, "sent": 1}


def test_a_trader_that_fails_does_not_cost_the_held_summary():
    result, send = _digest_with_a_held_summary(RuntimeError("down"))
    send.assert_called_once_with({"day": "d"}, {})
    assert "error" in result["trader"]


def test_a_held_summary_that_cannot_be_sent_never_sinks_the_digest():
    result, _ = _digest_with_a_held_summary(
        lambda *a, **k: {}, send_raises=RuntimeError("telegram")
    )
    assert result["auto_bid"] == {"bid_count": 0, "sent": 0, "error": "telegram"}
    assert "offers" in result


def _order_of_the_squad_steps(offers_result):
    """Run the digest with a sale and return the order its steps ran in."""
    stack, _, mock_auto_bid, mock_offers = _digest_env()
    order = []
    mock_auto_bid.side_effect = lambda *a, **k: order.append("bid") or {}
    mock_offers.side_effect = lambda *a, **k: order.append("offers") or offers_result
    try:
        from packages.biwenger_tools.api.logic import digests

        with (
            patch(
                _patches("trader_run.run"),
                side_effect=lambda *a, **k: order.append("trader") or {"sold": [7]},
            ),
            patch(
                _patches("actions.run_auto_pick_lineup"),
                side_effect=lambda **k: order.append("lineup") or {"applied": True},
            ),
        ):
            digests.run_daily()
    finally:
        stack.close()
    return order


def test_the_lineup_is_set_after_the_trader_s_sales():
    """Set before them, a sold reserve left his place empty on Biwenger."""
    order = _order_of_the_squad_steps({"sent": 0, "offers": 0})

    assert order == ["bid", "trader", "bid", "lineup", "offers"]


def test_the_lineup_is_set_again_when_an_offer_is_accepted_alone():
    order = _order_of_the_squad_steps({"sent": 1, "offers": 1, "auto_accepted": [5]})

    assert order == ["bid", "trader", "bid", "lineup", "offers", "lineup"]


def test_the_lineup_reads_the_squad_again_after_a_sale():
    """The digest's session keeps the squad it read; a sale must drop it."""
    stack, _, _, _ = _digest_env()
    seen = []

    def _sell(ctx, *a, **k):
        ctx.biwenger.decide_offer(1, "accepted")
        return {"sold": [7]}

    def _pick(ctx, **k):
        seen.append(ctx.biwenger.get_manager_squad("x/{manager_id}", 1))
        return {"applied": True}

    try:
        from packages.biwenger_tools.api.logic import digests

        biwenger = digests.build_context.return_value.biwenger
        biwenger.get_manager_squad.side_effect = [[{"id": 7}, {"id": 8}], [{"id": 8}]]
        with (
            patch(_patches("build_squad_rows"), return_value=[]),
            patch(_patches("trader_run.run"), side_effect=_sell),
            patch(_patches("actions.run_auto_pick_lineup"), side_effect=_pick),
        ):
            digests.run_daily()
    finally:
        stack.close()

    assert seen == [[{"id": 8}]]


def test_no_sale_means_no_second_auto_bid_pass():
    stack, _, mock_auto_bid, _ = _digest_env()
    try:
        from packages.biwenger_tools.api.logic import digests

        with patch(_patches("trader_run.run"), return_value={"sold": []}):
            result = digests.run_daily()
    finally:
        stack.close()

    assert mock_auto_bid.call_count == 1
    assert "auto_bid_after_sales" not in result


def test_run_daily_reads_each_round_and_the_squad_once_and_shares_its_session():
    """The calendar used to be read by the fixture column, the ledger, the
    lineup and the offers step, and auto-bid logged in again on its own: some
    seventeen requests a morning repeated against the account's window."""
    stack, _, mock_auto_bid, mock_offers = _digest_env(
        round_data={"id": 10, "status": "active", "games": []}
    )
    try:
        from packages.biwenger_tools.api.logic import digests

        ctx_biwenger = digests.build_context.return_value.biwenger
        ctx_biwenger.get_manager_squad.return_value = [{"id": 1}]
        stack.enter_context(
            patch.object(projection_ledger_store, "list_all", return_value=[])
        )
        stack.enter_context(patch.object(projection_ledger_store, "write"))

        def _offers(ctx, **_):
            ctx.biwenger.get_round()
            ctx.biwenger.get_manager_squad("x/{manager_id}", 1)
            return {"sent": 0, "offers": 0}

        mock_offers.side_effect = _offers
        digests.run_daily()
    finally:
        stack.close()

    rounds_by_id = {}
    for call in ctx_biwenger.get_round.call_args_list:
        key = call.args[0] if call.args else call.kwargs.get("round_id")
        rounds_by_id[key] = rounds_by_id.get(key, 0) + 1
    assert rounds_by_id and set(rounds_by_id.values()) == {1}
    assert ctx_biwenger.get_manager_squad.call_count == 1
    (shared,) = mock_auto_bid.call_args.args
    assert shared.biwenger is mock_offers.call_args.args[0].biwenger


# --- what the morning keeps --------------------------------------------------


def test_the_digest_keeps_its_record_after_the_money_steps():
    stack, _, _, mock_offers = _digest_env()
    order = []
    mock_offers.side_effect = lambda *a, **k: order.append("offers") or {}
    record = stack.enter_context(
        patch(
            _patches("daily_record.run"),
            side_effect=lambda ctx: order.append("record") or {"archive": {}},
        )
    )
    try:
        from packages.biwenger_tools.api.logic import digests

        result = digests.run_daily()
    finally:
        stack.close()
    record.assert_called_once()
    assert order == ["offers", "record"]
    assert result["record"] == {"archive": {}}


def test_a_failing_record_never_costs_the_digest():
    stack, _, _, _ = _digest_env()
    stack.enter_context(
        patch(_patches("daily_record.run"), side_effect=RuntimeError("firestore"))
    )
    try:
        from packages.biwenger_tools.api.logic import digests

        result = digests.run_daily()
    finally:
        stack.close()
    assert "error" in result["record"]


def test_the_digest_s_decisions_are_stored_with_its_run(runs):
    _, finish = runs
    with patch(_patches("_run_daily_inner"), return_value={"sent": 2, "x": {1}}):
        from packages.biwenger_tools.api.logic import digests

        digests.run_daily()
    assert finish.call_args.kwargs["summary"] == {"sent": 2, "x": {1}}


def test_the_digest_sends_the_output_check_for_the_squad():
    stack, _, _, _ = _digest_env()
    sent = []
    stack.enter_context(
        patch(
            _patches("output_check.flags"),
            return_value=[
                {
                    "bw_id": 1,
                    "name": "X",
                    "sf": 600,
                    "points_per_game": 1.0,
                    "direction": "over",
                }
            ],
        )
    )
    stack.enter_context(
        patch(_patches("send_telegram_message"), side_effect=lambda **k: sent.append(k))
    )
    try:
        from packages.biwenger_tools.api.logic import digests

        result = digests.run_daily()
    finally:
        stack.close()
    assert any("Proyección vs puntos reales" in m["text"] for m in sent)
    assert result["output_check"] == {"flagged": [1]}


def test_a_failing_output_check_never_costs_the_digest():
    stack, _, _, _ = _digest_env()
    stack.enter_context(
        patch(_patches("output_check.flags"), side_effect=RuntimeError("boom"))
    )
    try:
        from packages.biwenger_tools.api.logic import digests

        result = digests.run_daily()
    finally:
        stack.close()
    assert "error" in result["output_check"]
