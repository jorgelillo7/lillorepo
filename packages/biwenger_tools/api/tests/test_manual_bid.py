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
