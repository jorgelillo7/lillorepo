from collections import defaultdict
from dataclasses import replace
from datetime import datetime

import unidecode

from core.constants import MADRID_TZ
from core.utils import get_logger
from packages.biwenger_tools.domain.models import (
    Anulacion,
    Clausulazo,
    JusticeEntry,
    LeagueMessage,
    Participation,
)
from packages.biwenger_tools.sdk.biwenger import BOARD_FOLD_WINDOW_SECONDS

logger = get_logger(__name__)


def categorize_title(title):
    """Classify a board message by its title prefix.

    The cronica rule is intentionally lenient: ``CRONICA`` alone,
    ``CRONICAS`` (plural, with or without suffix), or ``CRONICA <anything>``
    (``- X``, ``FINAL``, ``Jornada N``…) all count as cronica. The "space
    after" requirement avoids accidentally matching words that just start
    with the substring (``Cronicado…``).
    """
    if not title:
        return "comunicado"
    normalized_title = unidecode.unidecode(title.strip().upper())

    if (
        normalized_title == "CRONICA"
        or normalized_title.startswith("CRONICA ")
        or normalized_title.startswith("CRONICAS")
    ):
        return "cronica"
    if normalized_title.startswith("DATO -") or normalized_title.startswith("DATOS -"):
        return "dato"
    if normalized_title.startswith("CESION -"):
        return "cesion"
    return "comunicado"


def process_participation(messages: list, user_map: dict) -> list:
    """Aggregates message IDs per author per category. Returns list[Participation]."""
    by_author: dict[str, Participation] = {
        name: Participation(autor=name) for name in user_map.values()
    }

    for msg in messages:
        target = by_author.get(msg.autor)
        if not target or not msg.categoria or not msg.id_hash:
            continue
        bucket = {
            "comunicado": target.comunicados,
            "dato": target.datos,
            "cesion": target.cesiones,
            "cronica": target.cronicas,
        }.get(msg.categoria)
        if bucket is None:
            continue
        if msg.id_hash not in bucket:
            bucket.append(msg.id_hash)

    return list(by_author.values())


def sort_messages(messages: list) -> list:
    """Sorts LeagueMessage list by fecha descending (most recent first)."""

    def get_date(msg: LeagueMessage):
        try:
            return datetime.strptime(msg.fecha, "%d-%m-%Y %H:%M:%S")
        except (ValueError, TypeError):
            return datetime.min

    messages.sort(key=get_date, reverse=True)
    return messages


def _resolve_player_name(player_data, players_map: dict) -> str:
    """Returns the player name from the API payload, falling back to id-only.

    The 'player' field comes as either an inline dict (recent format) or an
    integer id (older format that needs lookup against the full players map).
    """
    if isinstance(player_data, dict):
        return player_data.get("name") or f"#{player_data.get('id', '?')}"
    if player_data is None:
        return "Desconocido"
    player_id = int(player_data)
    return players_map.get(player_id, {}).get("name") or f"#{player_id}"


def _parse_clause_item(
    item: dict, fecha: str, players_map: dict, segundos: int, orden: int
) -> Clausulazo:
    from_team = item.get("from") or {}
    to_team = item.get("to") or {}
    return Clausulazo(
        fecha=fecha,
        jugador=_resolve_player_name(item.get("player"), players_map),
        equipo_vendedor=from_team.get("name", "—"),
        equipo_comprador=to_team.get("name", "—"),
        precio=int(item.get("amount", 0)),
        segundos=segundos,
        orden=orden,
    )


def parse_clausulazos(raw_data: dict, players_map: dict) -> list:
    """Transform the raw API response into a list of `Clausulazo` models.

    Each entry can contain several clausulazos in its `content` field. A
    malformed entry is logged and skipped — the rest still get processed.
    """
    entries = raw_data.get("data", [])
    if isinstance(entries, dict):
        entries = list(entries.values())

    clausulazos: list[Clausulazo] = []

    for entry in entries:
        content = entry.get("content") or []
        clause_items = [
            (orden, c) for orden, c in enumerate(content) if c.get("type") == "clause"
        ]
        if not clause_items:
            continue

        try:
            timestamp = entry.get("date", 0)
            fecha = datetime.fromtimestamp(timestamp, tz=MADRID_TZ).strftime(
                "%d-%m-%Y %H:%M"
            )
            for orden, item in clause_items:
                clausulazos.append(
                    _parse_clause_item(item, fecha, players_map, timestamp, orden)
                )
        except (KeyError, ValueError, TypeError):
            logger.warning(
                "Error parsing clausulazo entry.",
                extra={"entry_date": entry.get("date")},
                exc_info=True,
            )

    return clausulazos


def exact_instants(
    clausulazos: list[Clausulazo], owners: dict[str, tuple[str, dict]]
) -> list[Clausulazo]:
    """The clausulazos with `instante` set from their player's ownership.

    `owners` maps a player's name to its current team and that team's `owner`
    record (`date`, `price`). The ownership is the clausulazo's only when the
    buyer still owns the player at the clause's price, since a moment within the
    fold window before the board entry's second, and when it is the player's
    last clausulazo in the entry. An entry whose found seconds do not grow with
    its order keeps none of them. Any other clausulazo is returned unchanged.
    """
    found: dict[int, int] = {}
    last_in_entry: dict[tuple, int] = {}
    for i, c in enumerate(clausulazos):
        if c.segundos is not None:
            last_in_entry[(c.segundos, c.jugador)] = i
    for i, c in enumerate(clausulazos):
        team, owner = owners.get(c.jugador, ("", {}))
        when = owner.get("date")
        if (
            c.segundos is not None
            and last_in_entry.get((c.segundos, c.jugador)) == i
            and team == c.equipo_comprador
            and owner.get("price") == c.precio
            and isinstance(when, int)
            and 0 <= c.segundos - when <= BOARD_FOLD_WINDOW_SECONDS
        ):
            found[i] = when
    entries: dict[int, list[int]] = defaultdict(list)
    for i in sorted(found, key=lambda i: clausulazos[i].orden or 0):
        entries[clausulazos[i].segundos or 0].append(i)
    for members in entries.values():
        seconds = [found[i] for i in members]
        if seconds != sorted(seconds):
            for i in members:
                del found[i]
    return [
        replace(c, instante=found[i]) if i in found else c
        for i, c in enumerate(clausulazos)
    ]


def parse_anulaciones(raw_data: dict, players_map: dict) -> list:
    """Admin transfers between two managers, as `Anulacion`s.

    A draft transfer carries no `from` and is skipped: only a move from one
    manager to another can undo a clausulazo. Whether it does is decided
    against the clausulazos
    (`packages.biwenger_tools.domain.models.mark_cancelled`), not here.
    """
    entries = raw_data.get("data", [])
    if isinstance(entries, dict):
        entries = list(entries.values())
    out: list[Anulacion] = []
    for entry in entries:
        if entry.get("type") != "adminTransfer":
            continue
        fecha = datetime.fromtimestamp(entry.get("date", 0), tz=MADRID_TZ).strftime(
            "%d-%m-%Y %H:%M"
        )
        for item in entry.get("content") or []:
            source, target = item.get("from") or {}, item.get("to") or {}
            if not source.get("name") or not target.get("name"):
                continue
            out.append(
                Anulacion(
                    fecha=fecha,
                    jugador=_resolve_player_name(item.get("player"), players_map),
                    de=source["name"],
                    a=target["name"],
                    precio=int(item.get("amount") or 0),
                    motivo=item.get("reason") or "",
                )
            )
    return out


def build_tabla_justicia(clausulazos: list) -> list:
    """Build the per-team summary of clausulazos given and received.

    Returns list[JusticeEntry] sorted by total_hechos descending.
    """
    ataques_hechos: dict = defaultdict(lambda: defaultdict(int))
    ataques_recibidos: dict = defaultdict(lambda: defaultdict(int))
    equipos: set = set()

    for c in clausulazos:
        comprador = c.equipo_comprador
        vendedor = c.equipo_vendedor
        if comprador and comprador != "—" and vendedor and vendedor != "—":
            ataques_hechos[comprador][vendedor] += 1
            ataques_recibidos[vendedor][comprador] += 1
            equipos.add(comprador)
            equipos.add(vendedor)

    tabla: list[JusticeEntry] = []
    for equipo in equipos:
        hechos = ataques_hechos.get(equipo, {})
        recibidos = ataques_recibidos.get(equipo, {})
        hechos_sorted = sorted(hechos.items(), key=lambda x: x[1], reverse=True)
        recibidos_sorted = sorted(recibidos.items(), key=lambda x: x[1], reverse=True)
        tabla.append(
            JusticeEntry(
                equipo=equipo,
                total_hechos=sum(hechos.values()),
                total_recibidos=sum(recibidos.values()),
                punto_de_mira=hechos_sorted[0][0] if hechos_sorted else "—",
                mayor_agresor=recibidos_sorted[0][0] if recibidos_sorted else "—",
                hechos=[list(t) for t in hechos_sorted],
                recibidos=[list(t) for t in recibidos_sorted],
            )
        )

    tabla.sort(key=lambda x: x.total_hechos, reverse=True)
    return tabla
