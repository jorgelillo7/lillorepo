"""Tests for `daily_record`: what the morning digest keeps from its reads."""

from datetime import date, datetime, timezone
from unittest.mock import MagicMock

import pytest

from packages.biwenger_tools.api.logic import auction_calibration, daily_record
from packages.biwenger_tools.sdk.biwenger import board_entry_key

_ME = 7
_NOW = 1_796_000_000.0  # a December morning
_START = {"type": "seasonStarted", "date": 1_784_000_000, "content": {}}


def _market(date_, player, winner, amount, bids=()):
    return {
        "type": "market",
        "date": date_,
        "content": [
            {
                "player": player,
                "to": {"id": winner, "name": f"M{winner}"},
                "amount": amount,
                "bids": [{"user": {"id": u}, "amount": a} for u, a in bids],
            }
        ],
    }


class _Fs:
    """Collections as `{path: {doc_id: data}}`; writes merge like Firestore."""

    def __init__(self, docs=None):
        self.docs = docs or {}
        self.batches = []

    def list_documents(self, path):
        return list(self.docs.get(path, {}).items())

    def set_document(self, path, doc_id, data, merge=False):
        coll = self.docs.setdefault(path, {})
        coll[doc_id] = {**coll.get(doc_id, {}), **data} if merge else dict(data)

    def batch_write(self, path, pairs):
        pairs = list(pairs)
        self.batches.append((path, pairs))
        for doc_id, data in pairs:
            self.set_document(path, doc_id, data)
        return len(pairs)


def _iso(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).isoformat()


# --- bid outcomes -------------------------------------------------------------


def test_a_won_bid_records_the_winning_bid_and_the_runner_up():
    placed = _NOW - 86_400
    auctions = auction_calibration.auctions(
        [_START, _market(_NOW - 3_600, 50, _ME, 2_100_000, [(8, 2_050_000)])], _ME
    )
    outcome = auction_calibration.bid_outcome(
        {"player_id": 50, "created_at": _iso(placed)}, auctions
    )
    assert outcome == {
        "won": True,
        "winning_bid": 2_100_000,
        "winner": "M7",
        "winner_id": _ME,
        "runner_up": 2_050_000,
        "closed": _NOW - 3_600,
    }


def test_a_lost_bid_names_the_winner():
    auctions = auction_calibration.auctions(
        [_START, _market(_NOW - 3_600, 50, 8, 2_300_000, [(_ME, 2_100_000)])], _ME
    )
    outcome = auction_calibration.bid_outcome(
        {"player_id": 50, "created_at": _iso(_NOW - 86_400)}, auctions
    )
    assert outcome["won"] is False and outcome["winner"] == "M8"


def test_an_auction_closed_before_the_bid_does_not_settle_it():
    auctions = auction_calibration.auctions(
        [_START, _market(_NOW - 2 * 86_400, 50, 8, 2_300_000)], _ME
    )
    assert (
        auction_calibration.bid_outcome(
            {"player_id": 50, "created_at": _iso(_NOW - 86_400)}, auctions
        )
        is None
    )


def test_settling_writes_the_outcome_and_keeps_the_log_s_fields():
    day = "2026-12-01"
    path = f"auto_bid_log/{day}/bids"
    fs = _Fs(
        {
            path: {
                "50": {
                    "player_id": 50,
                    "created_at": _iso(_NOW - 86_400),
                    "expires_at": "ttl",
                }
            }
        }
    )
    entries = [_START, _market(_NOW - 3_600, 50, _ME, 2_100_000)]
    settled = daily_record.settle_bids(entries, _ME, date(2026, 12, 2), fs=fs)
    assert settled == 1
    doc = fs.docs[path]["50"]
    assert doc["won"] is True and doc["expires_at"] == "ttl"


def test_a_bid_with_no_matching_auction_stays_unsettled():
    day = "2026-12-01"
    path = f"auto_bid_log/{day}/bids"
    fs = _Fs({path: {"50": {"player_id": 50, "created_at": _iso(_NOW - 86_400)}}})
    assert daily_record.settle_bids([_START], _ME, date(2026, 12, 2), fs=fs) == 0
    assert "won" not in fs.docs[path]["50"]


def test_a_settled_bid_is_not_written_again():
    day = "2026-12-01"
    path = f"auto_bid_log/{day}/bids"
    fs = _Fs(
        {
            path: {
                "50": {"player_id": 50, "created_at": _iso(_NOW - 86_400), "won": False}
            }
        }
    )
    entries = [_START, _market(_NOW - 3_600, 50, _ME, 2_100_000)]
    assert daily_record.settle_bids(entries, _ME, date(2026, 12, 2), fs=fs) == 0
    assert fs.docs[path]["50"]["won"] is False


# --- the board page into the archive -----------------------------------------


def _biwenger(pages):
    biwenger = MagicMock()
    biwenger.get_board_messages.side_effect = lambda url: {
        "data": pages.pop(0) if pages else []
    }
    return biwenger


def test_the_morning_reads_one_page_when_it_reaches_the_archive():
    old = _market(_NOW - 5 * 86_400, 1, 8, 1_000)
    new = _market(_NOW - 3_600, 2, 8, 1_000)
    biwenger = _biwenger([[new, old] + [{"type": "text", "date": 1}] * 48])
    page = daily_record.recent_board(biwenger, {board_entry_key(old)})
    assert biwenger.get_board_messages.call_count == 1
    assert new in page


def test_the_first_page_uses_the_url_the_prize_check_reads():
    from packages.biwenger_tools.api import config

    biwenger = _biwenger([[]])
    daily_record.recent_board(biwenger, set())
    assert biwenger.get_board_messages.call_args.args[0] == (
        f"{config.LEAGUE_BOARD_ALL_URL}&limit=50"
    )


def test_the_morning_pages_back_until_the_archive_but_no_further_than_a_bound():
    full = [_market(_NOW - 3_600 - i, 100 + i, 8, 1_000) for i in range(50)]
    biwenger = _biwenger([list(full) for _ in range(20)])
    daily_record.recent_board(biwenger, set())
    assert biwenger.get_board_messages.call_count == daily_record.MAX_PAGES


def test_new_settled_money_entries_are_archived_once():
    new = _market(_NOW - 3_600, 2, 8, 1_000)
    young = _market(_NOW - 60, 3, 8, 1_000)
    fs = _Fs()
    store = MagicMock()
    store.load.return_value = [_START]
    count, entries = daily_record.archive_board(
        _biwenger([[young, new]]), "26-27", _NOW, store=store, fs=fs
    )
    assert count == 1
    ((path, pairs),) = fs.batches
    assert path == "board_archive/26-27/entries"
    assert [k for k, _ in pairs] == [board_entry_key(new)]
    assert _START in entries and new in entries


# --- the league's cash ------------------------------------------------------


def test_the_cash_snapshot_is_rebuilt_from_the_board_with_no_extra_read():
    entries = [_START, _market(_NOW - 3_600, 2, 8, 1_000_000)]
    fs = _Fs()
    snap = daily_record.snapshot_cash(entries, date(2026, 12, 2), fs=fs)
    doc = fs.docs["league_snapshots"]["2026-12-02"]
    assert doc["cash"]["8"] == snap["cash"]["8"]
    assert "expires_at" in doc


def test_the_day_s_squads_and_its_cash_share_a_document_and_neither_erases_the_other():
    fs = _Fs()
    daily_record.write_squads(date(2026, 12, 2), {"8": [{"bw_id": 1}]}, fs=fs)
    daily_record.snapshot_cash([_START], date(2026, 12, 2), fs=fs)
    doc = fs.docs["league_snapshots"]["2026-12-02"]
    assert doc["squads"] == {"8": [{"bw_id": 1}]}
    assert "cash" in doc and "expires_at" in doc


def test_jornada_perfecta_s_word_on_every_player_is_kept_for_the_day():
    """An injury's estimated return is overwritten every day; without the
    history no rule built on it can be checked."""
    fs = _Fs()
    players = {1: {"id": 1, "name": "Uno"}, 2: {"id": 2, "name": "Dos"}}
    jp = {
        "by_id": {
            1: {
                "status": "injured",
                "estimatedReturn": "Finales de enero",
                "nextMatch": {"playerInLineup": False},
            }
        }
    }
    daily_record.write_jp_status(players, jp, date(2026, 12, 6), fs=fs)
    daily_record.snapshot_cash([_START], date(2026, 12, 6), fs=fs)

    doc = fs.docs["league_snapshots"]["2026-12-06"]
    assert doc["jp"] == {
        "1": {"status": "injured", "return": "Finales de enero", "in_lineup": False}
    }
    assert "cash" in doc


# --- the digest's own decisions ---------------------------------------------


def test_the_summary_is_made_storable():
    summary = daily_record.storable(
        {"trader": {"sold": {3, 1}}, "by_id": {7: "x"}, "obj": object()}
    )
    assert summary["trader"]["sold"] == [1, 3]
    assert summary["by_id"] == {"7": "x"}
    assert isinstance(summary["obj"], str)


@pytest.mark.parametrize("step", ["jp", "archive", "settle", "cash"])
def test_one_failing_step_never_costs_the_others(monkeypatch, step):
    calls = []

    def ok(name, value):
        def f(*a, **k):
            calls.append(name)
            return value

        return f

    def boom(*a, **k):
        raise RuntimeError(step)

    monkeypatch.setattr(
        daily_record,
        "archive_board",
        boom if step == "archive" else ok("archive", (0, [_START])),
    )
    monkeypatch.setattr(
        daily_record, "settle_bids", boom if step == "settle" else ok("settle", 0)
    )
    monkeypatch.setattr(
        daily_record, "snapshot_cash", boom if step == "cash" else ok("cash", {})
    )
    monkeypatch.setattr(
        daily_record, "write_jp_status", boom if step == "jp" else ok("jp", 0)
    )
    ctx = MagicMock()
    ctx.biwenger.user_id = _ME
    result = daily_record.run(ctx, now=_NOW)
    assert "error" in result[step]
