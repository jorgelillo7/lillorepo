"""Tests for `price_history_store`: one Firestore document of prices a day."""

from datetime import date, datetime, timedelta, timezone

from packages.biwenger_tools.api.logic import price_history_store as store


class _FakeFirestore:
    def __init__(self):
        self.docs = {}
        self.writes = 0

    def set_document(self, collection_path, doc_id, data, merge=False):
        self.writes += 1
        if merge:
            self.docs[(collection_path, doc_id)].update(data)
        else:
            self.docs[(collection_path, doc_id)] = dict(data)

    def get_document(self, collection_path, doc_id):
        return self.docs.get((collection_path, doc_id))

    def query(
        self,
        collection_path,
        field=None,
        op="==",
        value=None,
        order_by=None,
        direction="ASCENDING",
        limit=None,
    ):
        rows = [d for (path, _), d in self.docs.items() if path == collection_path]
        if field is not None:
            assert op == "<="
            rows = [d for d in rows if d[field] <= value]
        rows.sort(key=lambda d: d[order_by], reverse=direction == "DESCENDING")
        return [dict(d) for d in rows[:limit]]


def test_a_day_is_stored_once_under_its_date_with_an_expiry(monkeypatch):
    fake = _FakeFirestore()
    monkeypatch.setattr(store, "fs", fake)

    store.write(date(2026, 10, 12), {7: 2_000_000})
    store.write(date(2026, 10, 12), {7: 2_100_000})

    doc = fake.docs[(store.COLLECTION, "2026-10-12")]
    assert doc["prices"] == {"7": 2_100_000}
    assert doc["expires_at"] == datetime(2026, 10, 12, tzinfo=timezone.utc) + timedelta(
        days=store.TTL_DAYS
    )


def test_recent_returns_the_last_days_oldest_first_with_integer_ids(monkeypatch):
    fake = _FakeFirestore()
    monkeypatch.setattr(store, "fs", fake)
    for day, price in ((10, 1), (11, 2), (12, 3)):
        store.write(date(2026, 10, day), {7: price})

    assert store.recent(2) == [{7: 2}, {7: 3}]


def test_a_day_with_no_snapshot_comes_back_empty_so_no_streak_bridges_it(monkeypatch):
    """Without the Tuesday, Monday's price and Wednesday's are not one move."""
    fake = _FakeFirestore()
    monkeypatch.setattr(store, "fs", fake)
    for day, price in ((10, 1), (11, 2), (13, 3)):
        store.write(date(2026, 10, day), {7: price})

    assert store.recent(4) == [{7: 1}, {7: 2}, {}, {7: 3}]


def test_recent_can_end_on_a_given_day_with_nothing_stored_yet(monkeypatch):
    fake = _FakeFirestore()
    monkeypatch.setattr(store, "fs", fake)
    for day, price in ((10, 1), (11, 2)):
        store.write(date(2026, 10, day), {7: price})

    assert store.recent(3, until=date(2026, 10, 12)) == [{7: 1}, {7: 2}, {}]


def test_history_is_kept_for_more_than_a_season():
    assert store.TTL_DAYS >= 400


def test_days_stored_under_a_shorter_retention_are_given_the_current_one(monkeypatch):
    """A day written when history lasted sixty days would be deleted on its
    old date; it is re-stamped once, its prices untouched."""
    fake = _FakeFirestore()
    monkeypatch.setattr(store, "fs", fake)
    store.write(date(2026, 10, 26), {7: 1})
    store.write(date(2026, 12, 2), {7: 2})
    old = fake.docs[(store.COLLECTION, "2026-10-26")]
    old["expires_at"] = datetime(2026, 12, 25, tzinfo=timezone.utc)
    fake.writes = 0

    assert store.extend_expiry() == 1

    assert old["expires_at"] == datetime(2026, 10, 26, tzinfo=timezone.utc) + timedelta(
        days=store.TTL_DAYS
    )
    assert old["prices"] == {"7": 1}
    assert store.extend_expiry() == 0
    assert fake.writes == 1


def test_prices_on_returns_one_day_with_integer_ids(monkeypatch):
    fake = _FakeFirestore()
    monkeypatch.setattr(store, "fs", fake)
    store.write(date(2026, 10, 12), {7: 2_000_000, 8: 900_000})

    assert store.prices_on(date(2026, 10, 12)) == {7: 2_000_000, 8: 900_000}


def test_prices_on_a_day_never_stored_is_none_not_empty(monkeypatch):
    """No snapshot is not a market of free players: the caller must be able
    to tell the two apart."""
    monkeypatch.setattr(store, "fs", _FakeFirestore())

    assert store.prices_on(date(2026, 10, 12)) is None


def test_a_day_stored_after_until_takes_no_place_in_the_window(monkeypatch):
    """Auto-bid reads up to yesterday; today's snapshot, already stored by an
    earlier run, must not push the oldest day out."""
    fake = _FakeFirestore()
    monkeypatch.setattr(store, "fs", fake)
    for day in (9, 10, 11, 12):
        store.write(date(2026, 10, day), {7: day})

    assert store.recent(3, until=date(2026, 10, 11)) == [{7: 9}, {7: 10}, {7: 11}]


def test_the_day_s_eleven_is_stored_beside_its_prices_with_its_source(monkeypatch):
    """The trader holds recent starters, so the eleven it computed is kept
    with the day, and whether the Oráculo blend was on when it was."""
    monkeypatch.setattr(store, "fs", _FakeFirestore())
    store.write(date(2026, 10, 11), {7: 1}, {7, 8}, eleven={8, 7}, blended=True)
    store.write(date(2026, 10, 12), {7: 1}, {7, 8}, eleven={7}, blended=False)

    assert store.recent_elevens(date(2026, 10, 12), 4) == {
        date(2026, 10, 11): ({7, 8}, True),
        date(2026, 10, 12): ({7}, False),
    }


def test_recent_elevens_keep_to_the_window_and_skip_days_without_one(monkeypatch):
    monkeypatch.setattr(store, "fs", _FakeFirestore())
    store.write(date(2026, 10, 7), {7: 1}, {7}, eleven={7}, blended=True)
    store.write(date(2026, 10, 10), {7: 1}, {7})
    store.write(date(2026, 10, 11), {7: 1}, {7}, eleven={7}, blended=True)
    store.write(date(2026, 10, 13), {7: 1}, {7}, eleven={7}, blended=True)

    assert list(store.recent_elevens(date(2026, 10, 12), 4)) == [date(2026, 10, 11)]
