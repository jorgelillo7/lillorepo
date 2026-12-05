"""Firestore persistence for the projection ledger.

Mirrors `rebuild_store` for `rebuild.py`: `projection_ledger.py` stays pure
(no I/O); this module owns the one collection the daily snapshot and the
grading/backfill script both need, one document per round.
"""

from typing import Optional

from core.sdk import firestore as fs
from packages.biwenger_tools.api.logic.projection_ledger import SCHEMA_VERSION

COLLECTION = "proyecciones"


def doc_id(season: str, round_id: int) -> str:
    return f"{season}-{round_id}"


def write(snapshot: dict) -> None:
    """Overwrite the round's document with this morning's snapshot.

    A plain `set`, not a merge: the ledger's own scheduling rule
    (`projection_ledger.target_round`) is that only the last projection
    before the round's kickoff survives, so today's read replacing
    yesterday's is the intended behaviour, not data loss.
    """
    fs.set_document(
        COLLECTION, doc_id(snapshot["season"], snapshot["round_id"]), snapshot
    )


def read(season: str, round_id: int) -> Optional[dict]:
    return fs.get_document(COLLECTION, doc_id(season, round_id))


_ID_KEYED = ("player_points", "player_minutes")


def _for_firestore(actual: dict) -> dict:
    """`player_points` and `player_minutes` keyed by string, because Firestore
    refuses anything else for a map key. Callers work in Biwenger ids, which
    are integers, so the conversion lives here rather than in each of them —
    the backfill died on exactly this, three modules away from where it could
    be fixed once."""
    return _rekey(actual, str)


def _from_firestore(actual: dict) -> dict:
    """The inverse, so a reader never has to know it was ever a string."""
    return _rekey(actual, int)


def _rekey(actual: dict, key) -> dict:
    if not isinstance(actual, dict):
        return actual
    return {
        **actual,
        **{
            field: {key(k): v for k, v in actual[field].items()}
            for field in _ID_KEYED
            if isinstance(actual.get(field), dict)
        },
    }


def write_actual(season: str, round_id: int, actual: dict) -> None:
    """Set a round's real outcome on whatever document already exists — a
    projection snapshot gaining its comparison, or a `write_backfill` record
    gaining the outcome it was seeded for — leaving its other fields alone.

    The `actual` field is replaced whole: Firestore's `merge=True` merges
    nested maps key by key, which kept an old outcome's points beside a new
    `covered_by`."""
    fs.set_document(
        COLLECTION,
        doc_id(season, round_id),
        {"actual": _for_firestore(actual)},
        merge=["actual"],
    )


def write_league_lineups(season: str, round_id: int, lineups: list[dict]) -> None:
    """Set a round's `league_lineups` (every manager's fielded lineup), leaving
    the projection and the outcome alone."""
    fs.set_document(
        COLLECTION,
        doc_id(season, round_id),
        {"league_lineups": lineups},
        merge=["league_lineups"],
    )


def write_league_points(season: str, round_id: int, points: list[dict]) -> None:
    """Set `actual.league_points` on a round that already holds its outcome,
    leaving the rest of `actual` and of the document alone."""
    fs.set_document(
        COLLECTION,
        doc_id(season, round_id),
        {"actual": {"league_points": points}},
        merge=["actual.league_points"],
    )


def write_refused_since(season: str, round_id: int, at: str) -> None:
    """Mark when a round was first refused for missing reports; its week of
    retries counts from here."""
    fs.set_document(
        COLLECTION,
        doc_id(season, round_id),
        {"refused_since": at},
        merge=["refused_since"],
    )


def write_schema_version(season: str, round_id: int) -> None:
    """Stamp a round written before the schema was named with its version."""
    fs.set_document(
        COLLECTION,
        doc_id(season, round_id),
        {"schema_version": SCHEMA_VERSION},
        merge=["schema_version"],
    )


def write_backfill(
    season: str, round_id: int, round_name: str | None, captured_at: str, actual: dict
) -> None:
    """A record for a round that finished before the ledger ever captured a
    projection for it. `has_projection: False` says so explicitly — this must
    never be mistaken for a projection of zero."""
    fs.set_document(
        COLLECTION,
        doc_id(season, round_id),
        {
            "season": season,
            "round_id": round_id,
            "round_name": round_name,
            "captured_at": captured_at,
            "has_projection": False,
            "schema_version": SCHEMA_VERSION,
            "actual": _for_firestore(actual),
        },
    )


def _restored(document: dict) -> dict:
    actual = document.get("actual")
    if not isinstance(actual, dict):
        return document
    return {**document, "actual": _from_firestore(actual)}


def list_all() -> list:
    """Every round's document, for the grading script to walk."""
    return [_restored(data) for _, data in fs.list_documents(COLLECTION)]
