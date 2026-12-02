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


# --- the late-digest alarm -----------------------------------------------------

from datetime import datetime  # noqa: E402

from core.constants import MADRID_TZ  # noqa: E402


def _at(hour, minute):
    return datetime(2026, 12, 2, hour, minute, tzinfo=MADRID_TZ)


def test_a_digest_not_done_by_half_past_seven_is_overdue():
    assert digest_runs.overdue({"status": "running"}, _at(7, 30))
    assert digest_runs.overdue({}, _at(9, 0))


def test_before_half_past_seven_nothing_is_overdue():
    assert not digest_runs.overdue({}, _at(7, 29))


def test_a_done_digest_or_one_already_reported_is_not_overdue():
    assert not digest_runs.overdue({"status": "done"}, _at(8, 0))
    assert not digest_runs.overdue({"overdue_alerted": True}, _at(8, 0))


class _Docs:
    def __init__(self, doc):
        self.doc = doc
        self.writes = []

    def get_document(self, coll, doc_id):
        return self.doc

    def set_document(self, coll, doc_id, data, merge=False):
        self.writes.append(data)


def test_the_alarm_logs_the_marker_the_alert_policy_matches(monkeypatch, caplog):
    import logging

    monkeypatch.setattr(digest_runs, "fs", _Docs({"status": "failed"}))
    sent = []
    with caplog.at_level(logging.ERROR):
        result = digest_runs.check_overdue(_at(7, 45), notify=sent.append)
    assert result == {"overdue": "2026-12-02", "status": "failed"}
    assert any(r.getMessage() == "Daily digest overdue." for r in caplog.records)
    assert digest_runs.OVERDUE_LOG == "Daily digest overdue."
    assert len(sent) == 1


def test_the_alarm_fires_once_a_day(monkeypatch):
    docs = _Docs({"status": "failed", "overdue_alerted": True})
    monkeypatch.setattr(digest_runs, "fs", docs)
    assert digest_runs.check_overdue(_at(8, 0)) == {}
    assert docs.writes == []


def test_a_new_day_s_document_with_only_the_alarm_still_lets_the_digest_run():
    assert digest_runs.may_start({"overdue_alerted": True}, now=1.0)
