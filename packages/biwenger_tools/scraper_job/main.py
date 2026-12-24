"""Scraper job: fetch Biwenger board messages and write them to Firestore.

Every run is idempotent — `comunicados/{season}/messages` is keyed by a
content hash, `clausulazos/{season}/transfers` only gains new entries
(Biwenger drops old ones from its feed), and `participacion` and
`tabla_justicia` are rewritten in full (wipe + bulk-write). The board's money
entries are archived raw, append-only, in `board_archive/{season}/entries`.
"""

import hashlib
import time
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from html import escape
from typing import NamedTuple

import requests
from bs4 import BeautifulSoup

from core.constants import MADRID_TZ
from core.sdk import firestore
from core.sdk.telegram import send_telegram_message
from core.utils import get_logger
from packages.biwenger_tools.board_archive import (
    document,
    moves_money,
    new_entries,
    season_floor,
)
from packages.biwenger_tools.cascades import Cascade, find_cascades
from packages.biwenger_tools.domain.models import (
    Anulacion,
    Clausulazo,
    LeagueMessage,
    mark_cancelled,
)
from packages.biwenger_tools.scraper_job import config
from packages.biwenger_tools.scraper_job.logic.processing import (
    build_tabla_justicia,
    categorize_title,
    exact_instants,
    parse_anulaciones,
    parse_clausulazos,
    process_participation,
    sort_messages,
)
from packages.biwenger_tools.sdk.biwenger import (
    BOARD_FOLD_WINDOW_SECONDS,
    BiwengerClient,
    BiwengerError,
)

logger = get_logger(__name__)

_SEASON_START = "seasonStarted"


class _Tally(NamedTuple):
    """What a run added to a collection, what it holds now, what the feed no
    longer returns, and — for clausulazos — how many the admin undid and the
    cascade days of the last week."""

    new: int
    total: int
    missing: int = 0
    cancelled: int = 0
    cascades: tuple[Cascade, ...] = ()


def _clausulazo_time(c: Clausulazo) -> datetime:
    return datetime.strptime(c.fecha, "%d-%m-%Y %H:%M").replace(tzinfo=MADRID_TZ)


def _read_credentials(cfg) -> tuple[str, str]:
    """Read Biwenger credentials from environment / Secret Manager."""
    email = cfg.BIWENGER_EMAIL
    password = cfg.BIWENGER_PASSWORD
    if not all([email, password]):
        raise ValueError("Missing Biwenger credentials (email/password).")
    return email, password


def _existing_message_ids(season: str) -> set[str]:
    """Return the set of `id_hash`es already stored for the season.

    Used as the dedupe filter when processing fresh board messages —
    cheaper than reading full documents because Firestore streams just
    the doc references.
    """
    collection = firestore.get_client().collection(f"comunicados/{season}/messages")
    # `select([])` asks Firestore for empty projections, so each snap only
    # carries its id over the wire — minimum cost for the dedupe lookup.
    return {snap.id for snap in collection.select([]).stream()}


def _existing_messages(season: str) -> list[LeagueMessage]:
    """All current `LeagueMessage`s for the season, used to recompute
    derived collections (participacion) after appending the new ones."""
    return [
        LeagueMessage.from_firestore(doc_id, data)
        for doc_id, data in firestore.list_documents(f"comunicados/{season}/messages")
    ]


def _process_new_messages(
    board_messages: list, existing_ids: set, user_map: dict
) -> list:
    """Parse raw board entries and return only those not already stored."""
    new_messages: list[LeagueMessage] = []
    for item in board_messages:
        content_html = item.get("content", "")
        content_text = BeautifulSoup(content_html, "html.parser").get_text(
            separator=" ", strip=True
        )
        id_hash = hashlib.sha256(
            f"{item.get('date', '')}{content_text}".encode("utf-8")
        ).hexdigest()
        if id_hash in existing_ids:
            continue
        author = item.get("author")
        author_id = author.get("id") if author else None
        fecha = datetime.fromtimestamp(item["date"], tz=timezone.utc).astimezone(
            MADRID_TZ
        )
        title = item.get("title", "Sin título")
        new_messages.append(
            LeagueMessage(
                id_hash=id_hash,
                fecha=fecha.strftime("%d-%m-%Y %H:%M:%S"),
                autor=user_map.get(author_id, "Autor Desconocido"),
                titulo=title,
                contenido=content_html,
                categoria=categorize_title(title),
            )
        )
    return new_messages


def _clausulazo_doc_id(c: Clausulazo) -> str:
    """Deterministic Firestore doc id for a clausulazo — content hash so
    re-running the scraper rewrites the same document instead of creating
    duplicates."""
    raw = "|".join(
        str(v)
        for v in (c.fecha, c.jugador, c.equipo_vendedor, c.equipo_comprador, c.precio)
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]


def _write_collection(collection: str, pairs: list[tuple[str, dict]]) -> None:
    """Make a derived collection hold exactly `pairs`.

    Writes first and deletes only the documents that are no longer in it, so a
    reader, an overlapping run or a crash half-way never finds it empty.
    """
    written = firestore.batch_write(collection, pairs)
    keep = {doc_id for doc_id, _ in pairs}
    stale = [d for d, _ in firestore.list_documents(collection) if d not in keep]
    for doc_id in stale:
        firestore.delete_document(collection, doc_id)
    logger.info(
        "Firestore collection rewritten.",
        extra={"collection": collection, "deleted": len(stale), "written": written},
    )


def _stored_clausulazos(season: str) -> dict[str, Clausulazo]:
    """Clausulazos already in Firestore for the season, by doc id."""
    return {
        doc_id: Clausulazo.from_firestore(doc_id, data)
        for doc_id, data in firestore.list_documents(f"clausulazos/{season}/transfers")
    }


def _stored_anulaciones(season: str) -> dict[str, Anulacion]:
    return {
        doc_id: Anulacion.from_firestore(doc_id, data)
        for doc_id, data in firestore.list_documents(
            f"clausulazos/{season}/anulaciones"
        )
    }


def _anulacion_doc_id(a: Anulacion) -> str:
    raw = f"{a.fecha}|{a.jugador}|{a.de}|{a.a}|{a.precio}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]


def _same_move(stored: Clausulazo, fetched: Clausulazo) -> bool:
    """Same price, and the feed's date no earlier and no further on than Biwenger
    re-dates an entry it folds later clausulazos into."""
    elapsed = (_clausulazo_time(fetched) - _clausulazo_time(stored)).total_seconds()
    return stored.precio == fetched.precio and 0 <= elapsed <= BOARD_FOLD_WINDOW_SECONDS


# What tells two clausulazos of one price and burst apart, most certain first.
# The last pairs on price and date alone: names change when a team renames
# itself or a player leaves the catalogue.
_IDENTITIES: tuple[Callable[[Clausulazo], tuple], ...] = (
    lambda c: (c.jugador, c.equipo_vendedor, c.equipo_comprador),
    lambda c: (c.jugador, c.equipo_comprador),
    lambda c: (c.jugador,),
    lambda c: (c.equipo_vendedor, c.equipo_comprador),
    lambda c: (),
)


def _unmatched(
    stored: list[Clausulazo], fetched: list[Clausulazo]
) -> tuple[list[Clausulazo], list[Clausulazo]]:
    """`(new, missing)`: the fetched clausulazos no stored one accounts for, and
    the stored ones the feed no longer returns. Each accounts for one other."""
    new, missing = list(fetched), list(stored)
    for identity in _IDENTITIES:
        left = []
        for f in new:
            match = next(
                (
                    i
                    for i, s in enumerate(missing)
                    if identity(s) == identity(f) and _same_move(s, f)
                ),
                None,
            )
            if match is None:
                left.append(f)
            else:
                del missing[match]
        new = left
    return new, missing


def _owners(
    biwenger: BiwengerClient, cfg, players_map: dict
) -> dict[str, tuple[str, dict]]:
    """Each owned player's name → its team and that team's `owner` record; empty,
    with a WARNING, when a squad cannot be read."""
    owners: dict[str, tuple[str, dict]] = {}
    try:
        users = biwenger.get_league_users(cfg.LEAGUE_USERS_URL, frozenset())
        for user_id, team in users.items():
            for p in biwenger.get_manager_squad(cfg.MANAGER_SQUAD_URL, user_id):
                name = players_map.get(p.get("id"), {}).get("name")
                if name:
                    owners[name] = (team, p.get("owner") or {})
    except (requests.RequestException, BiwengerError):
        logger.warning(
            "Squads unread; new clausulazos stored without their own second.",
            exc_info=True,
        )
        return {}
    return owners


def _write_clausulazos_and_tabla(biwenger: BiwengerClient, cfg) -> _Tally:
    """Store the feed's new clausulazos and rebuild the justice table from all of them.

    Never deletes or rewrites a stored clausulazo: Biwenger drops old entries
    from its feed, and a stored one may carry a manual fix. A fetched one is
    already stored when a stored one accounts for it (`_unmatched`); one older than
    the season is ignored. The tally's `missing` counts stored clausulazos the
    feed no longer returns.
    """
    logger.info("Processing clausulazos...")
    players_map = biwenger.get_all_players_data_map(cfg.ALL_PLAYERS_DATA_URL)
    raw = biwenger.get_all_clausulazos(cfg.CLAUSULAZOS_URL)
    season = cfg.TEMPORADA_ACTUAL
    floor = season_floor(season)
    fetched = [
        c for c in parse_clausulazos(raw, players_map) if _clausulazo_time(c) >= floor
    ]

    stored = list(_stored_clausulazos(season).values())
    new, missing = _unmatched(stored, fetched)
    if new:
        new = exact_instants(new, _owners(biwenger, cfg, players_map))
    missing_count = len(missing)
    logger.info(
        "Clausulazos processed.",
        extra={"fetched": len(fetched), "new": len(new), "stored": len(stored)},
    )
    if missing_count:
        logger.warning(
            "Stored clausulazos missing from Biwenger's feed; kept in Firestore.",
            extra={"missing": missing_count, "temporada": season},
        )

    firestore.batch_write(
        f"clausulazos/{season}/transfers",
        [(_clausulazo_doc_id(c), c.to_firestore()) for c in new],
    )
    # An admin transfer that sends a clausulazo's player back to its seller
    # undid it. Stored beside the clausulazos, append-only too, and only when
    # it does undo one; the clausulazo itself is never touched.
    anulaciones = parse_anulaciones(
        biwenger.get_all_clausulazos(cfg.ADMIN_TRANSFERS_URL), players_map
    )
    known = _stored_anulaciones(season)
    every = stored + new
    undoing = [
        a
        for a in anulaciones
        if _anulacion_doc_id(a) not in known
        and any(c.anulado for c in mark_cancelled(every, [a]))
    ]
    if undoing:
        firestore.batch_write(
            f"clausulazos/{season}/anulaciones",
            [(_anulacion_doc_id(a), a.to_firestore()) for a in undoing],
        )
    marked = mark_cancelled(every, list(known.values()) + undoing)
    cancelled = sum(1 for c in marked if c.anulado)
    tabla_justicia = build_tabla_justicia([c for c in marked if not c.anulado])
    _write_collection(
        f"tabla_justicia/{season}/teams",
        [(e.doc_id, e.to_firestore()) for e in tabla_justicia if e.equipo],
    )
    logger.info("Clausulazos and tabla_justicia written to Firestore.")
    week_ago = datetime.now(MADRID_TZ).date() - timedelta(days=7)
    week = tuple(c for c in find_cascades(marked) if c.day >= week_ago)
    return _Tally(len(new), len(stored) + len(new), missing_count, cancelled, week)


def _stored_ids(collection_path: str) -> set[str]:
    """Doc ids in a collection, read without their contents."""
    collection = firestore.get_client().collection(collection_path)
    return {snap.id for snap in collection.select([]).stream()}


def _season_money_entries(entries: list[dict], floor: datetime) -> list[dict]:
    """The money entries from the latest `seasonStarted` on, never before `floor`.

    The read stops after the page holding that entry, so older ones can ride
    along; between the rollover and Biwenger opening the season, that entry
    is last season's, and `floor` keeps it out. Without any `seasonStarted`,
    everything from `floor` on is kept, with a WARNING. A type outside
    `MONEY_ENTRY_TYPES` whose content carries an `amount` counts as money too:
    `/saldos` flags such a type, and the archive must still hold it.
    """
    starts = [e.get("date", 0) for e in entries if e.get("type") == _SEASON_START]
    if not starts:
        logger.warning(
            "Board read has no seasonStarted; archiving every money entry read.",
            extra={"entries": len(entries)},
        )
    since = max([floor.timestamp(), *starts])
    return [e for e in entries if moves_money(e) and e.get("date", 0) >= since]


def _archive_board(biwenger: BiwengerClient, cfg) -> _Tally:
    """Store the season's board money entries not archived yet.

    Append-only: an archived entry is never rewritten or deleted. Each doc
    holds the raw entry as JSON, so any derivation can be re-run on it.
    """
    entries = biwenger.get_all_board_messages(
        cfg.LEAGUE_BOARD_ALL_URL, until_type=_SEASON_START
    )
    collection = f"board_archive/{cfg.TEMPORADA_ACTUAL}/entries"
    archived = _stored_ids(collection)
    season = _season_money_entries(entries, season_floor(cfg.TEMPORADA_ACTUAL))
    new = new_entries(season, archived, since=0, now=time.time())
    logger.info(
        "Board archived.",
        extra={"read": len(entries), "archived": len(archived), "new": len(new)},
    )
    if new:
        firestore.batch_write(
            collection,
            [(key, document(e)) for key, e in new.items()],
        )
    return _Tally(len(new), len(archived) + len(new))


def _plural(n: int, word: str) -> str:
    return word if n == 1 else f"{word}s"


def _news(n: int, word: str) -> str:
    return f"<b>+{n}</b> {_plural(n, word)}" if n else "sin nuevos"


_WEEKDAYS = ("lun", "mar", "mié", "jue", "vie", "sáb", "dom")


def _cascade_line(c: Cascade) -> str:
    """One cascade day for the summary; league names escaped for Telegram's HTML."""
    starters = " y ".join(
        f"{escape(s.equipo_comprador)} ({escape(s.jugador)})" for s in c.starters
    )
    paid = f"{c.top_paid / 1_000_000:.1f}".replace(".", ",")
    return (
        f"💥 <b>Clausulazo Burst</b> · {_WEEKDAYS[c.day.weekday()]} "
        f"{c.day:%d/%m} · {c.count} clausulazos · empezó {starters} · "
        f"pagó más {escape(c.top_payer)} {paid} M"
    )


def _summary(
    season: str,
    elapsed: float,
    messages_new: int,
    clausulazos: _Tally,
    archive: _Tally,
) -> str:
    """The Telegram message of a successful run, in Spanish."""
    lines = [
        f"🧹 <b>Scraper OK</b> · {season} · {elapsed:.0f}s",
        "",
        f"💬 Comunicados · {_news(messages_new, 'nuevo')}",
        f"⚔️ Clausulazos · {_news(clausulazos.new, 'nuevo')} · "
        f"{clausulazos.total} en total"
        + (f" · {clausulazos.cancelled} anulados" if clausulazos.cancelled else ""),
        f"🗄️ Tablón · {_news(archive.new, 'archivado')} · {archive.total} en total",
    ]
    if clausulazos.cascades:
        lines.append("")
        lines += [_cascade_line(c) for c in clausulazos.cascades]
    if clausulazos.missing:
        lines += [
            "",
            f"⚠️ {clausulazos.missing} {_plural(clausulazos.missing, 'clausulazo')} "
            "que Biwenger ya no devuelve, a salvo en Firestore",
        ]
    return "\n".join(lines)


def _notify(text: str) -> None:
    """Send a Telegram message to the configured chat. No-op without creds."""
    if not (config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CHAT_ID):
        logger.warning("Telegram creds missing — skipping scraper notify.")
        return
    send_telegram_message(
        bot_token=config.TELEGRAM_BOT_TOKEN,
        chat_id=config.TELEGRAM_CHAT_ID,
        text=text,
    )


def main() -> None:
    """Pull board messages, write everything to Firestore, notify Telegram.

    Sends a Telegram message at the end (success or failure). On error
    re-raises so Cloud Run marks the execution as failed — silent
    failure used to leave dead executions looking green.
    """
    started_at = datetime.now(timezone.utc)
    new_count = 0

    try:
        season = config.TEMPORADA_ACTUAL
        logger.info("Scraper started.", extra={"temporada": season})

        email, password = _read_credentials(config)
        biwenger = BiwengerClient(
            email, password, config.LOGIN_URL, config.ACCOUNT_URL, config.LEAGUE_ID
        )

        board_messages = biwenger.get_all_board_messages(config.BOARD_MESSAGES_URL)
        logger.info("Board messages downloaded.", extra={"count": len(board_messages)})
        # include_non_playing: the cronista's messages must resolve an author
        # and count in participación, even though they never compete.
        user_map = biwenger.get_league_users(
            # Everyone: board-message authors and participación must still
            # count accounts that do not compete.
            config.LEAGUE_USERS_URL,
            frozenset(),
        )

        new_messages = _process_new_messages(
            board_messages, _existing_message_ids(season), user_map
        )
        new_count = len(new_messages)
        if new_messages:
            logger.info("New messages found.", extra={"count": new_count})
            all_messages = sort_messages(_existing_messages(season) + new_messages)
            participaciones = process_participation(all_messages, user_map)
            _write_collection(
                f"participacion/{season}/authors",
                [(p.doc_id, p.to_firestore()) for p in participaciones if p.autor],
            )
            # Last, and only the new ones: a run cut before this line finds
            # them new again, and a stored message is never touched.
            firestore.batch_write(
                f"comunicados/{season}/messages",
                [(m.id_hash, m.to_firestore()) for m in new_messages],
            )
        else:
            logger.info("No new messages found.")

        clausulazos = _write_clausulazos_and_tabla(biwenger, config)
        archive = _archive_board(biwenger, config)

    except Exception as exc:
        logger.exception("Unexpected error in scraper.")
        elapsed = (datetime.now(timezone.utc) - started_at).total_seconds()
        _notify(
            "❌ <b>Scraper falló</b>\n"
            f"<code>{escape(f'{type(exc).__name__}: {exc}')}</code>\n"
            f"⏱️ {elapsed:.0f}s · ver logs en Cloud Run"
        )
        raise  # let Cloud Run mark the execution as failed

    elapsed = (datetime.now(timezone.utc) - started_at).total_seconds()
    _notify(_summary(season, elapsed, new_count, clausulazos, archive))


if __name__ == "__main__":
    main()
