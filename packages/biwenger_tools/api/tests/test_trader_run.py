"""Tests for `trader_run`: the digest's trading step, wired at its boundaries."""

from datetime import date, timedelta
from unittest.mock import MagicMock

from packages.biwenger_tools.api import config
from packages.biwenger_tools.api.logic import trader_run

_NOW = 1_791_792_000  # Monday 12/10/2026 10:00 Madrid


class _Store:
    def __init__(self, history, elevens=None):
        self.history = history
        self.written = []
        self.elevens = dict(elevens or {})
        self.stored_today = False

    def write(self, day, prices, squad=None, eleven=None, blended=False):
        self.written.append((day.isoformat(), prices))
        self.elevens[day.isoformat()] = (eleven, blended)

    def recent_elevens(self, until, days):
        return {
            date.fromisoformat(d): e
            for d, e in self.elevens.items()
            if until - timedelta(days=days) < date.fromisoformat(d) <= until
        }

    def recent(self, days, until=None):
        return self.history[-days:]

    def prices_on(self, day):
        return {7: 1} if self.stored_today else None

    def recent_squads(self, days):
        return []

    def extend_expiry(self):
        return 0


def _ctx(cash=5_000_000, pending=(), inbox=()):
    ctx = MagicMock()
    ctx.biwenger_players = {7: {"id": 7, "price": 2_000_000}}
    ctx.biwenger.get_account_state.return_value = {"cash": cash}
    ctx.biwenger.get_my_pending_bids.return_value = list(pending)
    ctx.biwenger.get_received_offers.return_value = list(inbox)
    ctx.biwenger.decide_offer.return_value = {"status": "processed"}
    return ctx


def _run(monkeypatch, mode, history):
    store, sent = _Store(history), []
    monkeypatch.setattr(trader_run, "price_history_store", store)
    monkeypatch.setattr(
        trader_run, "send_telegram_message", lambda **kw: sent.append(kw["text"])
    )
    monkeypatch.setattr(
        trader_run,
        "send_rich_message",
        lambda **kw: sent.append(kw["fallback_text"] + kw["rich_html"]),
    )
    monkeypatch.setattr(config, "TRADER_MODE", mode)
    ctx = _ctx()
    result = trader_run.run(ctx, [], [], [], token="t", chat_id="c", now=_NOW)
    return result, store, sent, ctx


def test_a_dry_run_stores_the_day_plans_and_reports_without_touching_biwenger(
    monkeypatch,
):
    result, store, sent, ctx = _run(monkeypatch, "dry_run", [{}] * 4)
    assert store.written == [("2026-10-12", {7: 2_000_000})]
    assert result["mode"] == "dry_run"
    assert sent == []  # nothing to sell or buy: nothing to say
    ctx.biwenger.place_market_bid.assert_not_called()
    ctx.biwenger.decide_offer.assert_not_called()
    ctx.biwenger.list_squad_for_sale.assert_not_called()


def test_off_still_keeps_the_price_history_but_plans_nothing(monkeypatch):
    result, store, sent, _ = _run(monkeypatch, "off", [{}] * 4)
    assert store.written and sent == []
    assert result == {"mode": "off"}


def test_short_history_is_said_rather_than_read_as_a_quiet_market(monkeypatch):
    """With two days stored no three-day rise can exist yet."""
    result, _, sent, _ = _run(monkeypatch, "dry_run", [{}] * 2)
    assert result["history_days"] == 2
    assert "2 días de precios" in sent[0]


# --- live: what reaches Biwenger, once ----------------------------------------

from packages.biwenger_tools.api.logic.lineup import DEF, FWD, GK, MID  # noqa: E402


def _player(bw_id, sf, position, price=2_000_000):
    return {
        "bw_id": bw_id,
        "name": f"P{bw_id}",
        "price": price,
        "position_id": position,
        "alt_positions": [],
        "jp_player": {
            "status": "ok",
            "nextMatch": {"status": "pending", "playerInLineup": True},
            "predict": [{"type": 2, "rate": sf}],
        },
    }


def _squad():
    """A 4-4-2 eleven plus two benched defenders: P40, who falls, and P41,
    who stays as the line's only reserve once P40 is sold."""
    return (
        [_player(1, 400, GK)]
        + [_player(10 + i, 400, DEF) for i in range(4)]
        + [_player(20 + i, 400, MID) for i in range(4)]
        + [_player(30 + i, 400, FWD) for i in range(2)]
        + [_player(40, 100, DEF), _player(41, 350, DEF)]
    )


def _history():
    """P40 falls 3 days, market player P50 rises 3."""
    days = []
    for day in range(4):
        prices = {i: 2_000_000 for i in range(1, 100)}
        prices[40] = 2_300_000 - 100_000 * day
        prices[50] = 1_700_000 + 100_000 * day
        days.append(prices)
    return days


def _live(monkeypatch, ctx, squad=None, keep_log=False, store=None):
    sent = []
    if not keep_log:
        monkeypatch.setattr(trader_run, "_log_bid", lambda *a: None)
    monkeypatch.setattr(trader_run, "price_history_store", store or _Store(_history()))
    monkeypatch.setattr(
        trader_run, "send_telegram_message", lambda **kw: sent.append(kw["text"])
    )
    monkeypatch.setattr(
        trader_run,
        "send_rich_message",
        lambda **kw: sent.append(kw["fallback_text"] + kw["rich_html"]),
    )
    monkeypatch.setattr(config, "TRADER_MODE", "live")
    monkeypatch.setattr(config, "TRADER_MIN_SQUAD", 11)
    result = trader_run.run(
        ctx,
        squad or _squad(),
        [_player(50, 500, MID)],
        [{"status": "pending", "games": [{"date": _NOW + 5 * 86400}]}],
        token="t",
        chat_id="c",
        now=_NOW,
    )
    return result, sent


def _offer(offer_id, player, amount):
    return {"id": offer_id, "amount": amount, "requestedPlayers": [player]}


def test_live_sells_the_faller_lists_the_squad_and_bids_on_the_riser(monkeypatch):
    ctx = _ctx(cash=0, inbox=[_offer(9, 40, 2_000_000), _offer(8, 20, 9_000_000)])
    result, sent = _live(monkeypatch, ctx)

    ctx.biwenger.decide_offer.assert_called_once_with(9, "accepted")
    ctx.biwenger.list_squad_for_sale.assert_called_once_with(config.TRADER_LIST_PERCENT)
    ctx.biwenger.place_market_bid.assert_called_once_with(
        player_id=50, amount=2_060_000
    )
    assert result["sold"] == [40] and result["bid"] == [50]
    assert result["bid_amounts"] == [2_060_000]
    assert "simulación" not in sent[0] and "Vendo" in sent[0]


def test_a_retried_run_does_not_bid_again_on_a_player_it_already_bid_on(
    monkeypatch,
):
    ctx = _ctx(
        cash=5_000_000, pending=[{"amount": 2_060_000, "requestedPlayers": [50]}]
    )
    _live(monkeypatch, ctx)
    ctx.biwenger.place_market_bid.assert_not_called()


def test_a_refused_bid_is_sent_once_and_the_run_carries_on(monkeypatch):
    ctx = _ctx(cash=5_000_000)
    ctx.biwenger.place_market_bid.side_effect = RuntimeError("409")
    result, sent = _live(monkeypatch, ctx)

    assert ctx.biwenger.place_market_bid.call_count == 1
    assert result["bid"] == []
    assert len(sent) == 1


def test_a_sale_biwenger_did_not_settle_buys_nothing_with_its_money(monkeypatch):
    """Only money actually received pays for a bid: with no cash, an accept
    that fails leaves nothing to bid with on a round's eve."""
    ctx = _ctx(cash=0, inbox=[_offer(9, 40, 2_000_000)])
    ctx.biwenger.decide_offer.side_effect = RuntimeError("410 gone")
    monkeypatch.setattr(trader_run.trader, "round_eve", lambda rounds, now: True)
    result, _ = _live(monkeypatch, ctx)

    assert ctx.biwenger.decide_offer.call_count == 1
    assert result["sold"] == []
    ctx.biwenger.place_market_bid.assert_not_called()


def test_a_planned_sell_without_an_offer_waits_listed(monkeypatch):
    ctx = _ctx(cash=5_000_000)
    result, sent = _live(monkeypatch, ctx)
    ctx.biwenger.decide_offer.assert_not_called()
    assert result["sold"] == []
    assert "sin oferta" in sent[0]


def test_the_summary_names_everyone_the_trader_is_selling(monkeypatch):
    """Sold or still listed, they are gone as far as the offers step is
    concerned; it reads them from here."""
    ctx = _ctx(cash=5_000_000)
    result, _ = _live(monkeypatch, ctx)
    assert result["selling"] == [40]


def test_a_plan_that_moves_nothing_sends_nothing(monkeypatch):
    ctx = _ctx(cash=5_000_000)
    monkeypatch.setattr(trader_run.trader, "report", lambda *a, **kw: None)
    _, sent = _live(monkeypatch, ctx)
    assert sent == []


def test_recently_owned_is_who_left_the_squad_in_the_window():
    days = [{1, 2, 3}, {1, 2}, {1, 4}]
    assert trader_run.recently_owned(days, current={1, 4}) == {2, 3}


def test_a_live_run_never_accepts_an_offer_for_a_keeper(monkeypatch):
    """With keeper sales off a second keeper is advised for sale; the owner
    makes it, not the run."""
    monkeypatch.setattr(config, "TRADER_KEEPER_SALE", "off")
    ctx = _ctx(cash=0, inbox=[_offer(7, 2, 5_000_000)])
    result, sent = _live(monkeypatch, ctx, squad=_squad() + [_player(2, 50, GK)])
    assert all(c.args[0] != 7 for c in ctx.biwenger.decide_offer.call_args_list)
    assert 2 not in result["sold"] and 2 not in result["selling"]
    assert "Te aconsejo vender" in sent[0] and "P2" in sent[0]


# --- TRADER_KEEPER_SALE ------------------------------------------------------


def _keeper_live(monkeypatch, keeper_mode, inbox=()):
    monkeypatch.setattr(config, "TRADER_KEEPER_SALE", keeper_mode)
    ctx = _ctx(cash=0, inbox=list(inbox))
    result, sent = _live(monkeypatch, ctx, squad=_squad() + [_player(2, 50, GK)])
    return ctx, result, sent


def test_keeper_sale_live_accepts_the_spare_keepers_offer_once(monkeypatch):
    ctx, result, _ = _keeper_live(monkeypatch, "live", inbox=[_offer(7, 2, 5_000_000)])
    calls = [c for c in ctx.biwenger.decide_offer.call_args_list if c.args[0] == 7]
    assert len(calls) == 1
    assert 2 in result["sold"]


def test_keeper_sale_dry_run_reports_what_it_would_sell_and_sells_nothing(
    monkeypatch,
):
    ctx, result, sent = _keeper_live(
        monkeypatch, "dry_run", inbox=[_offer(7, 2, 5_000_000)]
    )
    assert all(c.args[0] != 7 for c in ctx.biwenger.decide_offer.call_args_list)
    assert 2 not in result["sold"]
    assert "Vendería el portero" in sent[0] and "P2" in sent[0]


def test_keeper_sale_only_acts_on_exactly_live(monkeypatch):
    for mode in ("on", "true", "yes", "off", ""):
        ctx, result, _ = _keeper_live(
            monkeypatch, mode, inbox=[_offer(7, 2, 5_000_000)]
        )
        assert all(c.args[0] != 7 for c in ctx.biwenger.decide_offer.call_args_list)


# --- the trader's bids go into the bid log -------------------------------------


def test_the_trader_s_bids_are_logged_beside_auto_bid_s(monkeypatch):
    logged = []
    monkeypatch.setattr(
        trader_run.auto_bid,
        "_log_bid",
        lambda day, cand, amount, offer, source="auto_bid": logged.append(
            (day, cand["player_id"], amount, source)
        ),
    )
    ctx = _ctx(cash=10_000_000)
    ctx.biwenger.place_market_bid.return_value = {"id": 9, "status": "waiting"}
    result, _ = _live(monkeypatch, ctx, keep_log=True)
    assert 50 in result["bid"]
    ((day, player, amount, source),) = logged
    assert (day, player, source) == ("2026-10-12", 50, "trader")
    assert amount == ctx.biwenger.place_market_bid.call_args.kwargs["amount"]


def test_a_failed_log_write_never_costs_the_bid(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("firestore")

    monkeypatch.setattr(trader_run.auto_bid, "_log_bid", boom)
    ctx = _ctx(cash=10_000_000)
    result, _ = _live(monkeypatch, ctx, keep_log=True)
    assert 50 in result["bid"]
    assert ctx.biwenger.place_market_bid.call_count == 1


def test_without_the_squad_a_day_already_stored_is_left_as_it_is(monkeypatch):
    """A retry whose squad read fails must not wipe the squad an earlier run
    stored that day: the no-rebuy guard reads it."""
    store = _Store([])
    monkeypatch.setattr(trader_run, "price_history_store", store)

    store.stored_today = True
    trader_run.store_prices(_ctx(), [], now=_NOW)
    assert store.written == []

    store.stored_today = False
    trader_run.store_prices(_ctx(), [], now=_NOW)
    assert [day for day, _ in store.written] == ["2026-10-12"]


def test_the_report_goes_as_tables_with_the_text_as_fallback(monkeypatch):
    """The moves arrive as rich-message tables; the plain report rides along
    as the fallback, in case Telegram refuses the rich one."""
    ctx = _ctx(cash=0, inbox=[_offer(9, 40, 2_000_000)])
    calls = []
    monkeypatch.setattr(trader_run, "_log_bid", lambda *a: None)
    monkeypatch.setattr(trader_run, "price_history_store", _Store(_history()))
    monkeypatch.setattr(trader_run, "send_rich_message", lambda **kw: calls.append(kw))
    monkeypatch.setattr(config, "TRADER_MODE", "live")
    monkeypatch.setattr(config, "TRADER_MIN_SQUAD", 11)
    trader_run.run(
        ctx,
        _squad(),
        [_player(50, 500, MID)],
        [{"status": "pending", "games": [{"date": _NOW + 5 * 86400}]}],
        token="t",
        chat_id="c",
        now=_NOW,
    )
    (call,) = calls
    assert "<table" in call["rich_html"] and "Pujo" in call["rich_html"]
    assert "<table" not in call["fallback_text"] and "Pujo" in call["fallback_text"]


def test_the_day_s_best_eleven_is_stored_with_its_prices_and_source(monkeypatch):
    store = _Store(_history())
    ctx = _ctx(cash=0)
    _live(monkeypatch, ctx, store=store)
    assert store.elevens["2026-10-12"] == (
        {1, 10, 11, 12, 13, 20, 21, 22, 23, 30, 31},
        True,
    )

    ctx.oraculo_scale = None
    _live(monkeypatch, ctx, store=store)
    assert store.elevens["2026-10-12"][1] is False


def test_a_live_run_holds_a_faller_who_started_the_last_blended_eleven(monkeypatch):
    """P40 falls and is off today's eleven, but started the last eleven
    computed with the blend on, three days ago."""
    ctx = _ctx(cash=0, inbox=[_offer(9, 40, 2_000_000)])
    store = _Store(
        _history(),
        elevens={"2026-10-09": ({40}, True), "2026-10-11": ({41}, False)},
    )
    result, _ = _live(monkeypatch, ctx, store=store)
    assert result["sold"] == []
    ctx.biwenger.decide_offer.assert_not_called()
