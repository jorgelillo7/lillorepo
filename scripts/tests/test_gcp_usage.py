"""The arithmetic of `gcp_usage.py`; nothing here calls Google."""

from datetime import datetime, timedelta, timezone

import pytest

from scripts import gcp_usage

START = datetime(2026, 12, 1, tzinfo=timezone.utc)


def test_a_past_month_is_read_whole():
    now = datetime(2027, 1, 2, tzinfo=timezone.utc)
    assert gcp_usage.month_window("2026-12", now) == (
        START,
        datetime(2027, 1, 1, tzinfo=timezone.utc),
        1,
    )


def test_the_current_month_stops_now():
    now = datetime(2027, 1, 2, tzinfo=timezone.utc)
    start, end, elapsed = gcp_usage.month_window(None, now)
    assert (start.month, end) == (1, now)
    assert elapsed == pytest.approx(1 / 31)


def test_a_month_to_come_is_refused():
    with pytest.raises(ValueError):
        gcp_usage.month_window("2027-02", datetime(2027, 1, 2, tzinfo=timezone.utc))


def test_the_average_weighs_each_size_by_how_long_it_lasted():
    points = [
        (START - timedelta(days=3), 100),
        (START + timedelta(hours=6), 500),
        (START + timedelta(hours=12), 100),
    ]
    assert gcp_usage.time_average(points, START, START + timedelta(days=1)) == 200


def test_without_an_earlier_size_the_first_one_seen_stands():
    points = [(START + timedelta(hours=12), 100)]
    assert gcp_usage.time_average(points, START, START + timedelta(days=1)) == 100


def test_no_size_at_all_is_an_empty_repository():
    assert gcp_usage.time_average([], START, START + timedelta(days=1)) == 0


@pytest.mark.parametrize("used, expected", [(0.1, "OK"), (0.45, "WARN"), (0.6, "OVER")])
def test_status(used, expected):
    assert gcp_usage.status(used, 0.5) == expected
