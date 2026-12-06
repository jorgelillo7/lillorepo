"""Unit tests for `api/logic/projection_ledger_store.py`.

Mocks Firestore at the boundary with an in-memory fake, mirroring
`test_rebuild_store.py` — the fake implements just enough of `core.sdk.
firestore`'s surface for `set_document`/`get_document`/`list_documents` to
behave like the real thing.
"""

from packages.biwenger_tools.api.logic import projection_ledger as pl
from packages.biwenger_tools.api.logic import projection_ledger_store as store


def _deep_merge(base: dict, data: dict) -> dict:
    out = dict(base)
    for k, v in data.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


class _FakeFirestore:
    def __init__(self):
        self.docs = {}

    def set_document(self, collection_path, doc_id, data, merge=False):
        """Firestore's semantics: `merge=True` merges nested maps key by key,
        `merge=[fields]` replaces exactly those fields."""
        key = (collection_path, doc_id)
        current = dict(self.docs.get(key) or {})
        if merge is True:
            self.docs[key] = _deep_merge(current, data)
        elif merge:
            for path in merge:
                *parents, leaf = path.split(".")
                source, target = data, current
                for part in parents:
                    source = source[part]
                    target[part] = dict(target.get(part) or {})
                    target = target[part]
                target[leaf] = source[leaf]
            self.docs[key] = current
        else:
            self.docs[key] = dict(data)

    def get_document(self, collection_path, doc_id):
        data = self.docs.get((collection_path, doc_id))
        return dict(data) if data is not None else None

    def list_documents(self, collection_path):
        for (path, doc_id), data in self.docs.items():
            if path == collection_path:
                yield doc_id, dict(data)


def test_write_overwrites_last_seasons_snapshot_for_the_same_round(monkeypatch):
    """Only the last projection before kickoff is meant to survive — a
    second write for the same round is a forced refresh, not a merge."""
    fake = _FakeFirestore()
    monkeypatch.setattr(store, "fs", fake)

    store.write({"season": "26-27", "round_id": 4901, "players": ["stale"]})
    store.write({"season": "26-27", "round_id": 4901, "players": ["fresh"]})

    assert store.read("26-27", 4901)["players"] == ["fresh"]


def test_doc_id_keys_by_season_and_round():
    assert store.doc_id("26-27", 4901) == "26-27-4901"


def test_read_returns_none_for_a_round_never_written(monkeypatch):
    fake = _FakeFirestore()
    monkeypatch.setattr(store, "fs", fake)

    assert store.read("26-27", 9999) is None


def test_write_actual_merges_into_an_existing_projection(monkeypatch):
    """The grading script fills in the real outcome without disturbing the
    projection already stored for the round."""
    fake = _FakeFirestore()
    monkeypatch.setattr(store, "fs", fake)
    store.write({"season": "26-27", "round_id": 4901, "has_projection": True})

    store.write_actual("26-27", 4901, {"blended_total": 46})

    doc = store.read("26-27", 4901)
    assert doc["has_projection"] is True
    assert doc["actual"] == {"blended_total": 46}


def test_write_backfill_marks_the_record_as_having_no_projection(monkeypatch):
    """A round graded before the ledger ever captured a projection for it
    must say so explicitly — it is a record with no projection, not a
    projection of zero."""
    fake = _FakeFirestore()
    monkeypatch.setattr(store, "fs", fake)

    store.write_backfill(
        "26-27", 4890, "Jornada 2", "2026-09-01T09:00:00+02:00", {"blended_total": 12}
    )

    doc = store.read("26-27", 4890)
    assert doc["has_projection"] is False
    assert doc["actual"] == {"blended_total": 12}
    assert doc["round_name"] == "Jornada 2"
    assert doc["schema_version"] == pl.SCHEMA_VERSION


def test_list_all_reads_every_round_in_the_collection(monkeypatch):
    fake = _FakeFirestore()
    monkeypatch.setattr(store, "fs", fake)
    store.write({"season": "26-27", "round_id": 4901})
    store.write({"season": "26-27", "round_id": 4904})

    rounds = {doc["round_id"] for doc in store.list_all()}

    assert rounds == {4901, 4904}


# --- Firestore map keys are strings; player ids are not --------------------


def test_player_points_survive_the_round_trip_as_integers():
    """`player_points` is keyed by Biwenger id, and Firestore refuses a map
    whose keys are not strings — the backfill died on exactly that. Callers
    work in ids, so the conversion belongs here rather than in each of them.
    """
    actual = {"player_points": {17021: 8, 39924: -2}, "applied_total": 6}
    stored = store._for_firestore(actual)
    assert set(stored["player_points"]) == {"17021", "39924"}
    assert store._from_firestore(stored)["player_points"] == {17021: 8, 39924: -2}


def test_a_document_without_player_points_is_left_alone():
    assert store._for_firestore({"applied_total": 3}) == {"applied_total": 3}
    assert store._from_firestore({"applied_total": 3}) == {"applied_total": 3}


def test_a_refused_outcome_round_trips_unchanged():
    refused = {"refused": "missing_reports", "missing": [3, 9], "fetched_at": "x"}
    assert store._from_firestore(store._for_firestore(refused)) == refused


def test_a_rewritten_outcome_keeps_nothing_of_the_old_one(monkeypatch):
    """Firestore merges nested maps on `merge=True`: marking J1's 4937 as
    covered kept its old `applied_total` and `player_points` beside the new
    `covered_by`, and the round still looked scored."""
    fake = _FakeFirestore()
    monkeypatch.setattr(store, "fs", fake)
    store.write_actual("26-27", 4937, {"applied_total": 15, "player_points": {1: 3}})
    store.write_actual("26-27", 4937, {"covered_by": 4899, "fetched_at": "x"})

    assert store.read("26-27", 4937)["actual"] == {
        "covered_by": 4899,
        "fetched_at": "x",
    }


def test_league_points_are_added_to_an_outcome_without_touching_the_rest(monkeypatch):
    fake = _FakeFirestore()
    monkeypatch.setattr(store, "fs", fake)
    store.write({"season": "26-27", "round_id": 4900, "players": ["kept"]})
    store.write_actual("26-27", 4900, {"applied_total": 40, "player_points": {7: 3}})

    store.write_league_points("26-27", 4900, [{"id": 1, "name": "A", "points": 78}])

    (doc,) = store.list_all()
    assert doc["players"] == ["kept"]
    assert doc["actual"] == {
        "applied_total": 40,
        "player_points": {7: 3},
        "league_points": [{"id": 1, "name": "A", "points": 78}],
    }


def test_the_schema_version_is_stamped_without_touching_the_rest(monkeypatch):
    fake = _FakeFirestore()
    monkeypatch.setattr(store, "fs", fake)
    store.write_backfill("26-27", 4900, "Jornada 2", "t", {"applied_total": 40})
    fake.docs[("proyecciones", "26-27-4900")].pop("schema_version")

    store.write_schema_version("26-27", 4900)

    doc = store.read("26-27", 4900)
    assert doc["schema_version"] == pl.SCHEMA_VERSION
    assert doc["actual"] == {"applied_total": 40}


def test_the_first_refusal_is_stamped_without_touching_the_rest(monkeypatch):
    fake = _FakeFirestore()
    monkeypatch.setattr(store, "fs", fake)
    store.write_backfill("26-27", 4906, "Jornada 8", "t", {"applied_total": 40})

    store.write_refused_since("26-27", 4906, "2026-12-10T07:15:00+01:00")

    doc = store.read("26-27", 4906)
    assert doc["refused_since"] == "2026-12-10T07:15:00+01:00"
    assert doc["actual"] == {"applied_total": 40}


def test_minutes_are_keyed_by_string_for_firestore_and_back():
    stored = store._for_firestore({"player_minutes": {7: 90}, "player_points": {7: 5}})
    assert stored["player_minutes"] == {"7": 90}
    assert store._from_firestore(stored)["player_minutes"] == {7: 90}
