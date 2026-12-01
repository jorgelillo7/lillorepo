"""Unit tests for `api/logic/digest_runs` — one digest per Madrid day, however
many times the trigger is delivered."""

from packages.biwenger_tools.api.logic import digest_runs


def test_a_day_with_no_run_yet_may_start():
    assert digest_runs.may_start({}, now=1_000.0)


def test_a_finished_run_blocks_the_day():
    assert not digest_runs.may_start({"status": "done", "started_at": 0}, now=10**9)


def test_a_run_under_way_blocks_a_duplicate_delivery():
    doc = {"status": "running", "started_at": 1_000.0}
    assert not digest_runs.may_start(doc, now=1_040.0)


def test_a_run_that_never_finished_stops_blocking_once_stale():
    doc = {"status": "running", "started_at": 1_000.0}
    assert digest_runs.may_start(doc, now=1_000.0 + digest_runs.STALE_S + 1)


def test_a_failed_run_may_be_retried():
    assert digest_runs.may_start({"status": "failed", "started_at": 1_000.0}, 1_001.0)


class _Fs:
    def __init__(self, fail_on=None):
        self.writes = []
        self.fail_on = fail_on

    def set_document(self, coll, doc_id, data, merge=False):
        if self.fail_on and self.fail_on in data:
            raise RuntimeError("too big")
        self.writes.append((coll, doc_id, data, merge))


def test_finishing_stores_the_status_then_the_summary(monkeypatch):
    fake = _Fs()
    monkeypatch.setattr(digest_runs, "fs", fake)
    digest_runs.finish("2026-12-02", ok=True, now=5.0, summary={"t": {3, 1}})
    (_, _, status, _), (_, _, summary, _) = fake.writes
    assert status == {"status": "done", "finished_at": 5.0}
    assert summary == {"summary": {"t": [1, 3]}}


def test_a_summary_that_cannot_be_stored_never_costs_the_status(monkeypatch):
    fake = _Fs(fail_on="summary")
    monkeypatch.setattr(digest_runs, "fs", fake)
    digest_runs.finish("2026-12-02", ok=True, now=5.0, summary={"t": 1})
    assert [w[2] for w in fake.writes] == [{"status": "done", "finished_at": 5.0}]
