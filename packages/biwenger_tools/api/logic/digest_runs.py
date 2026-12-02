"""One daily digest per Madrid day, across instances and duplicate deliveries.

Cloud Scheduler delivers at least once: the same tick can reach the service
twice, seconds apart, on two instances. `digest_runs/{day}` records the run
(`status`, `started_at`, `finished_at`) and a transaction lets only one caller
start it. A failed run may be retried, and one that never finished (an
instance killed mid-run) stops blocking after `STALE_S`.
"""

import json
from datetime import datetime
from datetime import time as dt_time

from core.sdk import firestore as fs
from core.utils import get_logger

logger = get_logger(__name__)

COLLECTION = "digest_runs"
STALE_S = 900
# The digest starts at 07:15 and is due within five minutes (its SLO); by
# 07:30 a run that is not `done` has failed or never started.
OVERDUE_AT = dt_time(7, 30)
# The message the alert policy matches (`infra/monitoring.tf`).
OVERDUE_LOG = "Daily digest overdue."


def may_start(doc: dict, now: float) -> bool:
    """Whether a run may start, given the day's document (empty if none)."""
    status = doc.get("status")
    if status == "done":
        return False
    if status == "running":
        return now - (doc.get("started_at") or 0) >= STALE_S
    return True


def claim(day: str, now: float) -> bool:
    """Atomically take the day. False means another delivery already has it."""

    def txn(transaction):
        ref = fs.get_client().collection(COLLECTION).document(day)
        snapshot = ref.get(transaction=transaction)
        if not may_start(snapshot.to_dict() if snapshot.exists else {}, now):
            return False
        transaction.set(ref, {"status": "running", "started_at": now})
        return True

    return fs.run_transaction(txn)


def finish(day: str, *, ok: bool, now: float, summary: dict | None = None) -> None:
    """Close the day's run: `done` blocks the day, `failed` leaves it open.

    `summary`, what the digest decided, is stored after the status and on its
    own: a summary Firestore refuses must not leave the day open to a second
    run.
    """
    fs.set_document(
        COLLECTION,
        day,
        {"status": "done" if ok else "failed", "finished_at": now},
        merge=True,
    )
    if summary is None:
        return
    try:
        fs.set_document(COLLECTION, day, {"summary": _storable(summary)}, merge=True)
    except Exception:
        logger.exception("Digest summary not stored.", extra={"day": day})


def _storable(value):
    """Sets as sorted lists, map keys as strings, anything else not JSON as text."""
    return json.loads(
        json.dumps(
            value,
            default=lambda v: sorted(v) if isinstance(v, (set, frozenset)) else str(v),
        )
    )


def overdue(doc: dict, now: datetime) -> bool:
    """Whether the day's digest is late and not yet reported: past
    `OVERDUE_AT` (Madrid), not `done`, and no alarm raised for the day."""
    if now.timetz().replace(tzinfo=None) < OVERDUE_AT:
        return False
    return doc.get("status") != "done" and not doc.get("overdue_alerted")


def check_overdue(now: datetime, notify=None) -> dict:
    """Raise the late-digest alarm once a day: an ERROR log the alert policy
    matches, and a Telegram line through `notify` when given. Marks the day
    so the next ticks stay quiet; a later digest run is not blocked by it."""
    day = now.date().isoformat()
    doc = fs.get_document(COLLECTION, day) or {}
    if not overdue(doc, now):
        return {}
    logger.error(OVERDUE_LOG, extra={"day": day, "status": doc.get("status")})
    fs.set_document(COLLECTION, day, {"overdue_alerted": True}, merge=True)
    if notify is not None:
        try:
            notify(
                "🚨 <b>El digest de hoy no ha terminado</b> "
                f"(estado: {doc.get('status') or 'sin empezar'}). "
                "Las pujas y la alineación de la mañana pueden faltar."
            )
        except Exception:
            logger.exception("Could not send the late-digest alarm.")
    return {"overdue": day, "status": doc.get("status")}
