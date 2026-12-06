"""Tests for `offers_log`: received offers kept after Biwenger drops them."""

from datetime import datetime, timedelta, timezone

from packages.biwenger_tools.api.logic import offers_log


class _Fs:
    def __init__(self):
        self.docs = {}

    def set_document(self, path, doc_id, data, merge=False):
        key = (path, doc_id)
        self.docs[key] = {**self.docs.get(key, {}), **data} if merge else dict(data)


NOW = datetime(2026, 12, 6, 7, 15, tzinfo=timezone.utc)


def test_each_offer_is_kept_with_who_made_it_and_our_verdict(monkeypatch):
    fs = _Fs()
    monkeypatch.setattr(offers_log, "fs", fs)
    scored = [
        {
            "offer_id": 11,
            "player_id": 7,
            "offer_amount": 5_000_000,
            "recommendation": "ACEPTAR",
        },
        {
            "offer_id": 12,
            "player_id": 8,
            "offer_amount": 900_000,
            "recommendation": "RECHAZAR",
        },
    ]
    raw = [{"id": 11, "from": {"id": 3, "name": "Rival"}}, {"id": 12, "from": None}]

    assert offers_log.record(scored, raw, NOW) == 2

    rival = fs.docs[("received_offers", "11")]
    assert rival["offerer_id"] == 3
    assert rival["recommendation"] == "ACEPTAR"
    assert rival["expires_at"] == NOW + timedelta(days=offers_log.TTL_DAYS)
    assert fs.docs[("received_offers", "12")]["offerer_id"] is None


def test_the_decision_is_added_without_erasing_the_offer(monkeypatch):
    fs = _Fs()
    monkeypatch.setattr(offers_log, "fs", fs)
    offers_log.record([{"offer_id": 11, "offer_amount": 5}], [], NOW)

    offers_log.record_decision(11, "accepted", "owner", NOW)

    doc = fs.docs[("received_offers", "11")]
    assert (doc["offer_amount"], doc["decision"], doc["decided_by"]) == (
        5,
        "accepted",
        "owner",
    )


def test_a_failing_write_never_raises(monkeypatch):
    class _Down:
        def set_document(self, *a, **k):
            raise RuntimeError("firestore down")

    monkeypatch.setattr(offers_log, "fs", _Down())
    assert offers_log.record([{"offer_id": 1}], [], NOW) == 0
    offers_log.record_decision(1, "rejected", "owner", NOW)


def test_a_malformed_inbox_entry_does_not_cost_the_others(monkeypatch):
    fs = _Fs()
    monkeypatch.setattr(offers_log, "fs", fs)
    assert offers_log.record([{"offer_id": 11}], ["junk", {"id": 11}], NOW) == 1
