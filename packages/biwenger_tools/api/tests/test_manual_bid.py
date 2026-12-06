"""Tests for api/logic/manual_bid.py — the checks and the record behind a
bid placed by hand with scripts/snipe_bid.py."""

from unittest.mock import MagicMock

import pytest

from packages.biwenger_tools.api.logic import auto_bid, manual_bid

SALE = {"price": 21_170_000, "until": 1, "user": None}


class TestRefusal:
    def test_an_amount_within_price_and_limit_passes(self):
        status = {"balance": 12_843_354, "maximumBid": 33_595_854}
        assert manual_bid.refusal(31_100_000, SALE, status) is None

    def test_the_limit_itself_passes(self):
        assert manual_bid.refusal(30_000_000, SALE, {"maximumBid": 30_000_000}) is None

    def test_above_the_maximum_bid_is_refused(self):
        why = manual_bid.refusal(34_000_000, SALE, {"maximumBid": 33_595_854})
        assert why is not None and "puja máxima" in why and "33.595.854" in why

    def test_below_the_price_is_refused(self):
        why = manual_bid.refusal(20_000_000, SALE, {"maximumBid": 33_595_854})
        assert why is not None and "precio" in why

    def test_raising_our_own_bid_counts_what_it_already_holds(self):
        status = {"balance": 12_843_354, "maximumBid": 2_495_854}
        assert manual_bid.refusal(31_100_000, SALE, status) is not None
        assert manual_bid.refusal(31_100_000, SALE, status, held=31_100_000) is None
        assert manual_bid.refusal(33_595_854, SALE, status, held=31_100_000) is None
        assert manual_bid.refusal(33_595_855, SALE, status, held=31_100_000)

    def test_an_unread_maximum_bid_refuses(self):
        assert manual_bid.refusal(25_000_000, SALE, {}) is not None


class TestBalanceWarning:
    def test_a_bid_the_cash_covers_says_nothing(self):
        assert manual_bid.balance_warning(10_000_000, {"balance": 12_000_000}) is None

    def test_a_bid_that_spends_the_cash_exactly_says_nothing(self):
        assert manual_bid.balance_warning(12_000_000, {"balance": 12_000_000}) is None

    def test_a_bid_past_the_cash_warns_with_the_shortfall(self):
        line = manual_bid.balance_warning(31_100_000, {"balance": 12_843_354})
        assert line is not None and "-18.256.646" in line

    def test_an_unread_balance_says_nothing(self):
        assert manual_bid.balance_warning(31_100_000, {}) is None


class TestRecord:
    @pytest.fixture
    def fs(self, monkeypatch):
        fake = MagicMock()
        monkeypatch.setattr(auto_bid, "firestore", fake)
        return fake

    def test_logs_to_the_days_bids_as_manual(self, fs):
        manual_bid.record(
            "2026-12-06",
            30477,
            "Bellingham",
            21_170_000,
            31_100_000,
            {"id": 9, "status": "waiting"},
        )
        path, doc_id, doc = fs.set_document.call_args.args
        assert path == "auto_bid_log/2026-12-06/bids"
        assert doc_id == "30477"
        assert doc["source"] == "manual"
        assert doc["bid"] == 31_100_000
        assert doc["price"] == 21_170_000
        assert doc["offer_id"] == 9
        assert doc["sf"] is None
        assert "created_at" in doc and "expires_at" in doc

    def test_a_second_call_overwrites_the_same_document(self, fs):
        for amount in (30_000_000, 31_100_000):
            manual_bid.record("2026-12-06", 30477, "B", 1, amount, {"id": 9})
        ids = {c.args[1] for c in fs.set_document.call_args_list}
        assert ids == {"30477"}


class FakeBiwenger:
    """The market read, our waiting bids and the two bid calls."""

    def __init__(
        self, *, maximum=33_595_854, balance=12_843_354, held=None, reads_back=True
    ):
        self.data = {
            "sales": [
                {
                    "player": {"id": 30477},
                    "user": None,
                    "price": 21_170_000,
                    "until": 4_000_000_000,
                }
            ],
            "status": {"balance": balance, "maximumBid": maximum},
        }
        self.bids = (
            []
            if held is None
            else [{"id": 7, "requestedPlayers": [30477], "amount": held}]
        )
        self.reads_back = reads_back
        self.placed: list[int] = []
        self.raised: list[tuple[int, int]] = []
        self.session = MagicMock()
        self.session.get.return_value.json.return_value = {"data": self.data}

    def get_my_pending_bids(self):
        return list(self.bids)

    def _store(self, offer_id, amount):
        if self.reads_back:
            self.bids = [
                {"id": offer_id, "requestedPlayers": [30477], "amount": amount}
            ]

    def place_market_bid(self, *, player_id, amount):
        self.placed.append(amount)
        self._store(9, amount)

    def raise_market_bid(self, *, offer_id, amount):
        self.raised.append((offer_id, amount))
        self._store(offer_id, amount)


class TestAttempt:
    @pytest.fixture
    def fs(self, monkeypatch):
        fake = MagicMock()
        monkeypatch.setattr(auto_bid, "firestore", fake)
        return fake

    def test_a_dry_run_bids_and_writes_nothing(self, fs):
        bw = FakeBiwenger()
        text = manual_bid.attempt(bw, 30477, "Bellingham", 31_100_000, apply=False)
        assert text.startswith("Ensayo")
        assert "-18.256.646" in text
        assert bw.placed == [] and bw.raised == []
        fs.set_document.assert_not_called()

    def test_a_refusal_comes_before_any_bid(self, fs):
        bw = FakeBiwenger(maximum=30_000_000)
        text = manual_bid.attempt(bw, 30477, "B", 31_100_000, apply=True)
        assert text.startswith("❌") and "puja máxima" in text
        assert bw.placed == [] and bw.raised == []
        fs.set_document.assert_not_called()

    def test_a_new_bid_is_placed_logged_and_warned(self, fs):
        bw = FakeBiwenger()
        text = manual_bid.attempt(bw, 30477, "B", 31_100_000, apply=True)
        assert text.startswith("✅") and "-18.256.646" in text
        assert bw.placed == [31_100_000] and bw.raised == []
        doc = fs.set_document.call_args.args[2]
        assert doc["source"] == "manual" and doc["offer_id"] == 9

    def test_our_waiting_bid_is_raised_within_the_limit_it_frees(self, fs):
        bw = FakeBiwenger(maximum=2_495_854, held=31_100_000)
        text = manual_bid.attempt(bw, 30477, "B", 33_000_000, apply=True)
        assert text.startswith("✅")
        assert bw.raised == [(7, 33_000_000)] and bw.placed == []

    def test_a_bid_that_does_not_read_back_is_retried_and_never_placed_twice(self, fs):
        bw = FakeBiwenger(reads_back=False)
        assert manual_bid.attempt(bw, 30477, "B", 31_100_000, apply=True) is None
        fs.set_document.assert_not_called()
        bw.reads_back = True
        bw.bids = [{"id": 9, "requestedPlayers": [30477], "amount": 30_000_000}]
        text = manual_bid.attempt(bw, 30477, "B", 31_100_000, apply=True)
        assert text.startswith("✅")
        assert bw.placed == [31_100_000] and bw.raised == [(9, 31_100_000)]

    def test_a_failed_log_write_is_reported_not_raised(self, fs):
        fs.set_document.side_effect = RuntimeError("firestore down")
        text = manual_bid.attempt(FakeBiwenger(), 30477, "B", 31_100_000, apply=True)
        assert text.startswith("✅")
        assert "no se ha podido anotar" in text and "firestore down" in text

    def test_a_second_bid_the_same_day_replaces_the_log_doc_whole(self, fs):
        manual_bid.record("2026-12-06", 30477, "B", 1, 2, {"id": 9})
        assert not fs.set_document.call_args.kwargs.get("merge")

    def test_a_player_no_longer_free_is_not_bid(self, fs):
        bw = FakeBiwenger()
        bw.data["sales"] = []
        text = manual_bid.attempt(bw, 30477, "B", 31_100_000, apply=True)
        assert text.startswith("❌") and bw.placed == []
