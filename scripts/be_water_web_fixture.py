#!/usr/bin/env python3
"""Run the Be Water web on invented data: no Firestore, no bucket, no Gemini.

    bazel build //packages/be_water/web:tailwind
    python3 scripts/be_water_web_fixture.py [--port 8766]

For looking at the site, taking the README screenshots and reviewing a design
change without the catalogue's real data. The waters, their figures and the
contributors are made up; photos are drawn here and served by this process.

    /fixture/entrar/<nick>   signs in as that nickname (`admin` is the admin)
    /fixture/salir           signs out

Needs the web's own dependencies (packages/be_water/web/requirements.txt) and
Pillow in the Python that runs it, outside the lock on purpose.
"""

import argparse
import io
import os
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
os.chdir(tempfile.gettempdir())  # so no .env of a checkout is picked up

os.environ.update(
    SECRET_KEY="fixture-secret",
    SESSION_COOKIE_SECURE="false",
    GIT_COMMIT="a1b2c3d",
    BEWATER_ADMIN_EMAILS="admin@example.com",
    GOOGLE_CLIENT_ID="fixture.apps.googleusercontent.com",
)

from flask import Response, redirect, request, send_file, session  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

from packages.be_water.web import app as app_module  # noqa: E402
from packages.be_water.web import repository  # noqa: E402
from packages.be_water.web.domain import Water  # noqa: E402

LABEL = ["tds", "calcium", "magnesium", "sodium", "bicarbonate"]

WATERS = [
    Water(
        id="fuente-clara",
        name="Fuente Clara",
        brand="Fuente Clara",
        spring="Peña Alta",
        province="Segovia",
        community="Castilla y León",
        minerals={
            "tds": 24,
            "calcium": 3.1,
            "magnesium": 0.9,
            "sodium": 1.4,
            "bicarbonate": 14.2,
            "ph": 6.4,
        },
        verified_fields=LABEL,
        analysis_date="2025-02",
        photo_url="/fixture/photo/fuente-clara.png",
        label_photo_url="/fixture/photo/fuente-clara-label.png",
        added_by="nadia",
        added_at="2026-11-03T10:00:00+00:00",
        registry_id="27.01234/SG",
        bottler="Aguas de Peña Alta",
    ),
    Water(
        id="manantial-del-roble",
        name="Manantial del Roble",
        brand="Roble",
        spring="El Roble",
        province="Cuenca",
        community="Castilla-La Mancha",
        minerals={
            "tds": 248,
            "calcium": 58.4,
            "magnesium": 24.6,
            "sodium": 4.9,
            "bicarbonate": 298.0,
            "ph": 7.6,
        },
        verified_fields=LABEL,
        analysis_date="2026-01",
        photo_url="/fixture/photo/manantial-del-roble.png",
        added_by="nadia",
        added_at="2026-11-20T10:00:00+00:00",
        mentions=[
            {
                "source": "Guía del Agua",
                "label": "Muy buena",
                "url": "https://example.com/guia",
            }
        ],
    ),
    Water(
        id="sierra-nevada",
        name="Sierra Nevada Alta",
        brand="Sierra Nevada",
        spring="Los Neveros",
        province="Granada",
        community="Andalucía",
        minerals={
            "tds": 152,
            "calcium": 31.0,
            "magnesium": 9.2,
            "sodium": 6.3,
            "bicarbonate": 120.0,
        },
        verified_fields=["tds", "calcium"],
        sources={"magnesium": "manual", "sodium": "manual"},
        analysis_date="2024-06",
        added_by="leo",
        added_at="2026-10-02T10:00:00+00:00",
    ),
    Water(
        id="font-del-pi",
        name="Font del Pi",
        brand="Font del Pi",
        spring="Font del Pi",
        province="Girona",
        community="Cataluña",
        minerals={
            "tds": 812,
            "calcium": 120.0,
            "magnesium": 41.0,
            "sodium": 96.0,
            "bicarbonate": 610.0,
        },
        verified_fields=LABEL,
        sparkling=True,
        analysis_date="2025-09",
        photo_url="/fixture/photo/font-del-pi.png",
        added_by="leo",
        added_at="2026-09-14T10:00:00+00:00",
    ),
    Water(
        id="burbuja-norte",
        name="Burbuja Norte",
        brand="Burbuja",
        spring="Fontenova",
        province="Ourense",
        community="Galicia",
        minerals={
            "tds": 2210,
            "calcium": 210.0,
            "magnesium": 66.0,
            "sodium": 640.0,
            "bicarbonate": 1800.0,
        },
        verified_fields=LABEL,
        sparkling=True,
        analysis_date="2023-05",
        photo_url="/fixture/photo/burbuja-norte.png",
        added_by="marta",
        added_at="2026-08-01T10:00:00+00:00",
    ),
    Water(
        id="valle-verde",
        name="Valle Verde",
        brand="Valle Verde",
        spring="Fuente del Valle",
        province="Cuenca",
        community="Castilla-La Mancha",
        minerals={"tds": 410, "calcium": 82.0, "magnesium": 21.0, "sodium": 9.0},
        sources={
            "tds": "manual",
            "calcium": "manual",
            "magnesium": "manual",
            "sodium": "manual",
        },
        retailer="Supermercado Sol",
        added_by="marta",
        added_at="2026-11-28T10:00:00+00:00",
    ),
    Water(
        id="aiguamar",
        name="Aiguamar",
        brand="Aiguamar",
        spring="Les Fonts",
        province="Lleida",
        community="Cataluña",
        minerals={},
    ),
    Water(
        id="eau-des-cimes",
        name="Eau des Cimes",
        brand="Cimes",
        spring="Source des Cimes",
        province="Savoie",
        community="",
        country="FR",
        minerals={"tds": 96, "calcium": 22.0, "magnesium": 4.0, "sodium": 2.1},
        verified_fields=["tds", "calcium", "magnesium", "sodium"],
        analysis_date="2025-11",
        photo_url="/fixture/photo/eau-des-cimes.png",
        added_by="nadia",
        added_at="2026-11-29T10:00:00+00:00",
    ),
]
for water in WATERS:
    water.verified = set(LABEL) <= set(water.verified_fields)

ANALYSES = [
    {
        "water_id": "manantial-del-roble",
        "analysis_date": "2026-01",
        "minerals": WATERS[1].minerals,
        "verified_fields": LABEL,
        "added_by": "nadia",
        "added_at": "2026-11-20T10:00:00+00:00",
    },
    {
        "water_id": "manantial-del-roble",
        "analysis_date": "2022-03",
        "minerals": {
            "tds": 262,
            "calcium": 61.0,
            "magnesium": 25.1,
            "sodium": 5.3,
            "bicarbonate": 305.0,
        },
        "verified_fields": LABEL,
        "added_by": "leo",
        "added_at": "2026-11-21T10:00:00+00:00",
    },
]

USERS = {
    "nadia": {
        "favorites": ["fuente-clara", "eau-des-cimes", "sierra-nevada"],
        "created_at": "2026-03-02",
        "last_seen": "2026-12-01",
        "google_email": "nadia@example.com",
    },
    "leo": {"favorites": [], "created_at": "2026-05-11", "last_seen": "2026-11-30"},
    "marta": {
        "favorites": ["burbuja-norte"],
        "created_at": "2026-07-19",
        "last_seen": "2026-11-28",
        "blocked": True,
    },
    "admin": {
        "favorites": [],
        "created_at": "2026-01-01",
        "last_seen": "2026-12-02",
        "google_email": "admin@example.com",
    },
}

by_id = {water.id: water for water in WATERS}
stubs = {
    "get_all_waters": lambda: list(WATERS),
    "get_water": lambda water_id: by_id.get(water_id),
    "all_analyses": lambda: list(ANALYSES),
    "list_analyses": lambda water_id: [
        a for a in ANALYSES if a["water_id"] == water_id
    ],
    "get_analysis": lambda water_id, date: next(
        (
            a
            for a in ANALYSES
            if a["water_id"] == water_id and a["analysis_date"] == date
        ),
        None,
    ),
    "get_user": lambda nickname: USERS.get(nickname),
    "get_all_users": lambda: dict(USERS),
    "ensure_user": lambda nickname: USERS.setdefault(nickname, {"favorites": []}),
    "touch_user": lambda nickname: None,
    "find_nickname_by_google_email": lambda email: None,
    "get_favorites": lambda nickname, catalog: [
        w for w in catalog if w.id in USERS.get(nickname, {}).get("favorites", [])
    ],
    "toggle_favorite": lambda nickname, water_id: True,
    "set_user_blocked": lambda nickname, blocked: None,
    "claim_paid_call": lambda kind, cap: False,
}
for name, stub in stubs.items():
    setattr(repository, name, stub)
for name in (
    "save_water",
    "save_revision",
    "save_analysis",
    "set_water_sources",
    "delete_water",
    "link_google_email",
    "delete_revision",
):
    setattr(repository, name, lambda *a, **k: None)

app = app_module.app
TINTS = {
    "fuente-clara": "#cfe8f3",
    "manantial-del-roble": "#d7eee6",
    "font-del-pi": "#f4e3c6",
    "burbuja-norte": "#f3d6dc",
    "eau-des-cimes": "#dde7f5",
}


@app.get("/fixture/photo/<name>.png")
def fixture_photo(name):
    """A drawn bottle on a tinted backdrop, standing in for a product photo."""
    tint = TINTS.get(name.removesuffix("-label"), "#e3e8ee")
    image = Image.new("RGB", (600, 800), tint)
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle(
        (210, 180, 390, 720), radius=40, fill="#ffffff", outline="#9fb3c4", width=4
    )
    draw.rectangle((255, 110, 345, 190), fill="#ffffff", outline="#9fb3c4", width=4)
    draw.rectangle((240, 80, 360, 118), fill="#3d6f8f")
    draw.rectangle(
        (214, 380, 386, 560), fill="#3d6f8f" if "label" not in name else "#ffffff"
    )
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return Response(buffer.getvalue(), mimetype="image/png")


@app.get("/fixture/entrar/<nickname>")
def fixture_login(nickname):
    session["nickname"] = nickname
    email = USERS.get(nickname, {}).get("google_email")
    if email:
        session["google_email"] = email
    return redirect("/")


@app.get("/fixture/salir")
def fixture_logout():
    session.clear()
    return redirect("/")


CSS = REPO / "bazel-bin/packages/be_water/web/static/tailwind.css"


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
    parser.add_argument("--port", type=int, default=8766)
    port = parser.parse_args().port
    if not CSS.exists():
        sys.exit("Build the CSS first: bazel build //packages/be_water/web:tailwind")
    app.run(host="127.0.0.1", port=port, debug=False)
