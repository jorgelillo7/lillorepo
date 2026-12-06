"""Every received offer and what became of it, kept after Biwenger drops it.

Biwenger withdraws a market offer after two days and a manager's after seven,
so who offered what, against which value, and what was decided is lost unless
it is written down. One document per offer, `received_offers/{offer_id}`,
written each time the inbox is read and again when it is decided; each carries
`expires_at`, deleted by the collection's TTL policy after `TTL_DAYS`.
"""

from datetime import datetime, timedelta, timezone

from core.sdk import firestore as fs
from core.utils import get_logger

logger = get_logger(__name__)

COLLECTION = "received_offers"
TTL_DAYS = 400

_KEPT = (
    "player_id",
    "offer_amount",
    "cf_price",
    "acq_price",
    "acq_date",
    "sf",
    "is_starter",
    "xi_loss",
    "until",
    "recommendation",
)


def _expiry(now: datetime) -> datetime:
    return now.astimezone(timezone.utc) + timedelta(days=TTL_DAYS)


def record(offers: list[dict], raw: list[dict], now: datetime) -> int:
    """Store each scored offer with who made it (`offerer_id`, `None` for the
    public market), as seen at `now`. Returns how many were written. Never
    raises: the inbox is the record's source, not its reason."""
    offerers = {
        o.get("id"): ((o.get("from") or {}).get("id") or None)
        for o in raw or []
        if isinstance(o, dict)
    }
    written = 0
    for offer in offers:
        try:
            doc = {key: offer.get(key) for key in _KEPT}
            doc.update(
                offer_id=offer["offer_id"],
                offerer_id=offerers.get(offer["offer_id"]),
                last_seen=now.isoformat(),
                expires_at=_expiry(now),
            )
            fs.set_document(COLLECTION, str(offer["offer_id"]), doc, merge=list(doc))
            written += 1
        except Exception:
            logger.exception(
                "Received offer not recorded.",
                extra={"offer_id": offer.get("offer_id")},
            )
    return written


def record_decision(offer_id: int, decision: str, by: str, now: datetime) -> None:
    """What was done with an offer: `decision` (accepted or rejected), `by`
    (`owner` or `auto`). Never raises."""
    try:
        fs.set_document(
            COLLECTION,
            str(offer_id),
            {
                "decision": decision,
                "decided_by": by,
                "decided_at": now.isoformat(),
                "expires_at": _expiry(now),
            },
            merge=["decision", "decided_by", "decided_at", "expires_at"],
        )
    except Exception:
        logger.exception("Offer decision not recorded.", extra={"offer_id": offer_id})
