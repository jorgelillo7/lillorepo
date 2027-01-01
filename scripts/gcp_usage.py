#!/usr/bin/env python3
"""What the billing account really used in a month, against the free tiers.

    python3 scripts/gcp_usage.py [--month YYYY-MM]

Read-only. Adds up every project of the account, as the free tiers do, from
Cloud Monitoring: Cloud Run compute, requests and outbound traffic, and the
average size of the image repositories. Without `--month` it reads the current
month and also projects it to its end. Cloud Monitoring keeps about six weeks.

The figures are close to the invoice, not the invoice: the exact line of a
charge is in Cloud Billing > Reports, grouped by SKU. Exits 1 when something
is over its free tier, or on course to be.
"""

import argparse
import json
import subprocess
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

PROJECTS = ("biwenger-tools", "be-water-app")
GIB = 2**30

# No service has more than 1 vCPU or 512 MiB, so billed instance time bounds both.
MAX_VCPU = 1
MAX_MEMORY_GIB = 0.5

FREE_VCPU_SECONDS = 180_000
FREE_GIB_SECONDS = 360_000
FREE_REQUESTS = 2_000_000
FREE_EGRESS_GIB = 1
FREE_REGISTRY_GIB = 0.5

WARN_AT = 0.8


def month_window(month, now):
    """(start, end, share of the month elapsed) for `YYYY-MM`, or for now's month."""
    start = datetime.strptime(month or now.strftime("%Y-%m"), "%Y-%m")
    start = start.replace(tzinfo=timezone.utc)
    if start >= now:
        raise ValueError(f"{month} has not started")
    following = (start + timedelta(days=32)).replace(day=1)
    end = min(now, following)
    return start, end, (end - start) / (following - start)


def time_average(points, start, end):
    """Mean of a stepped gauge over the window; `points` are (time, value)."""
    points = sorted(points)
    if not points:
        return 0.0
    before = [value for when, value in points if when <= start]
    inside = [(when, value) for when, value in points if start < when < end]
    current = before[-1] if before else points[0][1]
    total, last = 0.0, start
    for when, value in inside:
        total += current * (when - last).total_seconds()
        current, last = value, when
    total += current * (end - last).total_seconds()
    return total / (end - start).total_seconds()


def status(used, free):
    if used > free:
        return "OVER"
    return "WARN" if used > free * WARN_AT else "OK"


def read_series(project, metric, start, end, token, **aggregation):
    """Every (time, value) of a metric, its series merged into one list."""
    query = {
        "filter": f'metric.type="{metric}"',
        "interval.startTime": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "interval.endTime": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
        **{f"aggregation.{key}": value for key, value in aggregation.items()},
    }
    points, page = [], ""
    while page is not None:
        url = (
            f"https://monitoring.googleapis.com/v3/projects/{project}/timeSeries?"
            + urllib.parse.urlencode({**query, "pageToken": page})
        )
        request = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
        with urllib.request.urlopen(request, timeout=60) as response:
            body = json.load(response)
        for series in body.get("timeSeries", []):
            for point in series["points"]:
                when = datetime.strptime(point["interval"]["endTime"][:19], "%Y-%m-%dT%H:%M:%S")
                value = float(next(iter(point["value"].values())))
                points.append((when.replace(tzinfo=timezone.utc), value))
        page = body.get("nextPageToken") or None
    return points


def total(project, metric, start, end, token):
    seconds = int((end - start).total_seconds()) // 60 * 60
    points = read_series(
        project,
        metric,
        end - timedelta(seconds=seconds),
        end,
        token,
        alignmentPeriod=f"{seconds}s",
        perSeriesAligner="ALIGN_DELTA",
        crossSeriesReducer="REDUCE_SUM",
    )
    return sum(value for _, value in points)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--month", help="YYYY-MM; the current month by default")
    args = parser.parse_args()
    start, end, elapsed = month_window(args.month, datetime.now(timezone.utc))
    token = subprocess.check_output(["gcloud", "auth", "print-access-token"], text=True).strip()

    def account(metric):
        return sum(total(p, f"run.googleapis.com/{metric}", start, end, token) for p in PROJECTS)

    seconds = account("container/billable_instance_time")
    registry = sum(
        time_average(
            read_series(
                p,
                "artifactregistry.googleapis.com/repository/size",
                # The size is only reported when it moves: look back for the last one.
                start - timedelta(days=10),
                end,
                token,
            ),
            start,
            end,
        )
        for p in PROJECTS
    )
    # (name, used so far, free in a month, whether it adds up day after day)
    rows = [
        ("Cloud Run vCPU-s", seconds * MAX_VCPU, FREE_VCPU_SECONDS, True),
        ("Cloud Run GiB-s", seconds * MAX_MEMORY_GIB, FREE_GIB_SECONDS, True),
        ("Cloud Run requests", account("request_count"), FREE_REQUESTS, True),
        (
            "Cloud Run egress GiB",
            account("container/network/sent_bytes_count") / GIB,
            FREE_EGRESS_GIB,
            True,
        ),
        ("Registry mean GiB", registry / GIB, FREE_REGISTRY_GIB, False),
    ]

    print(f"=== Billing account — real use, {start:%Y-%m} ({elapsed:.0%} of the month) ===")
    worst = 0
    for name, used, free, accumulates in rows:
        expected = used / elapsed if accumulates else used
        state = status(expected, free)
        worst = max(worst, state == "OVER")
        print(f"  {state:<5}{name:<22}{used:>12,.2f} of {free:,}   month end: {expected:,.2f}")
    return int(worst)


if __name__ == "__main__":
    sys.exit(main())
