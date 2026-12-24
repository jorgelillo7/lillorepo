"""Firestore access for be_water: waters catalog + users (favorites).

Collections (project `be-water-app`):
    waters/{water_id}  — one doc per bottled water (see domain.Water)
    users/{nickname}   — {"favorites": [water_id, ...]}
    water_analyses/{water_id}__{analysis_date}
                       — one lab analysis of a water, the browsable history
                         behind the ficha's current composition
    water_revisions/{water_id}__{timestamp}
                       — snapshot of a water taken just before a contribution
                         overwrote its composition, so a bad edit can be undone
                         (scripts/revert_water.py)

`water_analyses` and `water_revisions` answer different questions and are kept
apart on purpose: one is history worth reading, the other is an undo trail with
a `delete_revision`. Merging them would make erasing a typo and erasing a year
the same operation.
"""

import threading
import time
from datetime import datetime, timezone

from core.sdk import firestore
from core.utils import get_logger
from packages.be_water.web.domain import Water

logger = get_logger(__name__)

WATERS = "waters"
USERS = "users"
USAGE = "usage"
ANALYSES = "water_analyses"
REVISIONS = "water_revisions"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# The catalogue and the analyses are read by almost every page and change a few
# times a day, so a read is reused for this long. A write on this instance drops
# it at once; another instance's write shows here after at most this long.
CACHE_SECONDS = 60
_cache: dict[str, tuple[float, list]] = {}
_cache_lock = threading.Lock()


def _cached(key: str, load):
    """`load()` at most once per `CACHE_SECONDS`; callers get their own list."""
    with _cache_lock:
        hit = _cache.get(key)
        if hit and time.monotonic() - hit[0] < CACHE_SECONDS:
            return list(hit[1])
    value = load()
    with _cache_lock:
        _cache[key] = (time.monotonic(), value)
    return list(value)


def clear_cache() -> None:
    """Forget what was read, so the next read goes to Firestore."""
    with _cache_lock:
        _cache.clear()


def get_all_waters() -> list[Water]:
    return _cached(
        WATERS,
        lambda: [
            Water.from_firestore(doc_id, data)
            for doc_id, data in firestore.list_documents(WATERS)
        ],
    )


def get_water(water_id: str) -> Water | None:
    data = firestore.get_document(WATERS, water_id)
    return Water.from_firestore(water_id, data) if data else None


def save_water(water: Water) -> None:
    firestore.set_document(WATERS, water.id, water.to_firestore())
    clear_cache()
    logger.info("Water saved.", extra={"water_id": water.id})


def save_revision(previous: Water, *, replaced_by: str, reason: str) -> str:
    """Snapshot a water as it stands before an overwrite. Returns the revision
    id. The whole previous document is stored so a revert is a single write."""
    revision_id = f"{previous.id}__{_now_iso()}"
    firestore.set_document(
        REVISIONS,
        revision_id,
        {
            "water_id": previous.id,
            "saved_at": _now_iso(),
            "replaced_by": replaced_by,
            "reason": reason,
            "previous": previous.to_firestore(),
        },
    )
    logger.info(
        "Water revision stored.",
        extra={"water_id": previous.id, "revision_id": revision_id, "reason": reason},
    )
    return revision_id


def analysis_id(water_id: str, analysis_date: str) -> str:
    """The key of one analysis. Keyed by the date the lab did the work, not by
    when it was uploaded, so resubmitting the same label lands on the same
    document and replacing an entry needs no query."""
    return f"{water_id}__{analysis_date}"


def save_analysis(water: Water, added_at: str | None = None) -> str:
    """Store this water's composition as the analysis of its `analysis_date`,
    added now unless `added_at` says when it first was.

    Only ever called for a dated composition — an undated one has no place on a
    timeline and the caller decides that (see `submission.analysis_outcome`).

    The entry carries its own proof: the minerals, which of them a label
    confirmed, where the rest came from, and the photo of that label. A ✓ that
    lived on the ficha instead would end up describing one year's label over
    another year's numbers. The bottle shot travels too — a label redesign is
    part of what changed between one analysis and the next.
    """
    if not water.analysis_date:
        raise ValueError("save_analysis needs a dated composition")
    entry_id = analysis_id(water.id, water.analysis_date)
    firestore.set_document(
        ANALYSES,
        entry_id,
        {
            "water_id": water.id,
            "analysis_date": water.analysis_date,
            "minerals": water.minerals,
            "verified_fields": water.verified_fields,
            "sources": water.sources,
            "label_photo_url": water.label_photo_url,
            "photo_url": water.photo_url,
            "added_by": water.added_by,
            "added_at": added_at or _now_iso(),
        },
    )
    clear_cache()
    logger.info(
        "Water analysis stored.",
        extra={"water_id": water.id, "analysis_date": water.analysis_date},
    )
    return entry_id


def get_analysis(water_id: str, analysis_date: str) -> dict | None:
    return firestore.get_document(ANALYSES, analysis_id(water_id, analysis_date))


def all_analyses() -> list[dict]:
    """Every analysis ever recorded.

    A full scan, unlike `list_analyses`, and deliberately: the community page
    ranks contributors across the whole catalog, so it needs the collection
    once per page rather than once per water. The ficha's per-water read is
    the one that had to stop scanning.
    """
    return _cached(
        ANALYSES, lambda: [data for _, data in firestore.list_documents(ANALYSES)]
    )


def list_analyses(water_id: str) -> list[dict]:
    """This water's analyses, newest first.

    Queried by `water_id` rather than scanned: every ficha with a date reads
    this on every view, and a scan grows with the whole collection instead of
    with the water being looked at. `water_analyses` grows faster than
    `waters` — a new entry per re-labelling, and nothing prunes it — so the
    scan made one page view cost the entire history of the catalog. Firestore
    indexes single root fields on its own, so this needs no composite index.

    Sorted in Python on the date string: `YYYY` and `YYYY-MM` compare
    correctly against each other, and a plain year sorts before any month of
    the same year, which is the same ordering `domain.analysis_is_older`
    applies — and the result set is now small enough that sorting it here
    costs nothing.
    """
    entries = firestore.query(ANALYSES, field="water_id", op="==", value=water_id)
    return sorted(entries, key=lambda e: e.get("analysis_date") or "", reverse=True)


def list_revisions(water_id: str | None = None) -> list[tuple[str, dict]]:
    """(revision_id, data) newest first, optionally for a single water."""
    revisions = [
        (doc_id, data)
        for doc_id, data in firestore.list_documents(REVISIONS)
        if water_id is None or data.get("water_id") == water_id
    ]
    return sorted(revisions, key=lambda pair: pair[1].get("saved_at", ""), reverse=True)


def delete_revision(revision_id: str) -> None:
    firestore.delete_document(REVISIONS, revision_id)
    logger.info("Water revision deleted.", extra={"revision_id": revision_id})


def set_water_sources(water_id: str, sources: dict) -> None:
    """Update only the provenance map, leaving the rest of the doc untouched."""
    firestore.set_document(WATERS, water_id, {"sources": sources}, merge=True)
    clear_cache()


def delete_water(water_id: str) -> None:
    """Delete the ficha and its analysis series together. Left behind, the
    entries would reattach themselves to any water later given the same id."""
    for entry in list_analyses(water_id):
        entry_id = analysis_id(water_id, entry["analysis_date"])
        firestore.delete_document(ANALYSES, entry_id)
    firestore.delete_document(WATERS, water_id)
    clear_cache()
    logger.info("Water deleted.", extra={"water_id": water_id})


def get_user(nickname: str) -> dict | None:
    return firestore.get_document(USERS, nickname)


def get_all_users() -> dict[str, dict]:
    return dict(firestore.list_documents(USERS))


def ensure_user(nickname: str) -> dict:
    user = get_user(nickname)
    if user is None:
        user = {"favorites": [], "created_at": _now_iso()}
        firestore.set_document(USERS, nickname, user)
        logger.info("User created.", extra={"nickname": nickname})
    return user


def _update_user(nickname: str, **fields) -> None:
    """Write only these fields: the document also holds the Google link and the
    block, which a whole-document write would erase or bring back stale."""
    firestore.set_document(USERS, nickname, fields, merge=list(fields))


def touch_user(nickname: str) -> None:
    """Record activity (last_seen) — called on login and contributions."""
    ensure_user(nickname)
    _update_user(nickname, last_seen=_now_iso())


def find_nickname_by_google_email(email: str) -> str | None:
    """The nickname a Google account is linked to, or None."""
    for nickname, user in get_all_users().items():
        if user.get("google_email") == email:
            return nickname
    return None


def link_google_email(nickname: str, email: str) -> None:
    """Bind a nickname to a Google account; only it can sign in as that nickname."""
    ensure_user(nickname)
    _update_user(nickname, google_email=email, last_seen=_now_iso())
    logger.info("Nickname linked to Google.", extra={"nickname": nickname})


def set_user_blocked(nickname: str, blocked: bool) -> None:
    """Blocked users can't log in or contribute (enforced in the routes)."""
    ensure_user(nickname)
    _update_user(nickname, blocked=blocked)
    logger.info("User block toggled.", extra={"nickname": nickname, "blocked": blocked})


def toggle_favorite(nickname: str, water_id: str) -> bool:
    """Add/remove a favorite. Returns True if it ended up as favorite."""
    user = ensure_user(nickname)
    favorites = list(user.get("favorites", []))
    if water_id in favorites:
        favorites.remove(water_id)
        is_favorite = False
    else:
        favorites.append(water_id)
        is_favorite = True
    _update_user(nickname, favorites=favorites)
    return is_favorite


def get_favorites(nickname: str, catalog: list[Water]) -> list[Water]:
    user = get_user(nickname)
    if not user:
        return []
    fav_ids = set(user.get("favorites", []))
    return [w for w in catalog if w.id in fav_ids]


def claim_paid_call(kind: str, cap: int) -> bool:
    """Count one paid call of `kind` against today's cap; False when spent.

    One document per kind and UTC day, incremented in a transaction so two
    instances cannot both take the last slot. A call is counted when it is
    allowed, whether or not it then succeeds. If the count cannot be read or
    written the answer is no: spend is refused rather than left uncounted.
    """
    if cap <= 0:
        return False
    doc_id = f"{kind}__{datetime.now(timezone.utc):%Y-%m-%d}"

    def claim(transaction) -> bool:
        reference = firestore.get_client().collection(USAGE).document(doc_id)
        count = int(
            (reference.get(transaction=transaction).to_dict() or {}).get("count", 0)
        )
        if count >= cap:
            return False
        transaction.set(reference, {"kind": kind, "count": count + 1})
        return True

    try:
        allowed = bool(firestore.run_transaction(claim))
    except Exception:  # any failure means "do not spend"
        logger.error("Paid-call counter unavailable; refusing.", extra={"kind": kind})
        return False
    if not allowed:
        logger.warning("Daily paid-call cap reached.", extra={"kind": kind, "cap": cap})
    return allowed
