#!/usr/bin/env python3
"""Run the Biwenger web on invented data: no Firestore, no Sheets, no network.

    bazel build //packages/biwenger_tools/web:tailwind
    python3 scripts/biwenger_web_fixture.py [--port 8765]

For looking at the site, taking the README screenshots
(`scripts/biwenger_web_shots.py`) and reviewing a design change without league
data on screen. Every manager, team, player and figure is made up, and the
calendar and the rulebook's fixtures are renamed to match. Season 26-27 is
full, 24-25 is empty (the empty states) and 25-26 fails (the error states);
the admin password is `fixture`.

Needs the web's own dependencies in the Python that runs it (Flask, bleach,
icalendar, python-dateutil, python-dotenv, google-cloud-firestore), outside the
lock on purpose: `pip3 install` them into a virtualenv.
"""

import argparse
import os
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import MagicMock

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
os.chdir(tempfile.gettempdir())  # so no .env of a checkout is picked up

os.environ.update(
    SECRET_KEY="fixture-secret",
    ADMIN_PASSWORD="fixture",
    SESSION_COOKIE_SECURE="false",
    COMPETICIONES_SHEET_IDS_26_27="fixture-workbook",
    GIT_COMMIT="a1b2c3d",
    DEPLOY_TIME="2026-12-02 10:00",
    TEMPORADA_ACTUAL="26-27",
)

import packages.biwenger_tools.constants as league  # noqa: E402

# Invented presidents everywhere the code would print the league's own.
_REAL = list(
    dict.fromkeys(
        n for r in league.H2H_ROUNDS for k in ("p1", "p2", "p3") for n in r[k]
    )
)
_FAKE = ["Ana", "Bruno", "Carla", "Darío", "Elena", "Fede", "Gema"]
_MAP = dict(zip(_REAL, _FAKE))
league.H2H_ROUNDS = tuple(
    {
        k: (tuple(_MAP[n] for n in v) if isinstance(v, tuple) else _MAP.get(v, v))
        for k, v in r.items()
    }
    for r in league.H2H_ROUNDS
)
league.DRAFT_ORDER_NAMES = tuple(_FAKE)
league.LEAGUE_MEMBERS = {i + 1: n for i, n in enumerate(_FAKE)}
league.NON_PLAYING_MEMBER_IDS = frozenset()
league.H2H_NAME_ALIASES = {}

import core.sdk.firestore as fs  # noqa: E402
import core.sdk.gcp as gcp  # noqa: E402


def _no_backend(*_a, **_k):
    raise RuntimeError("fixture server: no backend")


fs.get_client = _no_backend
gcp.get_google_service = lambda *a, **k: MagicMock()

from flask import request, send_file  # noqa: E402

from packages.biwenger_tools.constants import H2H_ROUNDS  # noqa: E402
from packages.biwenger_tools.domain.models import (  # noqa: E402
    Clausulazo,
    JusticeEntry,
    LeagueMessage,
    Palmares,
    Participation,
    SeasonStanding,
)
from packages.biwenger_tools.web import repository  # noqa: E402
from packages.biwenger_tools.web.app import app  # noqa: E402
from packages.biwenger_tools.web.routes import main as main_routes  # noqa: E402
from packages.biwenger_tools.web.routes import season as season_routes  # noqa: E402

MANAGERS = ["Ana", "Bruno", "Carla", "Darío", "Elena", "Fede", "Gema"]
TEAMS = [
    "Atlético Sofá",
    "Real Madrugón",
    "Los Postes FC",
    "Deportivo Táper",
    "Sporting de Mesa",
    "Rayo Verbena",
    "Unión Chiringuito",
]
PLAYERS = [
    "Arriaga", "Belmonte", "Cisneros", "Duarte", "Echeverría", "Ferrán", "Gallardo",
    "Herrero", "Ibarra", "Jurado", "Lozano", "Manzano", "Navas", "Olmedo",
    "Pizarro", "Quiroga", "Robledo", "Salcedo", "Tejero", "Urrutia",
]  # fmt: skip

LOREM = [
    "<p>Queda convocada la <strong>asamblea de presidentes</strong> para el próximo"
    " jueves. Orden del día: reparto de premios, calendario de copas y ruegos y"
    " preguntas. La asistencia es obligatoria salvo causa de fuerza mayor.</p>"
    "<ul><li>Hora: 21:30, después del partido.</li><li>Lugar: el bar de siempre.</li>"
    "<li>Quien llegue tarde paga la primera ronda.</li></ul>",
    "<p>Se recuerda que el mercado cierra el viernes a las 20:00. Las cláusulas"
    " pagadas después de esa hora no cuentan para la jornada.</p><p>El comité"
    " revisará cualquier reclamación presentada antes del domingo.</p>",
    "<p>Tras la revisión del VAR, el comité confirma el resultado de la jornada."
    " No ha lugar a la reclamación presentada.</p>",
    "<p>Se abre el plazo para proponer cambios al reglamento de la próxima"
    " temporada. Cada presidente puede presentar hasta <em>dos</em> propuestas,"
    " que se votarán en la cena de final de temporada.</p><p>Las propuestas se"
    " envían por el grupo, con el texto exacto del artículo que cambian.</p>",
]
TITLES = [
    "Convocatoria de la asamblea de presidentes",
    "Cierre de mercado de la jornada 15",
    "Resolución del comité sobre la jornada 14",
    "Propuestas de cambio del reglamento",
    "Sorteo de la Copa Santa Claus",
    "Aviso: jornada intersemanal",
    "Sanción por alineación indebida",
    "Calendario de las copas de invierno",
    "Fecha de la cena de Navidad",
    "Recordatorio de pago de multas",
    "Normas del mercado de invierno",
    "Bienvenida a la temporada",
]


def _messages(categoria: str, n: int) -> list[LeagueMessage]:
    out = []
    for i in range(n):
        day = date(2026, 12, 1) - timedelta(
            days=4 * i + (1 if categoria == "dato" else 0)
        )
        title = (
            TITLES[i % len(TITLES)]
            if categoria == "comunicado"
            else f"{'Dato curioso' if categoria == 'dato' else 'Crónica'} de la jornada {15 - i}"
        )
        out.append(
            LeagueMessage(
                id_hash=f"{categoria}-{i}",
                fecha=day.strftime("%d-%m-%Y") + " 18:30:00",
                autor=MANAGERS[i % len(MANAGERS)],
                titulo=title,
                contenido=LOREM[i % len(LOREM)],
                categoria=categoria,
            )
        )
    return out


COMUNICADOS = _messages("comunicado", 16)


def _guard(season: str) -> bool:
    """True when the season has data; raises for the failing one."""
    if season == "25-26":
        raise RuntimeError("fixture failure")
    return season == "26-27"


def get_messages_by_category(season, categoria):
    if not _guard(season):
        return []
    return COMUNICADOS if categoria == "comunicado" else _messages(categoria, 5)


def get_messages_page(season, categoria, limit, after=None, before=None):
    if not _guard(season):
        return []
    ids = [m.id_hash for m in COMUNICADOS]
    if after:
        start = ids.index(after) + 1
    elif before:
        start = max(0, ids.index(before) - limit)
    else:
        start = 0
    return COMUNICADOS[start : start + limit]


def count_messages_by_category(season, categoria):
    return len(COMUNICADOS) if _guard(season) else 0


def get_participaciones(season):
    if not _guard(season):
        return []
    counts = [
        (9, 4, 6, 3),
        (7, 5, 2, 4),
        (5, 3, 4, 1),
        (4, 2, 3, 2),
        (2, 4, 1, 0),
        (1, 1, 2, 0),
        (0, 1, 0, 0),
    ]
    return [
        Participation(
            autor=m,
            comunicados=list(range(c)),
            datos=list(range(d)),
            cesiones=list(range(ce)),
            cronicas=list(range(cr)),
        )
        for m, (c, d, ce, cr) in zip(MANAGERS, counts)
    ]


def _clausulazos() -> list[Clausulazo]:
    out = []
    # One busy evening: a cascade.
    for i in range(7):
        out.append(
            Clausulazo(
                fecha=f"27-11-2026 20:{10 + i * 3:02d}",
                jugador=PLAYERS[i],
                equipo_vendedor=TEAMS[i % 7],
                equipo_comprador=TEAMS[(i + 1) % 7],
                precio=4_200_000 + i * 1_350_000,
            )
        )
    for i in range(9):
        day = date(2026, 11, 20) - timedelta(days=6 * i)
        out.append(
            Clausulazo(
                fecha=day.strftime("%d-%m-%Y") + " 12:05",
                jugador=PLAYERS[7 + i],
                equipo_vendedor=TEAMS[(i * 2) % 7],
                equipo_comprador=TEAMS[(i * 2 + 3) % 7],
                precio=2_800_000 + i * 2_150_000,
                anulado="portero único" if i == 2 else None,
            )
        )
    return out


def get_clausulazos(season):
    return _clausulazos() if _guard(season) else []


def get_tabla_justicia(season):
    if not _guard(season):
        return []
    rows = []
    for i, team in enumerate(TEAMS):
        hechos = [[TEAMS[(i + k) % 7], 3 - k] for k in (1, 2) if 3 - k > 0]
        recibidos = [[TEAMS[(i - k) % 7], 2] for k in (1, 3)]
        rows.append(
            JusticeEntry(
                equipo=team,
                total_hechos=7 - i,
                total_recibidos=1 + (i * 3) % 6,
                punto_de_mira=TEAMS[(i + 1) % 7],
                mayor_agresor=TEAMS[(i - 1) % 7],
                hechos=hechos,
                recibidos=recibidos,
            )
        )
    return rows


def get_palmares():
    table = [
        SeasonStanding(
            position=i + 1,
            user_id=i + 1,
            team_name=TEAMS[i],
            real_name=MANAGERS[i],
            points=2410 - i * 87,
            best_round=118 - i * 4,
            worst_round=31 + i * 2,
            rounds_won=9 - i if i < 7 else 0,
            avg_position=round(2.1 + i * 0.6, 1),
            note="abandono" if i == 6 else "",
        )
        for i in range(7)
    ]
    return [
        Palmares(
            temporada="25-26",
            campeon="Ana",
            subcampeon="Bruno",
            tercero="Carla",
            puntuacion="personalizada",
            record_puntos="118 @ana",
            jornadas_ganadas="9 @ana",
            clausulazos_total="64",
            standings_table=table,
            copas={
                "santa-cup": {"ganador": "Bruno", "equipo": TEAMS[1]},
                "castolo-cup": {"ganador": "Elena", "equipo": TEAMS[4]},
            },
        ),
        Palmares(
            temporada="24-25",
            campeon="Carla",
            subcampeon="Ana",
            tercero="Fede",
            puntuacion="sofascore",
            record_puntos="109 @carla",
            jornadas_ganadas="8 @bruno",
            multas=["Darío", "Elena", "Gema"],
            neutros=["Bruno"],
        ),
        Palmares(
            temporada="23-24",
            campeon="Bruno",
            subcampeon="Darío",
            tercero="Ana",
            puntuacion="sofascore",
            record_puntos="101 @darío",
            multas=["Fede", "Gema"],
        ),
    ]


for name in (
    "get_messages_by_category", "get_messages_page", "count_messages_by_category",
    "get_participaciones", "get_clausulazos", "get_tabla_justicia", "get_palmares",
):  # fmt: skip
    setattr(repository, name, globals()[name])


def _workbook(_service, _sheet_id):
    h2h = [
        ["Calendario H2H"],
        ["Jornada", "Partido", "Equipo 1", "Puntos 1", "Puntos 2", "Equipo 2"],
    ]
    for j in range(1, 15):
        rnd = H2H_ROUNDS[(j - 1) % len(H2H_ROUNDS)]
        for p, key in enumerate(("p1", "p2", "p3"), start=1):
            home, away = rnd[key]
            hp = 48 + (j * 13 + p * 17) % 55
            ap = 45 + (j * 7 + p * 29) % 58
            h2h.append([str(j), str(p), home, str(hp), str(ap), away])
    copa = [
        ["Nombre de la liga", "Copa Santa Claus"],
        [
            "Descripción",
            "Dos grupos, pasan los dos primeros. Semifinales y final a partido único.",
        ],
        ["Premio", "El trofeo y una cena pagada por el resto"],
        [],
        ["GRUPO A", "Jugados", "Puntos a favor", "Puntos en contra", "Balance"],
        [TEAMS[0], "3", "248", "201", "+47"],
        [TEAMS[1], "3", "231", "219", "+12"],
        [TEAMS[2], "3", "205", "236", "-31"],
        [TEAMS[3], "3", "198", "226", "-28"],
        ["GRUPO B", "Jugados", "Puntos a favor", "Puntos en contra", "Balance"],
        [TEAMS[4], "2", "171", "140", "+31"],
        [TEAMS[5], "2", "150", "149", "+1"],
        [TEAMS[6], "2", "133", "165", "-32"],
    ]
    fixtures = [
        ["Jornada", "Grupo", "Local", "Puntos", "Puntos", "Visitante"],
        ["1", "A", TEAMS[0], "84", "61", TEAMS[1]],
        ["1", "A", TEAMS[2], "70", "72", TEAMS[3]],
        ["1", "B", TEAMS[4], "91", "66", TEAMS[5]],
        ["2", "A", TEAMS[0], "77", "77", TEAMS[2]],
        ["2", "A", TEAMS[1], "88", "59", TEAMS[3]],
        ["2", "B", TEAMS[5], "84", "67", TEAMS[6]],
        ["3", "A", TEAMS[0], "", "", TEAMS[3]],
        ["3", "A", TEAMS[1], "", "", TEAMS[2]],
        ["3", "B", TEAMS[4], "", "", TEAMS[6]],
    ]
    trofeo = [
        ["Nombre de la liga", "Trofeo Pichichi"],
        ["Descripción", "Suma de goles de los jugadores alineados."],
        ["Premio", "La gloria"],
        [],
        ["Equipo", "Goles", "Penaltis", "Jornadas líder"],
    ] + [
        [t, str(41 - i * 4), str(6 - i % 4), str(max(0, 6 - i * 2))]
        for i, t in enumerate(TEAMS)
    ]
    return [
        ("H2H", h2h),
        ("Copa Santa Claus", copa),
        ("Copa Santa Claus partidos", fixtures),
        ("Trofeo Pichichi", trofeo),
        ("Notas", [["apuntes"], ["sueltos"]]),
    ]


season_routes.get_workbook = _workbook
season_routes.services.sheets_service = MagicMock()


def _portadas(season):
    if season != "26-27":
        return []
    base = "https://storage.googleapis.com/fixture/periodico"
    return [
        {"fecha": f"2026-11-{d:02d}", "titulo": t, "url": f"{base}/2026-11-{d:02d}.jpg"}
        for d, t in (
            (28, "Noche de cláusulas"),
            (21, "El líder tropieza"),
            (14, "Derbi de sofá"),
        )
    ]


season_routes._fetch_portadas = _portadas


def _ics() -> bytes:
    today = date.today()
    first = today.replace(day=1)
    events = [
        (first + timedelta(days=d), title)
        for d, title in (
            (1, "Liga J15"), (2, "Cierre de mercado"), (5, "Copa Santa Claus - J3"),
            (8, "Liga J16"), (8, "H2H J16"), (12, "Draft de invierno"),
            (15, "Liga J17"), (19, "Cena de Navidad"), (22, "Liga J18"),
            (22, "Copa Castolo - Semifinales"), (26, "Mercado de invierno"),
        )
    ]  # fmt: skip
    body = "".join(
        f"BEGIN:VEVENT\r\nUID:{i}@fixture\r\nDTSTART;VALUE=DATE:{day.strftime('%Y%m%d')}\r\n"
        f"SUMMARY:{title}\r\nDESCRIPTION:Detalle de {title}\r\nEND:VEVENT\r\n"
        for i, (day, title) in enumerate(events)
    )
    return f"BEGIN:VCALENDAR\r\nVERSION:2.0\r\n{body}END:VCALENDAR\r\n".encode()


main_routes.retry_http_request = lambda *a, **k: MagicMock(content=_ics())

CSS = REPO / "bazel-bin/packages/biwenger_tools/web/static/tailwind.css"


@app.before_request
def _built_css():
    if request.path == "/static/tailwind.css":
        response = send_file(CSS, mimetype="text/css", max_age=0)
        response.headers["Cache-Control"] = "no-store"
        return response
    return None


app.config["TEMPLATES_AUTO_RELOAD"] = True
app.jinja_env.auto_reload = True

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=8765)
    port = parser.parse_args().port
    if not CSS.exists():
        sys.exit(
            "Build the CSS first: bazel build //packages/biwenger_tools/web:tailwind"
        )
    app.run(host="127.0.0.1", port=port, debug=False)
