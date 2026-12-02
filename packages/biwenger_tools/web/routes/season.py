"""Season-scoped routes: comunicados, prensa, participacion, mercado and
competiciones.

Data flow:
- Content (comunicados/datos/cronicas/clausulazos/participacion/tabla)
  comes from Firestore via `repository.*`. Filtering, ordering, and
  pagination all happen server-side — see the inline queries there.
- The competitions page (Liga H2H, copas, trofeos) comes from Google
  Sheets — hand-edited by the league, not part of the Firestore data set.
  One cached read per season covers every tab.
"""

import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict

import requests
from flask import (
    Blueprint,
    abort,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)
from flask.typing import ResponseReturnValue

from core.sdk.gcp import get_workbook
from core.utils import get_logger
from packages.biwenger_tools.cascades import board_order, find_cascades
from packages.biwenger_tools.web import (
    competiciones as competiciones_logic,
)
from packages.biwenger_tools.web import (
    config,
    repository,
    services,
)
from packages.biwenger_tools.web import (
    h2h as h2h_logic,
)
from packages.biwenger_tools.web.sanitize import safe_html, to_text

logger = get_logger(__name__)
bp = Blueprint("season", __name__)

_SEASON_RE = re.compile(r"^\d{2}-\d{2}$")


@bp.url_value_preprocessor
def only_real_seasons(endpoint: str | None, values: dict | None) -> None:
    """404 for a first path segment that is not a season, before any read:
    `/<season>/` matches any word."""
    if values and "season" in values and not _SEASON_RE.match(values["season"]):
        abort(404)


def _sanitize_contenido(messages: list) -> list:
    """Pre-render `contenido` as HTML-escaped Markup with <br> for newlines.

    Templates either render it via the `safe_html` Jinja filter or ship it
    to JS via `tojson` for `innerHTML`; doing the sanitization on read makes
    both paths XSS-safe regardless of what Biwenger writes upstream.
    """
    for m in messages:
        m.contenido = str(safe_html(m.contenido))
    return messages


# --- Content routes (Firestore) ------------------------------------------


@bp.route("/<season>/")
def comunicados(season: str) -> str:
    """Display paginated announcements for a given season — newest first.

    Pages move by cursor (`after` / `before` a message id), so any page costs
    1 count + 1 cursor + the page size in reads. `page` only labels it; without
    a cursor, or when the cursor message is gone, it is the first page.
    """
    error = None
    paginated_messages: list = []
    page = 1
    total_pages = 1
    newer_url = older_url = None
    try:
        after = request.args.get("after") or None
        before = None if after else (request.args.get("before") or None)
        if after or before:
            page = max(1, request.args.get("page", 1, type=int))
        total = repository.count_messages_by_category(season, "comunicado")
        total_pages = max(
            1,
            (total + config.MESSAGES_PER_PAGE - 1) // config.MESSAGES_PER_PAGE,
        )
        messages = repository.get_messages_page(
            season,
            "comunicado",
            limit=config.MESSAGES_PER_PAGE,
            after=after,
            before=before,
        )
        if messages is None:
            page = 1
            messages = repository.get_messages_page(
                season,
                "comunicado",
                limit=config.MESSAGES_PER_PAGE,
                after=None,
                before=None,
            )
        page = min(page, total_pages)
        if messages and page < total_pages:
            older_url = url_for(
                "season.comunicados",
                season=season,
                page=page + 1,
                after=messages[-1].id_hash,
            )
        if messages and page > 1:
            newer_url = (
                url_for("season.comunicados", season=season)
                if page == 2
                else url_for(
                    "season.comunicados",
                    season=season,
                    page=page - 1,
                    before=messages[0].id_hash,
                )
            )
        paginated_messages = _sanitize_contenido(messages or [])
    except Exception:
        error = f"Ocurrió un error al cargar los comunicados de la temporada {season}."
        logger.exception(
            "Error loading comunicados from Firestore.", extra={"season": season}
        )
    return render_template(
        "index.html",
        messages=paginated_messages,
        # The in-page search box loads the full list on demand from
        # `/<season>/comunicados/search-data` — keeps the page cheap and
        # only pays the read cost if the user actually searches.
        all_comunicados=[],
        error=error,
        active_page="comunicados",
        current_page=page,
        total_pages=total_pages,
        newer_url=newer_url,
        older_url=older_url,
    )


@bp.route("/<season>/comunicados/search-data")
def comunicados_search_data(season: str) -> ResponseReturnValue:
    """JSON list of all comunicados for the season — used by the search box.

    The comunicados page renders only the current page (server-side
    pagination), so the in-page search needs the rest on demand. The
    template fetches this endpoint the first time the user focuses the
    search input, caches the response, and filters client-side from then
    on. One full-category read per session, only if someone actually
    searches. `contenido` ships as plain text (~50% smaller payload than
    the sanitized HTML; the search card renders with `whitespace-pre-wrap`
    to keep the line breaks visible).
    """
    try:
        msgs = repository.get_messages_by_category(g.season, "comunicado")
        return jsonify(
            [
                {
                    "id_hash": m.id_hash,
                    "titulo": m.titulo,
                    "autor": m.autor,
                    "fecha": m.fecha,
                    "categoria": m.categoria,
                    "contenido": to_text(m.contenido),
                }
                for m in msgs
            ]
        )
    except Exception:
        logger.exception(
            "Error loading comunicados search-data from Firestore.",
            extra={"season": g.season},
        )
        return jsonify([]), 500


# Front pages change a handful of times a season; the manifest is small and
# public. Cached like the calendar feed so a burst of visits costs one fetch.
_PORTADAS_CACHE_TTL_SECONDS = 600
_portadas_cache: dict[str, tuple[float, list]] = {}


def _fetch_portadas(season: str) -> list:
    """Front pages for a season, newest first. Never raises.

    Reads `periodico/{season}/index.json` from the public bucket — no
    credentials, no listing permission, and no deploy when a new edition is
    published. A missing or malformed manifest means the section simply does
    not render: a league that has not published any is the normal case, and
    is indistinguishable here from one whose manifest is briefly unreachable.
    """
    cached = _portadas_cache.get(season)
    if cached and time.monotonic() - cached[0] < _PORTADAS_CACHE_TTL_SECONDS:
        return cached[1]

    base = f"https://storage.googleapis.com/{config.PERIODICO_BUCKET}/periodico"
    try:
        response = requests.get(f"{base}/{season}/index.json", timeout=5)
        response.raise_for_status()
        entries = response.json()
        portadas = [
            {
                "fecha": e["fecha"],
                "titulo": e.get("titulo", ""),
                "url": f"{base}/{season}/{e['fecha']}.jpg",
            }
            for e in entries
            if e.get("fecha")
        ]
        portadas.sort(key=lambda e: e["fecha"], reverse=True)
    except Exception:
        logger.info("No front pages for this season.", extra={"season": season})
        return []

    _portadas_cache[season] = (time.monotonic(), portadas)
    return portadas


@bp.route("/<season>/prensa")
def prensa(season: str) -> str:
    """Display datos curiosos + crónicas.

    One Firestore query per content type — no full-collection scan.

    Clausulazos and the tabla de justicia used to be read here too and handed
    to a template that renders neither: they live on `/mercado`. Two reads per
    visit went straight to the bin, with an error branch that could never
    surface anything.
    """
    error = None
    datos_curiosos: list = []
    cronicas: list = []
    try:
        datos_curiosos = _sanitize_contenido(
            repository.get_messages_by_category(season, "dato")
        )
        cronicas = _sanitize_contenido(
            repository.get_messages_by_category(season, "cronica")
        )
    except Exception:
        error = f"Ocurrió un error al cargar los datos de la temporada {season}."
        logger.exception(
            "Error loading prensa from Firestore.", extra={"season": season}
        )
    return render_template(
        "prensa.html",
        datos=datos_curiosos,
        cronicas=cronicas,
        portadas=_fetch_portadas(season),
        error=error,
        active_page="prensa",
    )


@bp.route("/<season>/salseo")
def salseo(season: str) -> ResponseReturnValue:
    """The section's old name, kept because links to it are already out and
    installed apps may open on it. The query (`?tab=datos`) travels along."""
    target = url_for("season.prensa", season=season)
    query = request.query_string.decode()
    return redirect(f"{target}?{query}" if query else target, code=301)


@bp.route("/<season>/participacion")
def participacion(season: str) -> str:
    """Display participation statistics for a given season.

    Repo returns authors already ordered by `total` DESC (Firestore
    `order_by` on the stored derived field).
    """
    error = None
    stats: list = []
    try:
        stats = [
            {
                "autor": p.autor,
                "comunicados": len(p.comunicados),
                "datos": len(p.datos),
                "cesiones": len(p.cesiones),
                "cronicas": len(p.cronicas),
                "total": p.total,
            }
            for p in repository.get_participaciones(season)
        ]
    except Exception:
        error = (
            f"Ocurrió un error al calcular las estadísticas de la temporada {season}."
        )
        logger.exception(
            "Error loading participacion from Firestore.", extra={"season": season}
        )
    return render_template(
        "participacion.html",
        stats=stats,
        error=error,
        active_page="participacion",
    )


@bp.route("/<season>/mercado")
def mercado(season: str) -> str:
    """Display transfers and justice table for a given season.

    Repo returns clausulazos ordered by `fecha` DESC and tabla_justicia
    by `total_hechos` DESC.
    """
    clausulazos: list = []
    tabla_justicia: list = []
    error = None
    try:
        clausulazos = sorted(
            repository.get_clausulazos(season), key=board_order, reverse=True
        )
        tabla_justicia = [asdict(e) for e in repository.get_tabla_justicia(season)]
    except Exception:
        error = (
            "Ocurrió un error al cargar los datos del mercado"
            f" de la temporada {season}."
        )
        logger.exception(
            "Error loading mercado from Firestore.", extra={"season": season}
        )

    clausulazos_summary = None
    valid = [c for c in clausulazos if not c.anulado]
    if valid:
        clausulazos_summary = {
            "total": len(valid),
            "total_eur": sum(c.precio for c in valid),
            "max_clausulazo": max(valid, key=lambda c: c.precio),
            "ultimo": valid[0],
        }

    return render_template(
        "mercado.html",
        clausulazos=clausulazos,
        clausulazos_summary=clausulazos_summary,
        cascadas=find_cascades(clausulazos),
        tabla_justicia=tabla_justicia,
        error=error,
        active_page="mercado",
    )


# --- Competiciones (Google Sheets) ---------------------------------------


@bp.route("/<season>/competiciones")
def competiciones(season: str) -> str:
    """Every competition the season played: Liga H2H, copas, trofeos."""
    return _render_competiciones(season, tab="h2h")


@bp.route("/<season>/h2h")
def h2h(season: str) -> str:
    """Deep link straight to the Liga H2H tab.

    H2H lives as a tab rather than its own nav entry: the bar is already at
    eight links and this site is read on a phone.
    """
    return _render_competiciones(season, tab="h2h")


@bp.route("/<season>/lloros-awards")
def lloros_awards(season: str) -> ResponseReturnValue:
    """The page's old address, kept because links to it are already out."""
    return redirect(url_for("season.competiciones", season=season), code=301)


def _render_competiciones(season: str, tab: str) -> str:
    """Render the competitions page.

    Everything is server-rendered from a single cached read, so switching tabs
    is a class toggle and costs no request at all. Lazy-loading each tab would
    have meant one Sheets call per tab per visitor and a spinner on every first
    click; one workbook read covers them all and is shared by everyone inside
    the TTL.
    """
    data = _load_competiciones(season)

    tabs: list[dict] = []
    if data["rounds"]:
        tabs.append({"key": "h2h", "label": "Liga H2H"})
    tabs += [{"key": c.key, "label": c.label} for c in data["competitions"]]

    keys = [t["key"] for t in tabs]
    if tab not in keys:
        tab = keys[0] if keys else ""

    return render_template(
        "competiciones.html",
        error=data["error"],
        active_page="competiciones",
        tabs=tabs,
        active_tab=tab,
        h2h_rounds=data["rounds"],
        h2h_standings=data["standings"],
        h2h_champion=data.get("champion"),
        competitions=data["competitions"],
        issues=data["issues"],
    )


# The organiser reloads to check the score he just typed, so a read is fresh
# for minutes rather than the half-hour the calendar feed gets. Past that the
# page still answers at once with the last read and refreshes it behind the
# response: a Sheets read takes about three seconds, and most visits arrive
# after the window.
_competiciones_cache: dict[str, tuple[float, dict]] = {}
_refreshing: set[str] = set()
_refresh_failed: set[str] = set()
_refresh_lock = threading.Lock()


def invalidate_competiciones_cache() -> None:
    """Drop every cached read. Called by the admin panel."""
    with _refresh_lock:
        _competiciones_cache.clear()
        _refresh_failed.clear()


def _empty(error: str | None = None) -> dict:
    return {
        "rounds": [],
        "standings": [],
        "competitions": [],
        "issues": [],
        "error": error,
    }


def _load_competiciones(season: str) -> dict:
    """Every competition of a season, from a cached read of its workbooks.

    A season with no workbook configured is not an error — it simply has
    nothing to show.

    Within `COMPETICIONES_CACHE_TTL_SECONDS` the cached read is served as is.
    Past it, the cached read is still served at once and a background thread
    reads the workbooks again; only a season never read waits for Sheets.

    When a read fails, the **last successful one is served** with a banner
    saying the figures may be behind. Falling back to a freshly built calendar
    instead would invent an H2H tab for a season that never played the
    competition, and would show the current roster's fixtures on a past
    season. Stale-but-real beats fresh-but-wrong; with nothing cached the page
    says so rather than guessing.
    """
    sheet_ids = config.COMPETICIONES_SHEETS.get(season) or []
    if not sheet_ids:
        return _empty()

    cached = _competiciones_cache.get(season)
    if cached:
        if time.monotonic() - cached[0] >= config.COMPETICIONES_CACHE_TTL_SECONDS:
            _refresh_in_background(season, sheet_ids)
        if season in _refresh_failed:
            return cached[1] | {
                "error": (
                    "No se han podido actualizar los datos; "
                    "lo que ves puede estar desfasado."
                )
            }
        return cached[1]

    try:
        data = _read_competiciones(sheet_ids)
    except Exception:
        logger.exception("Error reading competitions.", extra={"season": season})
        return _empty("No se pueden leer los datos ahora mismo.")
    _competiciones_cache[season] = (time.monotonic(), data)
    return data


def _refresh_in_background(season: str, sheet_ids: list[str]) -> None:
    """Start one refresh of `season` unless one is already running."""
    with _refresh_lock:
        if season in _refreshing:
            return
        _refreshing.add(season)

    def run() -> None:
        try:
            data = _read_competiciones(sheet_ids)
        except Exception:
            logger.exception("Error refreshing competitions.", extra={"season": season})
            with _refresh_lock:
                _refresh_failed.add(season)
        else:
            with _refresh_lock:
                _competiciones_cache[season] = (time.monotonic(), data)
                _refresh_failed.discard(season)
        finally:
            with _refresh_lock:
                _refreshing.discard(season)

    threading.Thread(target=run, name=f"competiciones-{season}", daemon=True).start()


def _read_workbook(sheet_id: str):
    client = services.sheets_client()
    if client is None:
        raise RuntimeError("Sheets client not initialised")
    return get_workbook(client, sheet_id)


def _read_competiciones(sheet_ids: list[str]) -> dict:
    """Read every workbook in parallel and build the page data; raises on failure."""
    with ThreadPoolExecutor(max_workers=len(sheet_ids)) as pool:
        workbooks = list(pool.map(_read_workbook, sheet_ids))

    h2h_rows, competitions, skipped = competiciones_logic.read_workbooks(workbooks)

    rounds: list = []
    standings: list = []
    issues = list(skipped)
    if h2h_rows:
        matches, parse_issues = h2h_logic.parse_rows(h2h_rows)
        rounds, build_issues = h2h_logic.build_rounds(matches)
        standings = h2h_logic.standings(rounds)
        issues += parse_issues + build_issues

    return {
        "rounds": rounds,
        "standings": standings,
        # None until the last duel is in, and None again if the top is a tie
        # art. 3.4 cannot break here. The page shows nothing rather than
        # crowning a leader.
        "champion": h2h_logic.champion(rounds),
        "competitions": competitions,
        "issues": issues,
        "error": None,
    }
