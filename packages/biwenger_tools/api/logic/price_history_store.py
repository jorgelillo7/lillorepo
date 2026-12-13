"""Firestore persistence for the daily price snapshots the trader reads.

One document a day, `price_snapshots/{YYYY-MM-DD}`, holding every player's
cf-base price, the ids in the squad that day (so a player just sold is
not bought back) and the best eleven the trader computed, with whether the
Oráculo blend was on (so a starter is not sold for a change of source).
Each carries `expires_at`, which the collection's TTL policy
(`infra/firestore.tf`) deletes after `TTL_DAYS`: more than a season, so
price history outlives the questions asked of it.
"""

from datetime import date, datetime, timedelta, timezone

from core.sdk import firestore as fs

COLLECTION = "price_snapshots"
TTL_DAYS = 400


def _expiry(day: date) -> datetime:
    return datetime(day.year, day.month, day.day, tzinfo=timezone.utc) + timedelta(
        days=TTL_DAYS
    )


def write(
    day: date,
    prices: dict[int, int],
    squad: set[int] | None = None,
    eleven: set[int] | None = None,
    blended: bool = False,
) -> None:
    """Store `day`'s prices, the squad's player ids, the best eleven's ids
    that day and whether that eleven was computed with the Oráculo blend on,
    replacing an earlier write of the same day."""
    fs.set_document(
        COLLECTION,
        day.isoformat(),
        {
            "date": day.isoformat(),
            "prices": {str(k): v for k, v in prices.items()},
            "squad": sorted(squad or ()),
            "eleven": sorted(eleven or ()),
            "eleven_blended": blended,
            "expires_at": _expiry(day),
        },
    )


def extend_expiry() -> int:
    """Give every stored day the current `TTL_DAYS`, and return how many were
    re-stamped. Days written under a shorter retention would otherwise be
    deleted on their old date. One small read when there is nothing to do: the
    oldest day already carries the current expiry."""
    oldest = fs.query(COLLECTION, order_by="date", direction="ASCENDING", limit=1)
    if not oldest or not _stale(oldest[0]):
        return 0
    stale = [d for d in fs.query(COLLECTION, order_by="date") if _stale(d)]
    for doc in stale:
        fs.set_document(
            COLLECTION,
            doc["date"],
            {"expires_at": _expiry(date.fromisoformat(doc["date"]))},
            merge=["expires_at"],
        )
    return len(stale)


def _stale(doc: dict) -> bool:
    try:
        day = date.fromisoformat(doc.get("date") or "")
    except ValueError:
        return False
    expires = doc.get("expires_at")
    return expires is None or expires < _expiry(day)


def recent_squads(days: int) -> list[set[int]]:
    """The squad's player ids on each of the last `days` snapshots that
    recorded one, oldest first."""
    docs = fs.query(COLLECTION, order_by="date", direction="DESCENDING", limit=days)
    return [{int(p) for p in d["squad"]} for d in reversed(docs) if d.get("squad")]


def recent_elevens(until: date, days: int) -> dict[date, tuple[set[int], bool]]:
    """`{day: (eleven ids, blended)}` for the `days` calendar days ending on
    `until`, only the days stored with an eleven."""
    docs = fs.query(
        COLLECTION,
        field="date",
        op="<=",
        value=until.isoformat(),
        order_by="date",
        direction="DESCENDING",
        limit=days,
    )
    start = until - timedelta(days=days)
    return {
        day: ({int(p) for p in d["eleven"]}, bool(d.get("eleven_blended")))
        for d in docs
        if d.get("eleven") and (day := date.fromisoformat(d["date"])) > start
    }


def prices_on(day: date) -> dict[int, int] | None:
    """`day`'s prices keyed by integer player id, or `None` when no snapshot
    was stored that day — which is not a market of free players."""
    doc = fs.get_document(COLLECTION, day.isoformat())
    if doc is None:
        return None
    return {int(k): v for k, v in (doc.get("prices") or {}).items()}


def recent(days: int, until: date | None = None) -> list[dict[int, int]]:
    """The `days` calendar days ending on `until` (default: the newest stored
    day), oldest first, keyed by integer player id. A day with no snapshot is
    `{}`, so a streak never bridges it."""
    bound = {"field": "date", "op": "<=", "value": until.isoformat()} if until else {}
    docs = fs.query(
        COLLECTION, order_by="date", direction="DESCENDING", limit=days, **bound
    )
    stored = {
        d["date"]: {int(k): v for k, v in (d.get("prices") or {}).items()}
        for d in docs
        if d.get("date")
    }
    if not stored and until is None:
        return []
    end = until or max(date.fromisoformat(d) for d in stored)
    return [
        stored.get((end - timedelta(days=back)).isoformat(), {})
        for back in reversed(range(days))
    ]
