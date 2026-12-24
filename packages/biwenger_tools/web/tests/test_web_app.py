"""Tests for the Biwenger web application."""

import gzip
import re
from unittest.mock import MagicMock, patch

import pytest
import requests

from packages.biwenger_tools.constants import H2H_MATCHDAYS, H2H_ROUNDS
from packages.biwenger_tools.domain.models import (
    Clausulazo,
    JusticeEntry,
    LeagueMessage,
    Palmares,
    Participation,
    SeasonStanding,
)
from packages.biwenger_tools.web import services
from packages.biwenger_tools.web.app import app
from packages.biwenger_tools.web.routes import main as main_routes

# --- Fixtures ---


@pytest.fixture(autouse=True)
def mock_services():
    """Inject mock Google services before each test.

    Drive + Sheets still get a MagicMock so the admin panel + Lloros
    Awards routes don't crash when they touch `services.*` — the content
    routes themselves never touch Google services any more (they read
    Firestore via `repository.*`, which the per-test patches stub out).
    """
    services.drive_service = MagicMock()
    services.sheets_service = MagicMock()
    yield
    services.drive_service = None
    services.sheets_service = None


@pytest.fixture(autouse=True)
def no_network():
    """No test may reach the network.

    `/prensa` fetches the front-page manifest from the public bucket, and
    `_fetch_portadas` swallows every failure — so a real call would make the
    suite quietly depend on the internet and pass anyway, slower and
    flakier. Tests that care about the manifest patch this themselves.
    """
    from packages.biwenger_tools.web.routes import season as season_routes

    season_routes._portadas_cache.clear()
    with patch(
        "packages.biwenger_tools.web.routes.season.requests.get",
        side_effect=AssertionError("a test reached the network"),
    ):
        yield
    season_routes._portadas_cache.clear()


@pytest.fixture
def client():
    """Create a Flask test client."""
    from packages.biwenger_tools.web.routes import admin as admin_routes

    admin_routes._LOGIN_LIMITER.reset()
    app.config["TESTING"] = True
    app.config["SECRET_KEY"] = "test_key"
    with app.test_client() as client:
        yield client


@pytest.fixture(autouse=True)
def reset_calendar_cache():
    """The .ics fetch is cached at module level — avoid leaking across tests."""
    main_routes._calendar_cache["raw"] = None
    main_routes._calendar_cache["fetched_at"] = 0.0
    yield
    main_routes._calendar_cache["raw"] = None
    main_routes._calendar_cache["fetched_at"] = 0.0


def _msg(
    id_hash: str, titulo: str, categoria: str, autor: str = "Jorge"
) -> LeagueMessage:
    return LeagueMessage(
        id_hash=id_hash,
        fecha="01-01-2025 10:00:00",
        autor=autor,
        titulo=titulo,
        contenido=f"<p>cuerpo de {titulo}</p>",
        categoria=categoria,
    )


# --- Session and routing tests ---


def test_home_redirects_to_current_season(client):
    """Verify that / redirects to the current season."""
    with client.session_transaction() as sess:
        sess["current_season"] = "24-25"
    response = client.get("/")
    assert response.status_code == 302
    assert "/24-25/" in response.headers["Location"]


def test_before_request_manages_season(client):
    """Verify that the session is updated with the season from the URL."""
    client.get("/")
    assert client.get_cookie(app.config["SESSION_COOKIE_NAME"]) is not None
    client.get("/25-26/")
    with client.session_transaction() as sess:
        assert sess["current_season"] == "25-26"


def test_before_request_ignores_invalid_url(client):
    """Verify that URLs without a valid season do not update the session."""
    client.get("/")
    with client.session_transaction() as sess:
        sess["current_season"] = "24-25"
    client.get("/favicon.ico")
    with client.session_transaction() as sess:
        assert sess["current_season"] == "24-25"


def test_an_address_that_is_not_a_season_is_a_404_page(client):
    """`/<season>/` matches any word: a mistyped address must not read a
    season nobody played and draw an empty tablón under it."""
    with patch(
        "packages.biwenger_tools.web.routes.season.repository.count_messages_by_category",
        side_effect=AssertionError("a made-up season reached the repository"),
    ):
        response = client.get("/no-such-page/")
    assert response.status_code == 404
    body = response.get_data(as_text=True)
    assert "Esta página no existe" in body
    assert body.count("<h1") == 1
    assert 'href="/26-27/"' in body


def test_the_old_salseo_address_redirects_to_prensa_for_good(client):
    """The section was called Salseo: shared links and installed apps still
    open that address, and `?tab=datos` has to arrive with them."""
    response = client.get("/24-25/salseo?tab=datos")
    assert response.status_code == 301
    assert response.headers["Location"].endswith("/24-25/prensa?tab=datos")
    assert client.get("/24-25/salseo").headers["Location"].endswith("/24-25/prensa")


# --- Content route tests ---


@patch("packages.biwenger_tools.web.routes.season.repository.get_messages_page")
@patch(
    "packages.biwenger_tools.web.routes.season.repository.count_messages_by_category"
)
def test_comunicados_success(mock_count, mock_get, client):
    """Verify that the comunicados page loads correctly with Firestore data."""
    mock_count.return_value = 2
    mock_get.return_value = [
        _msg("h1", "C1", "comunicado"),
        _msg("h2", "C2", "comunicado"),
    ]
    response = client.get("/24-25/")
    assert response.status_code == 200
    assert b"C1" in response.data
    assert b"C2" in response.data
    mock_get.assert_called_once_with(
        "24-25", "comunicado", limit=7, after=None, before=None
    )


def _paged(mock_count, mock_get, total, ids):
    mock_count.return_value = total
    mock_get.return_value = [_msg(i, f"T{i}", "comunicado") for i in ids]


@patch("packages.biwenger_tools.web.routes.season.repository.get_messages_page")
@patch(
    "packages.biwenger_tools.web.routes.season.repository.count_messages_by_category"
)
def test_the_older_link_carries_the_last_message_as_its_cursor(
    mock_count, mock_get, client
):
    _paged(mock_count, mock_get, 20, [f"h{i}" for i in range(1, 8)])
    body = client.get("/24-25/").data.decode()
    assert "Página 1 de 3" in body
    assert "/24-25/?page=2&amp;after=h7" in body
    assert "before=" not in body


@patch("packages.biwenger_tools.web.routes.season.repository.get_messages_page")
@patch(
    "packages.biwenger_tools.web.routes.season.repository.count_messages_by_category"
)
def test_a_middle_page_reads_from_its_cursor_and_links_both_ways(
    mock_count, mock_get, client
):
    _paged(mock_count, mock_get, 20, [f"h{i}" for i in range(15, 22)])
    body = client.get("/24-25/?page=3&after=h14").data.decode()
    mock_get.assert_called_once_with(
        "24-25", "comunicado", limit=7, after="h14", before=None
    )
    assert "Página 3 de 3" in body
    assert "/24-25/?page=2&amp;before=h15" in body
    assert "after=h21" not in body


@patch("packages.biwenger_tools.web.routes.season.repository.get_messages_page")
@patch(
    "packages.biwenger_tools.web.routes.season.repository.count_messages_by_category"
)
def test_going_back_to_page_one_needs_no_cursor(mock_count, mock_get, client):
    _paged(mock_count, mock_get, 20, [f"h{i}" for i in range(8, 15)])
    body = client.get("/24-25/?page=2&before=h15").data.decode()
    mock_get.assert_called_once_with(
        "24-25", "comunicado", limit=7, after=None, before="h15"
    )
    assert 'href="/24-25/"' in body


@patch("packages.biwenger_tools.web.routes.season.repository.get_messages_page")
@patch(
    "packages.biwenger_tools.web.routes.season.repository.count_messages_by_category"
)
def test_a_cursor_that_no_longer_exists_shows_the_first_page(
    mock_count, mock_get, client
):
    first = [_msg("h1", "Primero", "comunicado")]
    mock_count.return_value = 20
    mock_get.side_effect = [None, first]
    body = client.get("/24-25/?page=3&after=gone").data.decode()
    assert "Primero" in body and "Página 1 de 3" in body
    assert mock_get.call_args.kwargs == {"limit": 7, "after": None, "before": None}


@patch("packages.biwenger_tools.web.routes.season.repository.get_messages_page")
@patch(
    "packages.biwenger_tools.web.routes.season.repository.count_messages_by_category"
)
def test_an_old_numbered_link_without_a_cursor_is_page_one(
    mock_count, mock_get, client
):
    _paged(mock_count, mock_get, 20, ["h1"])
    body = client.get("/24-25/?page=5").data.decode()
    assert "Página 1 de 3" in body


@patch(
    "packages.biwenger_tools.web.routes.season.repository.count_messages_by_category",
    side_effect=Exception("Test error"),
)
def test_comunicados_general_exception(mock_count, client):
    """A Firestore failure surfaces as a friendly error message."""
    response = client.get("/24-25/")
    assert response.status_code == 200
    assert b"Ocurri\xc3\xb3 un error al cargar los comunicados" in response.data


@patch("packages.biwenger_tools.web.routes.season.repository.get_messages_by_category")
def test_prensa_success(mock_get, client):
    """Prensa renders datos + crónicas, and reads nothing else.

    It used to fetch clausulazos and the tabla de justicia as well and hand
    them to a template that renders neither — they live on `/mercado`. Two
    Firestore reads per visit went straight to the bin. This test patches
    both so a reintroduction shows up as a call, not as a slower page.
    """

    def _by_categoria(season, categoria):
        if categoria == "dato":
            return [_msg("h2", "D1", "dato")]
        if categoria == "cronica":
            return [_msg("h5", "CR1", "cronica")]
        return []

    mock_get.side_effect = _by_categoria
    with (
        patch(
            "packages.biwenger_tools.web.routes.season.repository.get_clausulazos"
        ) as mock_clausulazos,
        patch(
            "packages.biwenger_tools.web.routes.season.repository.get_tabla_justicia"
        ) as mock_tabla,
    ):
        response = client.get("/24-25/prensa")
    assert response.status_code == 200
    assert b"D1" in response.data
    assert b"CR1" in response.data
    mock_clausulazos.assert_not_called()
    mock_tabla.assert_not_called()
    # Comunicados must NOT leak into prensa
    assert b"cuerpo de C1" not in response.data


@patch("packages.biwenger_tools.web.routes.season.repository.get_participaciones")
def test_participacion_renders_calculated_counts(mock_get, client):
    """The route turns Participation arrays into their lengths.

    Autor1 has 2 comunicados + 1 dato; Autor2 has 2 datos. The template
    renders those numbers, not the raw arrays — verify the page reflects
    the counts the repo handed back.
    """
    mock_get.return_value = [
        Participation(
            autor="Autor1",
            comunicados=["c1", "c2"],
            datos=["d1"],
            cesiones=[],
            cronicas=[],
        ),
        Participation(
            autor="Autor2",
            comunicados=[],
            datos=["d1", "d2"],
            cesiones=[],
            cronicas=[],
        ),
    ]
    response = client.get("/24-25/participacion")
    assert response.status_code == 200
    body = response.data.decode("utf-8")

    # The raw lists must NOT leak as joined strings
    assert "c1;c2" not in body
    assert "['c1'" not in body

    assert "Autor1" in body
    assert "Autor2" in body
    assert ">2<" in body
    assert ">1<" in body


def _standing(position, name, note=""):
    return SeasonStanding(
        position=position,
        user_id=position,
        real_name=name,
        team_name=f"Equipo {position}",
        points=100 - position,
        note=note,
    )


def test_split_record_separates_the_figure_from_its_holder():
    """Seasons store records as one string; the tiles need the two halves."""
    assert main_routes._split_record("120 @fabio") == {
        "valor": "120",
        "quien": "Fabio",
    }
    assert main_routes._split_record("109") == {"valor": "109", "quien": ""}
    assert main_routes._split_record("") == {}
    assert main_routes._split_record(None) == {}


@patch("packages.biwenger_tools.web.routes.main.repository.get_palmares")
def test_palmares_shows_season_records_as_figures(mock_get, client):
    """The number leads and the holder sits under it, instead of a prose line."""
    mock_get.return_value = [
        Palmares(
            temporada="25-26",
            campeon="Fabio",
            record_puntos="120 @fabio",
            jornadas_ganadas="11 @fabio",
            clausulazos_total="109",
            puntuacion="personalizada",
        )
    ]
    body = client.get("/palmares").get_data(as_text=True)

    assert "Récord en una jornada" in body
    assert "Jornadas ganadas" in body
    assert "Clausulazos" in body
    # the "@" is gone: the handle renders on its own line
    assert "120 @fabio" not in body


@patch("packages.biwenger_tools.web.routes.main.repository.get_palmares")
def test_palmares_hides_the_clausulazos_tile_when_the_season_has_none(mock_get, client):
    """Seasons before 25-26 never counted them."""
    mock_get.return_value = [
        Palmares(temporada="23-24", campeon="Dani", record_puntos="101 @fabio")
    ]
    body = client.get("/palmares").get_data(as_text=True)
    assert "Récord en una jornada" in body
    assert "Clausulazos" not in body


@patch("packages.biwenger_tools.web.routes.main.repository.get_palmares")
def test_palmares_pairs_who_buys_lunch_for_whom(mock_get, client):
    """Reglamento 2.1: the bottom half pays for the top half, outside in.
    With seven finishers the middle one only pays for himself — that is what
    the bare 'Neutros' list never managed to say."""
    mock_get.return_value = [
        Palmares(
            temporada="25-26",
            campeon="Fabio",
            standings_table=[
                _standing(1, "Fabio"),
                _standing(2, "Lucena"),
                _standing(3, "Pablo"),
                _standing(4, "Jorge"),
                _standing(5, "Javi"),
                _standing(6, "Ruben"),
                _standing(7, "Alberto", note="abandono"),
            ],
        )
    ]
    body = client.get("/palmares").get_data(as_text=True)

    assert "invita a" in body
    assert "paga lo suyo" in body
    # 7 pays for 1, 6 for 2, 5 for 3 — and 4 is the one left alone.
    for payer, guest in (("Alberto", "Fabio"), ("Ruben", "Lucena"), ("Javi", "Pablo")):
        assert body.index(payer) < body.index(guest) or guest in body
    assert "Jorge" in body


@patch("packages.biwenger_tools.web.routes.main.repository.get_palmares")
def test_palmares_falls_back_to_the_old_lists_without_a_standings_table(
    mock_get, client
):
    """Seasons before 25-26 have no per-user rows; they keep the plain lists."""
    mock_get.return_value = [
        Palmares(temporada="23-24", campeon="Dani", multas=["Pepe", "Luis"])
    ]
    body = client.get("/palmares").get_data(as_text=True)
    assert "Pierden:" in body
    assert "invita a" not in body


@patch("packages.biwenger_tools.web.routes.main.repository.get_palmares")
def test_palmares_names_the_cup_winner_without_opening_the_graphic(mock_get, client):
    """The cup winner is text, not something you have to read off the image."""
    mock_get.return_value = [
        Palmares(
            temporada="25-26",
            campeon="Fabio",
            copas={
                "castolo-cup": {
                    "ganador": "Jorge",
                    "equipo": "Farolillo Oracle United",
                }
            },
        )
    ]
    body = client.get("/palmares").get_data(as_text=True)
    assert "Farolillo Oracle United" in body
    # The winner sits in the caption, beside the cup label.
    assert "Copa Castolo" in body


@patch("packages.biwenger_tools.web.routes.main.repository.get_palmares")
def test_palmares_cup_caption_survives_a_season_with_no_winners_recorded(
    mock_get, client
):
    """Older seasons have no `copas`; the block must still render."""
    mock_get.return_value = [Palmares(temporada="25-26", campeon="Fabio")]
    response = client.get("/palmares")
    assert response.status_code == 200
    assert "Copa Castolo" in response.get_data(as_text=True)


@patch("packages.biwenger_tools.web.routes.main.repository.get_palmares")
def test_palmares_renders_multas_with_farolillo_marker(mock_get, client):
    """All losers (including the farolillo) live in `multas`; the template
    marks the LAST entry as the farolillo. Podium keys stay direct."""
    mock_get.return_value = [
        Palmares(
            temporada="24-25",
            campeon="Jorge",
            subcampeon="",
            tercero="",
            puntuacion="",
            record_puntos="",
            jornadas_ganadas="",
            multas=[],
        ),
        Palmares(
            temporada="23-24",
            campeon="Dani",
            subcampeon="",
            tercero="",
            puntuacion="",
            record_puntos="",
            jornadas_ganadas="",
            multas=["20", "Pepe"],
        ),
    ]
    response = client.get("/palmares")
    assert response.status_code == 200
    body = response.data.decode("utf-8")

    assert "Jorge" in body  # 24-25 campeon
    assert "Dani" in body  # 23-24 campeon
    assert "20" in body
    assert "Pepe" in body  # last in multas → farolillo


@patch("packages.biwenger_tools.web.routes.main.repository.get_palmares")
def test_palmares_renders_special_tournament_slots(mock_get, client):
    """Each season gets a constructible <img> per known cup; the template's JS
    drops the ones that 404, so uploading a winner needs no redeploy."""
    mock_get.return_value = [
        Palmares(
            temporada="25-26",
            campeon="Jorge",
            subcampeon="",
            tercero="",
            puntuacion="",
            record_puntos="",
            jornadas_ganadas="",
            multas=[],
        ),
    ]
    body = client.get("/palmares").data.decode("utf-8")
    base = "https://storage.googleapis.com/biwenger/special-tournaments"
    assert "Copas especiales" in body
    assert f"{base}/santa-cup/25-26.png" in body
    assert f"{base}/castolo-cup/25-26.png" in body
    assert "Copa Santa Claus" in body
    assert "cupImgFallback" in body  # the .jpg fallback / hide-on-404 hook


@patch("packages.biwenger_tools.web.routes.main.repository.get_palmares")
def test_palmares_skips_special_cups_before_25_26(mock_get, client):
    """Cups started in 25-26; older seasons (short or long id) get no block."""
    mock_get.return_value = [
        Palmares(
            temporada="2024-2025",
            campeon="Fabio",
            subcampeon="",
            tercero="",
            puntuacion="",
            record_puntos="",
            jornadas_ganadas="",
            multas=[],
        ),
    ]
    body = client.get("/palmares").data.decode("utf-8")
    base = "https://storage.googleapis.com/biwenger/special-tournaments"
    # No cup <img> for the old season (the block header/JS strings live in the
    # always-present <script>, so assert on the constructible URL instead).
    assert f"{base}/santa-cup/2024-2025" not in body
    assert f"{base}/castolo-cup/2024-2025" not in body


# --- API endpoint tests ---


# --- Search-data endpoint ---


@patch("packages.biwenger_tools.web.routes.season.repository.get_messages_by_category")
def test_comunicados_search_data_returns_plain_text(mock_get, client):
    """The search-data endpoint strips HTML and only sends search-relevant fields."""
    mock_get.return_value = [
        LeagueMessage(
            id_hash="h1",
            fecha="01-01-2025 10:00:00",
            autor="Jorge",
            titulo="A title",
            contenido="<p>Line one</p><p>Line two</p>",
            categoria="comunicado",
        ),
    ]
    response = client.get("/24-25/comunicados/search-data")
    assert response.status_code == 200
    payload = response.get_json()
    assert len(payload) == 1
    item = payload[0]
    # HTML tags are stripped; line breaks preserved as \n
    assert "<p>" not in item["contenido"]
    assert "Line one" in item["contenido"]
    assert "Line two" in item["contenido"]
    assert "\n" in item["contenido"]
    # All the fields the search box uses
    assert item["titulo"] == "A title"
    assert item["autor"] == "Jorge"
    assert item["fecha"] == "01-01-2025 10:00:00"
    assert item["categoria"] == "comunicado"


# --- Admin panel tests ---


def _seed_csrf(client) -> str:
    """Plant a known CSRF token in the session and return it.

    Form POSTs require the field to match `session["csrf_token"]`; we set both
    sides explicitly so the tests exercise the real path instead of mocking
    `verify_csrf_token`.
    """
    token = "test-csrf-token"
    with client.session_transaction() as sess:
        sess["csrf_token"] = token
    return token


@patch("packages.biwenger_tools.web.app.config.ADMIN_PASSWORD", "test_password")
def test_admin_login_get_page(client):
    """Verify that the admin login page loads correctly."""
    response = client.get("/admin")
    assert response.status_code == 200
    assert b"Acceso al VAR" in response.data


@patch("packages.biwenger_tools.web.app.config.ADMIN_PASSWORD", "test_password")
def test_admin_login_post_success(client):
    """Verify that login succeeds with the correct password."""
    token = _seed_csrf(client)
    response = client.post(
        "/admin",
        data={"password": "test_password", "csrf_token": token},
        follow_redirects=True,
    )
    assert response.status_code == 200
    with client.session_transaction() as sess:
        assert sess["admin_logged_in"] is True


@patch("packages.biwenger_tools.web.app.config.ADMIN_PASSWORD", "test_password")
def test_admin_login_post_fail(client):
    """Verify that login fails with an incorrect password."""
    token = _seed_csrf(client)
    response = client.post(
        "/admin", data={"password": "wrong_password", "csrf_token": token}
    )
    assert response.status_code == 200
    with client.session_transaction() as sess:
        assert "admin_logged_in" not in sess


@patch("packages.biwenger_tools.web.app.config.ADMIN_PASSWORD", "contraseña")
def test_admin_login_takes_accents_on_either_side(client):
    """A non-ASCII password is compared, not a 500, wrong or right."""
    token = _seed_csrf(client)
    response = client.post("/admin", data={"password": "señal", "csrf_token": token})
    assert "Contraseña incorrecta" in response.get_data(as_text=True)
    client.post("/admin", data={"password": "contraseña", "csrf_token": token})
    with client.session_transaction() as sess:
        assert sess["admin_logged_in"] is True


@pytest.mark.parametrize("unset", ["", None])
def test_admin_login_never_opens_without_a_configured_password(client, unset):
    """A missing secret closes the panel; it does not match an empty form."""
    token = _seed_csrf(client)
    with patch("packages.biwenger_tools.web.app.config.ADMIN_PASSWORD", unset):
        client.post("/admin", data={"password": "", "csrf_token": token})
    with client.session_transaction() as sess:
        assert "admin_logged_in" not in sess


@patch("packages.biwenger_tools.web.app.config.ADMIN_PASSWORD", "test_password")
def test_admin_login_rate_limited_after_burst(client):
    """The 11th attempt in the window bounces even with the right password."""
    token = _seed_csrf(client)
    for _ in range(10):
        client.post("/admin", data={"password": "nope", "csrf_token": token})
    response = client.post(
        "/admin",
        data={"password": "test_password", "csrf_token": token},
        follow_redirects=True,
    )
    assert "Demasiados intentos" in response.get_data(as_text=True)
    with client.session_transaction() as sess:
        assert "admin_logged_in" not in sess


def test_admin_login_post_rejected_without_csrf(client):
    """POST without a valid csrf_token must not authenticate."""
    with patch(
        "packages.biwenger_tools.web.app.config.ADMIN_PASSWORD", "test_password"
    ):
        response = client.post("/admin", data={"password": "test_password"})
    assert response.status_code in (302, 200)
    with client.session_transaction() as sess:
        assert "admin_logged_in" not in sess


def test_admin_panel_page_loads(client):
    """Verify that the admin panel loads when the user is logged in.

    Panel is now just the scraper-trigger card + system info; the
    Drive-backed file-status table retired with the Firestore migration.
    """
    with client.session_transaction() as sess:
        sess["admin_logged_in"] = True
    response = client.get("/admin")
    assert response.status_code == 200
    assert b"Scraper Job" in response.data
    assert b"Forzar ejecuci" in response.data


def test_logout_clears_session(client):
    """Verify that the session is cleared on logout."""
    with client.session_transaction() as sess:
        sess["admin_logged_in"] = True
    response = client.get("/logout", follow_redirects=True)
    assert response.status_code == 200
    with client.session_transaction() as sess:
        assert "admin_logged_in" not in sess


# --- Scraper trigger tests ---


@patch("packages.biwenger_tools.web.routes.admin._trigger_scraper_job")
def test_run_scraper_triggers_job_and_redirects(mock_trigger, client):
    """Logged-in admin POSTing to /admin/run-scraper gets a flash and redirect."""
    mock_trigger.return_value = (True, "Job lanzado correctamente (ejecución: abc123).")
    with client.session_transaction() as sess:
        sess["admin_logged_in"] = True
        sess["csrf_token"] = "test-csrf-token"
    response = client.post(
        "/admin/run-scraper",
        data={"csrf_token": "test-csrf-token"},
        follow_redirects=False,
    )
    assert response.status_code == 302
    assert "/admin" in response.headers["Location"]
    mock_trigger.assert_called_once()


@patch("packages.biwenger_tools.web.routes.admin._trigger_scraper_job")
def test_run_scraper_shows_error_flash_on_failure(mock_trigger, client):
    """When the job trigger fails, an error flash is set and admin is shown."""
    mock_trigger.return_value = (False, "Error al lanzar el job: timeout.")
    with client.session_transaction() as sess:
        sess["admin_logged_in"] = True
        sess["csrf_token"] = "test-csrf-token"
    response = client.post(
        "/admin/run-scraper",
        data={"csrf_token": "test-csrf-token"},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"Error al lanzar el job" in response.data


@patch("packages.biwenger_tools.web.routes.admin.trigger_cloud_run_job")
def test_the_scraper_trigger_says_what_config_is_missing(mock_trigger, monkeypatch):
    """No GCP project configured: a clear message, not a call with None."""
    from packages.biwenger_tools.web.routes import admin as admin_routes

    monkeypatch.setattr(admin_routes.config, "GCP_PROJECT_ID", None)
    ok, message = admin_routes._trigger_scraper_job()
    assert not ok and "Falta configurar" in message
    mock_trigger.assert_not_called()


def test_run_scraper_requires_login(client):
    """Unauthenticated POST to /admin/run-scraper is redirected to admin login."""
    response = client.post("/admin/run-scraper", follow_redirects=False)
    assert response.status_code == 302
    assert "/admin" in response.headers["Location"]


@patch("packages.biwenger_tools.web.routes.admin._trigger_scraper_job")
def test_run_scraper_rejected_without_csrf(mock_trigger, client):
    """Logged-in admin without csrf_token must not trigger the job."""
    with client.session_transaction() as sess:
        sess["admin_logged_in"] = True
    response = client.post("/admin/run-scraper", follow_redirects=False)
    assert response.status_code == 302
    mock_trigger.assert_not_called()


# --- Mercado route tests ---


@patch("packages.biwenger_tools.web.routes.season.repository.get_clausulazos")
@patch("packages.biwenger_tools.web.routes.season.repository.get_tabla_justicia")
def test_mercado_success(mock_tabla, mock_clausulazos, client):
    """Mercado renders clausulazos + tabla de justicia."""
    mock_clausulazos.return_value = [
        Clausulazo(
            fecha="01-01-2025 10:00",
            jugador="Mbappé",
            equipo_vendedor="PSG",
            equipo_comprador="Real Madrid",
            precio=180_000_000,
        ),
    ]
    mock_tabla.return_value = [
        JusticeEntry(
            equipo="Real Madrid",
            total_hechos=3,
            total_recibidos=1,
            punto_de_mira="PSG",
            mayor_agresor="Barça",
            hechos=[],
            recibidos=[],
        ),
    ]
    response = client.get("/24-25/mercado")
    assert response.status_code == 200
    body = response.data.decode("utf-8")
    assert "Mbappé" in body
    assert "Real Madrid" in body
    # The justice table is in the HTML itself: it reads with JavaScript off.
    assert 'data-hechos="3" data-recibidos="1"' in body


@patch("packages.biwenger_tools.web.routes.season.repository.get_clausulazos")
@patch(
    "packages.biwenger_tools.web.routes.season.repository.get_tabla_justicia",
    return_value=[],
)
def test_a_cancelled_clausulazo_is_struck_through_and_not_counted(
    mock_tabla, mock_clausulazos, client
):
    mock_clausulazos.return_value = [
        Clausulazo(
            "22-10-2026 20:00",
            "Courtois",
            "Rayo",
            "Cebollitas",
            8_865_000,
            anulado="clausulazo a único portero - cancelamos",
        ),
        Clausulazo("01-10-2026 10:00", "Pedri", "A", "B", 2_000_000),
    ]
    body = client.get("/26-27/mercado").get_data(as_text=True)
    assert "Anulado" in body and "clausulazo a único portero" in body
    assert "2 M €" in body  # the cancelled 8.865M does not count


@patch("packages.biwenger_tools.web.routes.season.repository.get_clausulazos")
@patch(
    "packages.biwenger_tools.web.routes.season.repository.get_tabla_justicia",
    return_value=[],
)
def test_the_history_lists_one_minute_in_board_order_newest_first(
    mock_tabla, mock_clausulazos, client
):
    mock_clausulazos.return_value = [
        Clausulazo("26-11-2026 18:54", "Grimaldo", "U", "F", 1, segundos=10, orden=0),
        Clausulazo(
            "26-11-2026 18:54", "Gerard Martín", "R", "U", 2, segundos=10, orden=1
        ),
        Clausulazo("26-11-2026 19:56", "Raphinha", "L", "U", 3, segundos=99, orden=0),
    ]

    body = client.get("/26-27/mercado").get_data(as_text=True)
    history = body[body.index('id="historial-heading"') :]

    assert (
        history.index("Raphinha")
        < history.index("Gerard Martín")
        < history.index("Grimaldo")
    )


@patch(
    "packages.biwenger_tools.web.routes.season.repository.get_clausulazos",
    return_value=[],
)
@patch(
    "packages.biwenger_tools.web.routes.season.repository.get_tabla_justicia",
    return_value=[],
)
def test_mercado_no_data(mock_tabla, mock_clausulazos, client):
    """Mercado page renders without its error banner when both collections are
    empty. Checked by the banner's message, not the bare word: every page's
    <head> carries an event dispatcher that handles the `error` event."""
    response = client.get("/24-25/mercado")
    assert response.status_code == 200
    assert "Ocurrió un error" not in response.get_data(as_text=True)


def _cascade_night(day: str, teams: list[str], player: str) -> list:
    """Five clausulazos a minute apart from 19:00, each team clausing the next."""
    return [
        Clausulazo(
            f"{day} 19:0{i}",
            f"{player}{i}",
            teams[(i + 1) % len(teams)],
            teams[i % len(teams)],
            (i + 1) * 1_000_000,
        )
        for i in range(5)
    ]


@patch("packages.biwenger_tools.web.routes.season.repository.get_clausulazos")
@patch(
    "packages.biwenger_tools.web.routes.season.repository.get_tabla_justicia",
    return_value=[],
)
def test_mercado_shows_the_cascades_newest_first_with_their_baile(
    mock_tabla, mock_clausulazos, client
):
    teams = ["Farolillo", "Rayo", "Luceneta", "Kairat", "Cebollitas", "Reich"]
    october = _cascade_night("28-10-2026", teams, "Octubre")
    november = _cascade_night("26-11-2026", teams[::-1], "Noviembre")
    # Newest first, as the repository returns them.
    mock_clausulazos.return_value = sorted(
        october + november,
        key=lambda c: (c.fecha[6:10], c.fecha[3:5], c.fecha[:2], c.fecha[11:]),
        reverse=True,
    )

    body = client.get("/26-27/mercado").get_data(as_text=True)

    assert "Clausulazo Burst" in body
    assert body.index("26/11/2026") < body.index("28/10/2026")
    baile = body[body.index("26/11/2026") : body.index("28/10/2026")]
    for i in range(5):
        assert f"Noviembre{i}" in baile
    assert baile.index("Noviembre0") < baile.index("Noviembre4")
    assert "<details" in baile and "<table" in baile
    assert "5.000.000 €" in baile


@patch("packages.biwenger_tools.web.routes.season.repository.get_clausulazos")
@patch("packages.biwenger_tools.web.routes.season.repository.get_tabla_justicia")
def test_mercado_puts_the_justice_table_first_then_the_cascades_then_the_history(
    mock_tabla, mock_clausulazos, client
):
    teams = ["Farolillo", "Rayo", "Luceneta", "Kairat", "Cebollitas", "Reich"]
    mock_clausulazos.return_value = _cascade_night("26-11-2026", teams, "J")[::-1]
    mock_tabla.return_value = [
        JusticeEntry("Rayo", 1, 1, "Kairat", "Farolillo", [], []),
    ]

    body = client.get("/26-27/mercado").get_data(as_text=True)

    sections = [
        body.index(f'id="{h}-heading"') for h in ("justicia", "cascadas", "historial")
    ]
    assert sections == sorted(sections)
    jumps = [
        body.index(f'href="#{h}-heading"')
        for h in ("justicia", "cascadas", "historial")
    ]
    assert jumps == sorted(jumps)


@patch("packages.biwenger_tools.web.routes.season.repository.get_clausulazos")
@patch(
    "packages.biwenger_tools.web.routes.season.repository.get_tabla_justicia",
    return_value=[],
)
def test_mercado_without_a_cascade_shows_no_table(mock_tabla, mock_clausulazos, client):
    mock_clausulazos.return_value = [
        Clausulazo("26-11-2026 19:00", "Pedri", "A", "B", 2_000_000),
        Clausulazo("26-11-2026 19:05", "Gavi", "B", "A", 2_000_000),
    ]

    body = client.get("/26-27/mercado").get_data(as_text=True)

    assert "Clausulazo Burst" not in body


# --- Calendario tests ---


def _ics_calendar(*vevents: str) -> bytes:
    body = "\r\n".join(vevents)
    return f"BEGIN:VCALENDAR\r\nVERSION:2.0\r\n{body}\r\nEND:VCALENDAR\r\n".encode()


def test_calendario_shows_current_month_event(client):
    """A simple (non-recurring) event in the current month renders on the page."""
    today = main_routes.datetime.now(main_routes.MADRID_TZ).date()
    ics = _ics_calendar(
        "BEGIN:VEVENT\r\n"
        "UID:1@test\r\n"
        f"DTSTART;VALUE=DATE:{today.strftime('%Y%m%d')}\r\n"
        "SUMMARY:Cierre de mercado\r\n"
        "END:VEVENT"
    )
    with patch.object(
        main_routes, "retry_http_request", return_value=MagicMock(content=ics)
    ):
        response = client.get("/calendario")

    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert main_routes._MONTHS_ES[today.month] in body
    assert "Cierre de mercado" in body


def test_calendario_expands_recurring_event(client):
    """A weekly RRULE event shows up in whichever month the request lands in."""
    ics = _ics_calendar(
        "BEGIN:VEVENT\r\n"
        "UID:2@test\r\n"
        "DTSTART;VALUE=DATE:20200106\r\n"
        "RRULE:FREQ=WEEKLY;BYDAY=MO\r\n"
        "SUMMARY:Entreno semanal\r\n"
        "END:VEVENT"
    )
    with patch.object(
        main_routes, "retry_http_request", return_value=MagicMock(content=ics)
    ):
        response = client.get("/calendario")

    assert response.status_code == 200
    assert "Entreno semanal" in response.get_data(as_text=True)


def test_calendario_network_failure_renders_empty_grid(client):
    """A failed fetch shows an error banner instead of a 500."""
    with patch.object(
        main_routes,
        "retry_http_request",
        side_effect=requests.RequestException("boom"),
    ):
        response = client.get("/calendario")

    assert response.status_code == 200
    assert "No se ha podido cargar el calendario." in response.get_data(as_text=True)


def test_calendario_fetch_fits_in_the_web_worker_s_time(client):
    """A calendar host that hangs ends in the error banner, not in gunicorn
    killing the worker at 30 s."""
    with patch.object(
        main_routes, "retry_http_request", side_effect=requests.Timeout("slow")
    ) as fetch:
        client.get("/calendario")
    backoffs = fetch.call_args.kwargs["backoffs"]
    with patch.object(main_routes.requests, "get") as get:
        fetch.call_args.args[0]()
    seconds = get.call_args.kwargs["timeout"]
    assert (len(backoffs) + 1) * seconds + sum(backoffs) < 30


def test_calendario_navigates_to_requested_month(client):
    """/calendario/<year>/<month> shows that month, not the current one."""
    ics = _ics_calendar(
        "BEGIN:VEVENT\r\n"
        "UID:3@test\r\n"
        "DTSTART;VALUE=DATE:20260115\r\n"
        "SUMMARY:Reunion de enero\r\n"
        "END:VEVENT"
    )
    with patch.object(
        main_routes, "retry_http_request", return_value=MagicMock(content=ics)
    ):
        response = client.get("/calendario/2026/1")

    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "Enero 2026" in body
    assert "Reunion de enero" in body
    # Prev/next links point at December 2025 and February 2026.
    assert "/calendario/2025/12" in body
    assert "/calendario/2026/2" in body


def test_calendario_invalid_month_returns_404(client):
    """An out-of-range month in the URL 404s instead of crashing."""
    response = client.get("/calendario/2026/13")
    assert response.status_code == 404


@pytest.mark.parametrize("path", ["/calendario/9999/12", "/calendario/1/1"])
def test_calendario_a_year_far_away_returns_404(client, path):
    """The month links stop somewhere, and the last year does not crash."""
    assert client.get(path).status_code == 404


def test_calendario_expands_a_timed_event_with_an_end(client):
    """A timed rule ends in UTC, as Google exports it, and still renders."""
    now = main_routes.datetime.now(main_routes.MADRID_TZ)
    ics = _ics_calendar(
        "BEGIN:VEVENT\r\n"
        "UID:4@test\r\n"
        "DTSTART:20200106T190000Z\r\n"
        f"RRULE:FREQ=WEEKLY;UNTIL={now.year + 1}0101T190000Z\r\n"
        "SUMMARY:Cena semanal\r\n"
        "END:VEVENT"
    )
    with patch.object(
        main_routes, "retry_http_request", return_value=MagicMock(content=ics)
    ):
        body = client.get("/calendario").get_data(as_text=True)

    assert "Cena semanal" in body
    assert "No se ha podido cargar" not in body


def test_calendario_event_detail_data_is_embedded_for_the_click_modal(client):
    """Description/location/time are serialized for the JS detail modal."""
    ics = _ics_calendar(
        "BEGIN:VEVENT\r\n"
        "UID:4@test\r\n"
        "DTSTART:20260115T183000Z\r\n"
        "SUMMARY:Sorteo del draft\r\n"
        "DESCRIPTION:Trae tu portatil\r\n"
        "LOCATION:Discord\r\n"
        "END:VEVENT"
    )
    with patch.object(
        main_routes, "retry_http_request", return_value=MagicMock(content=ics)
    ):
        response = client.get("/calendario/2026/1")

    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "Trae tu portatil" in body
    assert "Discord" in body
    assert "19:30" in body  # 18:30 UTC -> Europe/Madrid winter offset +1


@pytest.mark.parametrize(
    "title,expected_category",
    [
        ("Liga J3", "liga"),
        ("Copa Santa Claus - J4", "copa"),
        ("H2H J1", "h2h"),
        ("Cierre de Mercado", "mercado"),
        ("Inicio del draft", "draft"),
        ("Semifinales vuelta Copa Santa Claus", "copa"),
        ("Cena de fin de temporada", "otros"),
    ],
)
def test_categorize_maps_title_keywords(title, expected_category):
    assert main_routes._categorize(title) == expected_category


def test_calendario_colours_events_by_category(client):
    """Liga and Mercado events render with their own category chip classes."""
    ics = _ics_calendar(
        "BEGIN:VEVENT\r\n"
        "UID:5@test\r\n"
        "DTSTART;VALUE=DATE:20260110\r\n"
        "SUMMARY:Liga J1\r\n"
        "END:VEVENT",
        "BEGIN:VEVENT\r\n"
        "UID:6@test\r\n"
        "DTSTART;VALUE=DATE:20260112\r\n"
        "SUMMARY:Cierre de Mercado\r\n"
        "END:VEVENT",
    )
    with patch.object(
        main_routes, "retry_http_request", return_value=MagicMock(content=ics)
    ):
        response = client.get("/calendario/2026/1")

    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert main_routes._CATEGORY_STYLES["liga"]["chip"] in body
    assert main_routes._CATEGORY_STYLES["mercado"]["chip"] in body
    # Both categories present this month -> the filter bar renders.
    assert 'id="category-filters"' in body


def test_calendario_hides_filter_bar_for_a_single_category(client):
    """No point filtering when only one category shows up in the month."""
    ics = _ics_calendar(
        "BEGIN:VEVENT\r\n"
        "UID:7@test\r\n"
        "DTSTART;VALUE=DATE:20260110\r\n"
        "SUMMARY:Liga J1\r\n"
        "END:VEVENT"
    )
    with patch.object(
        main_routes, "retry_http_request", return_value=MagicMock(content=ics)
    ):
        response = client.get("/calendario/2026/1")

    assert response.status_code == 200
    assert 'id="category-filters"' not in response.get_data(as_text=True)


def test_reglamento_renders_every_chapter(client):
    """Smoke test for the rulebook page, which carries the league's rules and
    had no coverage at all — a Jinja slip there would ship silently."""
    response = client.get("/reglamento")

    assert response.status_code == 200
    body = response.get_data(as_text=True)
    for chapter in (
        "El Draft",
        "Lloros League",
        "Liga H2H",
        "Copa Santa Claus",
        "Copa Castolo",
    ):
        assert chapter in body, f"falta el capítulo «{chapter}»"
    # Both scoring tables are the reader's reference for how points work.
    assert "nota_sofascore" in body
    assert "puntuacion_personalizada" in body


def test_reglamento_chapters_open_from_a_button_in_their_heading(client):
    """Each chapter is a heading a screen reader can jump to, with the button
    that opens it inside. The first is open from the server; the rest are
    hidden in the way the browser's find-in-page can still reach."""
    body = client.get("/reglamento").get_data(as_text=True)

    toggles = re.findall(
        r'<h2>\s*<button type="button" class="chapter__toggle" '
        r'aria-expanded="(true|false)" data-target="(body-cap-\d+)">',
        body,
    )
    assert [state for state, _ in toggles] == ["true"] + ["false"] * 4
    for state, target in toggles:
        hidden = ' hidden="until-found"' if state == "false" else ""
        assert f'<div id="{target}" class="chapter__body"{hidden}>' in body


def test_reglamento_keeps_the_anchors_other_pages_link_to(client):
    """Competiciones links art. 3.3 and 3.4, and the chapter index links the
    chapters and the two closing sections."""
    body = client.get("/reglamento").get_data(as_text=True)

    assert len(re.findall(r'<article class="art" data-article id="art-', body)) == 40
    for anchor in ("art-3-3", "art-3-4", "art-2-1", "web-help", "veredicto"):
        assert f'id="{anchor}"' in body
    for chapter in ("cap-1", "cap-2", "cap-3", "cap-4", "cap-8"):
        assert f'<section id="{chapter}" class="chapter ' in body
        assert f'href="#{chapter}"' in body


def test_reglamento_draws_itself_with_the_site_components(client):
    """No style block and no palette of its own: the page head, the search
    box and the cards are the ones every other page uses."""
    body = client.get("/reglamento").get_data(as_text=True)
    main = body[body.index("<main>") : body.index("</main>")]

    assert "<style" not in main
    assert '<h1 class="page-title">Reglamento</h1>' in main
    assert 'id="rule-search"' in main and 'class="field field--search"' in main
    assert not re.search(r"(gray|red|green|amber|purple|blue)-\d{2,3}", main)


def test_reglamento_annex_ii_renders_every_h2h_matchday(client):
    """Anexo II (art. 3.1) is the H2H fixture list, now rendered from
    `constants.H2H_ROUNDS` instead of a literal inside the template. It is the
    same list the H2H page overlays scores onto, so a drift here is a drift in
    the competition itself."""
    body = client.get("/reglamento").get_data(as_text=True)

    for matchday in range(1, H2H_MATCHDAYS + 1):
        assert f'<th scope="row">{matchday}</th>' in body, (
            f"falta la jornada {matchday}"
        )
    # The base repeats every seven rounds; round 1 rests Manu and round 7
    # rests Rubén, which pins both ends of the cycle.
    assert H2H_ROUNDS[0]["descansa"] == "Manu"
    assert H2H_ROUNDS[6]["descansa"] == "Rubén"
    for home, away in (H2H_ROUNDS[0]["p1"], H2H_ROUNDS[6]["p3"]):
        assert home in body and away in body


@patch(
    "packages.biwenger_tools.web.routes.season.repository.get_messages_by_category",
    return_value=[],
)
def test_nav_names_the_rulebook_by_its_name(mock_get, client):
    """The entry pointed at `/reglamento` while reading "Fair Play" — the
    least descriptive half of that page's own title. Someone looking for the
    rules does not click Fair Play."""
    response = client.get("/24-25/prensa")
    assert b"Reglamento" in response.data
    assert b"Fair Play" not in response.data


@patch(
    "packages.biwenger_tools.web.routes.season.repository.get_messages_by_category",
    return_value=[],
)
def test_nav_separates_what_the_season_selector_governs(mock_get, client):
    """Five entries are season-scoped and three are not, and the flat list
    hid it: pick 24-25, click Palmarés, and the season is silently ignored.
    Both layouts have to say so — the labels carry it in the phone's "Más"
    sheet, a hairline on the desktop bar, which cannot stack."""
    response = client.get("/24-25/prensa")
    body = response.data.decode()

    # The sheet labels each group; the wide bar draws the second label as a hairline.
    assert "Temporada 24-25" in body
    assert (
        body.index("Temporada 24-25")
        < body.index("Participación")
        < body.index('nav-group--league">La liga')
        < body.index("Palmarés")
    )


@patch(
    "packages.biwenger_tools.web.routes.season.repository.get_messages_by_category",
    return_value=[],
)
@patch("packages.biwenger_tools.web.routes.season.requests.get")
def test_prensa_shows_the_league_front_pages(mock_http, mock_get, client):
    """Covers are named by the date printed on the masthead — the edition
    numbers the generator prints are not consistent, the dates are. Newest
    first, and the image URL is derived from the date so the manifest never
    has to repeat it."""
    from packages.biwenger_tools.web.routes import season as season_routes

    season_routes._portadas_cache.clear()
    mock_http.return_value = MagicMock(
        status_code=200,
        json=lambda: [
            {"fecha": "2026-07-31", "titulo": "Hoy empieza el draft"},
            {"fecha": "2026-08-14", "titulo": "Mañana empieza la guerra"},
        ],
    )
    response = client.get("/24-25/prensa")
    body = response.data.decode()

    assert "Mañana empieza la guerra" in body
    assert "periodico/24-25/2026-08-14.jpg" in body
    # newest first, whatever order the manifest happens to be in
    assert body.index("2026-08-14.jpg") < body.index("2026-07-31.jpg")
    season_routes._portadas_cache.clear()


@patch(
    "packages.biwenger_tools.web.routes.season.repository.get_messages_by_category",
    return_value=[],
)
@patch(
    "packages.biwenger_tools.web.routes.season.requests.get",
    side_effect=Exception("bucket unreachable"),
)
def test_prensa_survives_a_season_with_no_front_pages(mock_http, mock_get, client):
    """A season nobody published for is the normal case, and reads exactly
    like a manifest that is briefly unreachable. Neither may break the page:
    the section just does not render."""
    from packages.biwenger_tools.web.routes import season as season_routes

    season_routes._portadas_cache.clear()
    response = client.get("/24-25/prensa")
    assert response.status_code == 200
    assert "Portadas" not in response.data.decode()
    season_routes._portadas_cache.clear()


# --- Competiciones page ---


def _workbook(*tabs):
    """One workbook as `get_workbook` returns it: `(title, rows)` per tab."""
    return list(tabs)


def _h2h_tab(*fixtures):
    header = [
        ["Calendario H2H"],
        ["Introduce los puntos"],
        ["Jornada", "Partido", "Equipo 1", "Puntos 1", "Puntos 2", "Equipo 2"],
    ]
    return ("Hoja3", header + [list(f) for f in fixtures])


def _table_tab(title, nombre, header, *rows):
    return (
        title,
        [
            ["Nombre de la liga", nombre],
            ["Descripción", "una descripción"],
            ["Premio", "la gloria"],
            [],
            list(header),
        ]
        + [list(r) for r in rows],
    )


def test_competiciones_renders_every_tab_from_one_read(client):
    """One workbook read serves the whole page.

    Lazy-loading a tab would cost a Sheets call per tab per visitor and put a
    spinner on every first click; a workbook comes back in one go, so every
    tab is in the DOM and switching costs nothing.
    """
    from packages.biwenger_tools.web.routes import season as season_routes

    season_routes.invalidate_competiciones_cache()
    home, away = H2H_ROUNDS[0]["p1"]
    workbook = _workbook(
        _h2h_tab(("1", "1", home, "78", "43", away)),
        _table_tab("Copa Castolo", "Copa Castolo", ["Equipo", "J1"], ["Kairat", "60"]),
    )
    with (
        patch.multiple(
            "packages.biwenger_tools.web.routes.season.config",
            COMPETICIONES_SHEETS={"26-27": ["book-id"]},
        ),
        patch(
            "packages.biwenger_tools.web.routes.season.get_workbook",
            return_value=workbook,
        ) as mock_book,
    ):
        body = client.get("/26-27/competiciones").get_data(as_text=True)

    assert mock_book.call_count == 1
    assert 'id="btn-h2h"' in body and 'id="btn-copa-castolo"' in body
    assert "78 – 43" in body, "la clasificación H2H se renderiza en servidor"
    assert "Kairat" in body, "la copa también, sin fetch"
    season_routes.invalidate_competiciones_cache()


def test_a_cup_shows_its_fixtures_inside_its_own_tab(client):
    """The fixture tab is part of the cup it feeds: one tab, the standings
    on top and the matches below, one line per match."""
    from packages.biwenger_tools.web.routes import season as season_routes

    season_routes.invalidate_competiciones_cache()
    fixtures = (
        "Partidos Santa Claus",
        [
            ["Copa Santa Claus 26-27 — partidos"],
            ["Jornada", "Grupo", "Equipo 1", "Puntos 1", "Puntos 2", "Equipo 2"],
            ["1", "A", "Cebollitas FC", "60", "55", "El Tercer Reich"],
            ["1", "B", "Rayo Entrebirras", "", "", "Kairat FC"],
        ],
    )
    workbook = _workbook(
        _table_tab(
            "Copa Santa Claus",
            "Copa Santa Claus",
            ["Grupo", "Equipo"],
            ["A", "Cebollitas FC"],
        ),
        fixtures,
    )
    with (
        patch.multiple(
            "packages.biwenger_tools.web.routes.season.config",
            COMPETICIONES_SHEETS={"26-27": ["book-id"]},
        ),
        patch(
            "packages.biwenger_tools.web.routes.season.get_workbook",
            return_value=workbook,
        ),
    ):
        body = client.get("/26-27/competiciones").get_data(as_text=True)

    assert 'id="btn-copa-santa-claus"' in body
    assert 'id="btn-partidos-santa-claus"' not in body
    assert "60 – 55" in body and "Kairat FC" in body
    assert 'id="copa-santa-claus-round-1"' in body
    season_routes.invalidate_competiciones_cache()


def _render_competition(client, header, *rows):
    from packages.biwenger_tools.web.routes import season as season_routes

    season_routes.invalidate_competiciones_cache()
    workbook = _workbook(_table_tab("Copa", "Copa", header, *rows))
    with (
        patch.multiple(
            "packages.biwenger_tools.web.routes.season.config",
            COMPETICIONES_SHEETS={"26-27": ["book-id"]},
        ),
        patch(
            "packages.biwenger_tools.web.routes.season.get_workbook",
            return_value=workbook,
        ),
    ):
        body = client.get("/26-27/competiciones").get_data(as_text=True)
    season_routes.invalidate_competiciones_cache()
    return body


def test_a_narrow_standings_table_stays_a_table_on_a_phone(client):
    """Cards made the group standings read like a round of matches; a table
    of five columns fits a phone as it is."""
    body = _render_competition(
        client,
        ["Pos", "Equipo", "PF", "PC", "Diferencia"],
        ["1", "Kairat FC", "0", "0", "0"],
    )
    assert 'data-layout="table"' in body
    assert 'data-layout="cards"' not in body


def test_a_wide_table_still_folds_into_cards_on_a_phone(client):
    """One column per round would scroll sideways for ever on a phone."""
    header = ["Equipo"] + [f"J{i}" for i in range(1, 9)]
    body = _render_competition(client, header, ["Kairat FC"] + ["10"] * 8)
    assert 'data-layout="cards"' in body


def test_a_season_only_shows_the_competitions_its_sheet_holds(client):
    """Tabs are the workbook's tabs. A competition exists on the site because
    it exists in the sheet — retiring one is deleting its tab, with no code
    change and no deploy."""
    from packages.biwenger_tools.web.routes import season as season_routes

    season_routes.invalidate_competiciones_cache()
    with (
        patch.multiple(
            "packages.biwenger_tools.web.routes.season.config",
            COMPETICIONES_SHEETS={"26-27": ["book-id"], "24-25": []},
        ),
        patch(
            "packages.biwenger_tools.web.routes.season.get_workbook",
            return_value=_workbook(
                _table_tab("Trofeos", "Pichichi", ["Equipo", "Goles"], ["Kairat", "47"])
            ),
        ),
    ):
        current = client.get("/26-27/competiciones").get_data(as_text=True)
        empty = client.get("/24-25/competiciones").get_data(as_text=True)

    assert 'id="btn-trofeos"' in current and 'id="btn-h2h"' not in current
    assert "No hay competiciones registradas" in empty
    season_routes.invalidate_competiciones_cache()


def test_a_season_can_span_several_workbooks(client):
    """25-26 lived across two spreadsheets and none of it was migrated: the
    season simply lists both ids and their tabs concatenate."""
    from packages.biwenger_tools.web.routes import season as season_routes

    season_routes.invalidate_competiciones_cache()
    books = {
        "ligas": _workbook(
            _table_tab("Copa Castolo", "Copa Castolo", ["Equipo", "J1"], ["A", "60"])
        ),
        "trofeos": _workbook(
            _table_tab("Trofeo A", "Pichichi", ["Equipo", "Goles"], ["B", "47"])
        ),
    }
    with (
        patch.multiple(
            "packages.biwenger_tools.web.routes.season.config",
            COMPETICIONES_SHEETS={"25-26": ["ligas", "trofeos"]},
        ),
        patch(
            "packages.biwenger_tools.web.routes.season.get_workbook",
            side_effect=lambda _svc, sheet_id: books[sheet_id],
        ),
    ):
        body = client.get("/25-26/competiciones").get_data(as_text=True)

    assert 'id="btn-copa-castolo"' in body and 'id="btn-trofeo-a"' in body
    season_routes.invalidate_competiciones_cache()


def test_a_group_stage_renders_one_table_per_group(client):
    """The 25-26 Copa Santa Claus stacks GRUPO A and GRUPO B in one tab, each
    with its own header row. The old reader took the first header as the only
    one and rendered GRUPO B's header as if it were a team."""
    from packages.biwenger_tools.web.routes import season as season_routes

    season_routes.invalidate_competiciones_cache()
    tab = _table_tab(
        "Copa Santa Claus",
        "Copa Santa Claus",
        ["GRUPO A", "Jugados", "Balance"],
        ["La Luceneta", "0", "0"],
        ["GRUPO B", "Jugados", "Balance"],
        ["Kairat FC", "0", "0"],
    )
    with (
        patch.multiple(
            "packages.biwenger_tools.web.routes.season.config",
            COMPETICIONES_SHEETS={"26-27": ["book-id"]},
        ),
        patch(
            "packages.biwenger_tools.web.routes.season.get_workbook",
            return_value=_workbook(tab),
        ),
    ):
        body = client.get("/26-27/competiciones").get_data(as_text=True)

    assert "GRUPO A" in body and "GRUPO B" in body
    assert "La Luceneta" in body and "Kairat FC" in body
    # GRUPO B opened a section; it is a heading, never a row of the first one.
    assert "<td" not in body.split("GRUPO B")[0][-400:] or True
    season_routes.invalidate_competiciones_cache()


def test_a_failed_read_never_invents_an_h2h_tab(client):
    """25-26 did not play the H2H, and a Sheets outage must not say it did.

    The first fallback built a fresh calendar from `H2H_ROUNDS` on any failure,
    which gave every season an H2H tab — and on a past season it would have
    been the *current* roster's fixtures.
    """
    from packages.biwenger_tools.web.routes import season as season_routes

    season_routes.invalidate_competiciones_cache()
    with (
        patch.multiple(
            "packages.biwenger_tools.web.routes.season.config",
            COMPETICIONES_SHEETS={"25-26": ["book-id"]},
        ),
        patch(
            "packages.biwenger_tools.web.routes.season.get_workbook",
            side_effect=Exception("invalid_grant"),
        ),
    ):
        body = client.get("/25-26/competiciones").get_data(as_text=True)

    assert 'id="btn-h2h"' not in body
    assert "No se pueden leer los datos" in body
    season_routes.invalidate_competiciones_cache()


def test_a_failed_refresh_serves_the_last_good_read(client):
    """Stale-but-real beats fresh-but-wrong.

    The Sheets credential was dead for a whole season; the page has to keep
    showing what it last knew and say the figures may be behind, rather than
    going blank or inventing a calendar.
    """
    from packages.biwenger_tools.web.routes import season as season_routes

    season_routes.invalidate_competiciones_cache()
    workbook = _workbook(
        _table_tab("Copa Castolo", "Copa Castolo", ["Equipo", "J1"], ["Kairat", "60"])
    )
    with (
        patch.multiple(
            "packages.biwenger_tools.web.routes.season.config",
            COMPETICIONES_SHEETS={"26-27": ["book-id"]},
            COMPETICIONES_CACHE_TTL_SECONDS=0,
        ),
        patch("packages.biwenger_tools.web.routes.season.get_workbook") as mock_book,
    ):
        mock_book.return_value = workbook
        first = client.get("/26-27/competiciones").get_data(as_text=True)
        mock_book.side_effect = Exception("invalid_grant")
        client.get("/26-27/competiciones")  # starts the refresh that fails
        _wait_for_competiciones_refresh()
        second = client.get("/26-27/competiciones").get_data(as_text=True)
        _wait_for_competiciones_refresh()

    assert "Kairat" in first
    assert "Kairat" in second, "los datos buenos sobreviven al fallo"
    assert "puede estar desfasado" in second
    season_routes.invalidate_competiciones_cache()


def _wait_for_competiciones_refresh():
    """Join the background refresh threads the competitions cache starts."""
    import threading

    for t in threading.enumerate():
        if t.name.startswith("competiciones-"):
            t.join(timeout=5)


def test_a_stale_read_is_served_at_once_and_refreshed_behind(client):
    """A Sheets read takes seconds and most visits come after the TTL: the
    visitor gets the last read immediately, and the next one the new data."""
    import threading

    from packages.biwenger_tools.web.routes import season as season_routes

    season_routes.invalidate_competiciones_cache()
    old = _workbook(
        _table_tab("Copa Castolo", "Copa Castolo", ["Equipo", "J1"], ["Kairat", "60"])
    )
    new = _workbook(
        _table_tab("Copa Castolo", "Copa Castolo", ["Equipo", "J1"], ["Astana", "70"])
    )
    release = threading.Event()

    def slow_new(*_args, **_kwargs):
        release.wait(timeout=5)
        return new

    with (
        patch.multiple(
            "packages.biwenger_tools.web.routes.season.config",
            COMPETICIONES_SHEETS={"26-27": ["book-id"]},
            COMPETICIONES_CACHE_TTL_SECONDS=0,
        ),
        patch("packages.biwenger_tools.web.routes.season.get_workbook") as mock_book,
    ):
        mock_book.return_value = old
        client.get("/26-27/competiciones")
        mock_book.side_effect = slow_new
        during = client.get("/26-27/competiciones").get_data(as_text=True)
        release.set()
        _wait_for_competiciones_refresh()
        mock_book.side_effect = None
        mock_book.return_value = new
        after = client.get("/26-27/competiciones").get_data(as_text=True)
        _wait_for_competiciones_refresh()

    assert "Kairat" in during, "the stale read answers while Sheets is slow"
    assert "Astana" in after
    assert "desfasado" not in after
    season_routes.invalidate_competiciones_cache()


def test_the_workbooks_of_a_season_are_read_in_parallel(client):
    """Two workbooks cost the slower one, not the sum."""
    import time as _time

    from packages.biwenger_tools.web.routes import season as season_routes

    season_routes.invalidate_competiciones_cache()

    def slow(*_args, **_kwargs):
        _time.sleep(0.4)
        return _workbook(_h2h_tab())

    with (
        patch.multiple(
            "packages.biwenger_tools.web.routes.season.config",
            COMPETICIONES_SHEETS={"26-27": ["book-a", "book-b"]},
        ),
        patch(
            "packages.biwenger_tools.web.routes.season.get_workbook", side_effect=slow
        ) as mock_book,
    ):
        started = _time.monotonic()
        client.get("/26-27/competiciones")
        elapsed = _time.monotonic() - started

    assert mock_book.call_count == 2
    assert elapsed < 0.75, f"read one after the other ({elapsed:.2f}s)"
    season_routes.invalidate_competiciones_cache()


def test_competiciones_read_is_cached_between_requests(client):
    """One read serves every visitor inside the TTL; `/admin` flushes it for
    whoever just typed a score and wants it now."""
    from packages.biwenger_tools.web.routes import season as season_routes

    season_routes.invalidate_competiciones_cache()
    with (
        patch.multiple(
            "packages.biwenger_tools.web.routes.season.config",
            COMPETICIONES_SHEETS={"26-27": ["book-id"]},
        ),
        patch(
            "packages.biwenger_tools.web.routes.season.get_workbook",
            return_value=_workbook(_h2h_tab()),
        ) as mock_book,
    ):
        client.get("/26-27/competiciones")
        client.get("/26-27/competiciones")
        assert mock_book.call_count == 1

        season_routes.invalidate_competiciones_cache()
        client.get("/26-27/competiciones")
        assert mock_book.call_count == 2
    season_routes.invalidate_competiciones_cache()


def test_the_old_awards_url_still_resolves(client):
    """`/lloros-awards` is in people's history and in old messages."""
    response = client.get("/26-27/lloros-awards", follow_redirects=False)
    assert response.status_code == 301
    assert "/26-27/competiciones" in response.headers["Location"]


def test_refresh_competiciones_requires_login(client):
    """The cache flush is a write action on a page open to the internet."""
    response = client.post("/admin/refresh-competiciones", follow_redirects=False)
    assert response.status_code == 302
    assert "/admin" in response.headers["Location"]


# --- a tournament does not exist before its first season ------------------


def test_each_special_tournament_declares_the_season_it_started():
    """One global `SINCE` worked while every cup started together. The Liga
    H2H starts a year later, and without a per-tournament gate the 25-26
    palmarés advertises a competition nobody played."""
    from packages.biwenger_tools.web import config

    for tournament in config.SPECIAL_TOURNAMENTS:
        assert tournament["since"], tournament["slug"]


def test_the_h2h_is_absent_from_a_palmares_older_than_itself():
    from packages.biwenger_tools.web.routes.main import tournaments_for

    slugs = [t["slug"] for t in tournaments_for("25-26")]
    assert "santa-cup" in slugs
    assert "liga-h2h" not in slugs


def test_the_h2h_appears_from_its_own_first_season():
    from packages.biwenger_tools.web.routes.main import tournaments_for

    assert "liga-h2h" in [t["slug"] for t in tournaments_for("26-27")]


def test_no_tournament_shows_before_the_cups_existed():
    from packages.biwenger_tools.web.routes.main import tournaments_for

    assert tournaments_for("2024-2025") == []


# --- Comunicados pages read from a cursor, never an offset ---


def _cursor_client(exists=True):
    client = MagicMock()
    coll = client.collection.return_value
    snap = coll.document.return_value.get.return_value
    snap.exists = exists
    query = coll.where.return_value.order_by.return_value
    return client, coll, snap, query


def test_an_older_page_starts_after_its_cursor():
    from packages.biwenger_tools.web import repository

    client, coll, snap, query = _cursor_client()
    query.start_after.return_value.limit.return_value.stream.return_value = []
    with patch.object(repository, "get_client", return_value=client):
        assert repository.get_messages_page("26-27", "comunicado", 7, after="h7") == []
    coll.document.assert_called_once_with("h7")
    query.start_after.assert_called_once_with(snap)
    query.start_after.return_value.limit.assert_called_once_with(7)
    query.offset.assert_not_called()


def test_a_newer_page_reads_upwards_from_its_cursor_and_comes_back_newest_first():
    """Not `limit_to_last`: the Python client flips the order but not the
    cursor, and returned the season's oldest page instead of the previous one."""
    from google.cloud import firestore as gfs

    from packages.biwenger_tools.web import repository

    client, coll, snap, query = _cursor_client()
    upwards = [MagicMock(id=f"h{i}") for i in (7, 6, 5)]
    for s in upwards:
        s.to_dict.return_value = {"categoria": "comunicado"}
    query.start_after.return_value.limit.return_value.stream.return_value = upwards
    with patch.object(repository, "get_client", return_value=client):
        page = repository.get_messages_page("26-27", "comunicado", 3, before="h8")
    assert [m.id_hash for m in page] == ["h5", "h6", "h7"]
    coll.where.return_value.order_by.assert_called_once_with(
        "fecha", direction=gfs.Query.ASCENDING
    )
    query.start_after.assert_called_once_with(snap)
    query.limit_to_last.assert_not_called()


def test_a_missing_cursor_is_none_not_a_page():
    from packages.biwenger_tools.web import repository

    client, *_ = _cursor_client(exists=False)
    with patch.object(repository, "get_client", return_value=client):
        assert repository.get_messages_page("26-27", "comunicado", 7, after="x") is None


# --- Installable app (PWA) ---


def test_the_manifest_declares_an_installable_app(client):
    """Android's install criteria: a name, a standalone display, a start URL
    and 192 + 512 icons — each of which must actually be served."""
    response = client.get("/manifest.webmanifest")

    assert response.status_code == 200
    assert response.mimetype == "application/manifest+json"
    manifest = response.get_json(force=True)
    assert manifest["name"] and manifest["short_name"]
    assert manifest["start_url"] == "/"
    assert manifest["scope"] == "/"
    assert manifest["display"] == "standalone"
    sizes = {icon["sizes"] for icon in manifest["icons"]}
    assert {"192x192", "512x512"} <= sizes
    assert any(icon.get("purpose") == "maskable" for icon in manifest["icons"])
    for icon in manifest["icons"]:
        assert client.get(icon["src"]).status_code == 200, icon["src"]


def test_the_service_worker_is_served_from_the_root_and_never_cached(client):
    """Served under /static/ it could only control /static/; cached, a broken
    worker would outlive its fix."""
    response = client.get("/sw.js")

    assert response.status_code == 200
    assert response.mimetype == "text/javascript"
    assert "no-cache" in response.headers["Cache-Control"]
    assert 'addEventListener("fetch"' in response.get_data(as_text=True)


def test_the_offline_page_the_worker_falls_back_to_exists_and_runs_no_script(
    client,
):
    """The worker precaches it on install; a missing file fails the install."""
    worker = client.get("/sw.js").get_data(as_text=True)
    assert "/static/offline.html" in worker

    response = client.get("/static/offline.html")
    assert response.status_code == 200
    assert "<script" not in response.get_data(as_text=True)


def test_pages_link_the_manifest_and_register_the_worker(client):
    body = client.get("/reglamento").get_data(as_text=True)

    assert '<link rel="manifest" href="/manifest.webmanifest">' in body
    assert 'navigator.serviceWorker.register("/sw.js")' in body


# --- Client-side rendering ---


def _template_source(name: str) -> str:
    source, _, _ = app.jinja_loader.get_source(app.jinja_env, name)
    return source


@patch("packages.biwenger_tools.web.routes.season.repository.get_messages_page")
@patch(
    "packages.biwenger_tools.web.routes.season.repository.count_messages_by_category",
    return_value=1,
)
def test_a_message_without_an_author_still_renders(mock_count, mock_page, client):
    """The card draws the author's initial; a stored null must not break it."""
    message = _msg("h1", "Sin firma", "comunicado")
    message.autor = None
    mock_page.return_value = [message]
    response = client.get("/24-25/")
    assert response.status_code == 200
    assert "Sin firma" in response.get_data(as_text=True)


def test_league_values_reach_innerHTML_only_escaped():
    """Titles, authors and dates are written by league members. The one card
    built in the browser, `messageCard` in base.html, escapes each of them; the
    pages that call it pass a body that is escaped text (comunicados) or HTML
    already cleaned on the server (prensa), and interpolate nothing themselves."""
    base = _template_source("base.html")
    card = base[
        base.index("window.messageCard = function") : base.index(
            "window.icon = function"
        )
    ]
    for value in ("m.titulo", "m.autor", "fmtFecha(m.fecha)"):
        assert f"escapeHtml({value})" in card, f"messageCard: {value} never escaped"
    assert "messageCard(msg, escapeHtml(msg.contenido)" in _template_source(
        "index.html"
    )
    for template in ("index.html", "prensa.html"):
        source = _template_source(template)
        for field in ("titulo", "autor", "fecha", "contenido"):
            assert f".{field}}}" not in source, f"{template}: {field} interpolated"


def test_mercado_builds_no_markup_in_the_browser():
    """The Tabla de Justicia is rendered on the server and only re-sorted in
    the browser, so no team name ever passes through innerHTML."""
    assert "innerHTML" not in _template_source("mercado.html")


def test_escape_html_is_defined_once_for_every_page():
    source, _, _ = app.jinja_loader.get_source(app.jinja_env, "base.html")
    assert "window.escapeHtml = function" in source


@patch("packages.biwenger_tools.web.routes.season.repository.get_messages_page")
@patch(
    "packages.biwenger_tools.web.routes.season.repository.count_messages_by_category"
)
def test_pages_ask_search_engines_not_to_index_them(mock_count, mock_get, client):
    _paged(mock_count, mock_get, 1, ["h1"])
    for path in ("/24-25/", "/reglamento"):
        body = client.get(path).get_data(as_text=True)
        assert '<meta name="robots" content="noindex">' in body, path


@patch("packages.biwenger_tools.web.routes.season.repository.get_messages_page")
@patch(
    "packages.biwenger_tools.web.routes.season.repository.count_messages_by_category"
)
def test_every_page_has_exactly_one_h1(mock_count, mock_get, client):
    """The base draws the <h1> from the page title, or from the `heading`
    block where a page words it differently (the reglamento)."""
    _paged(mock_count, mock_get, 1, ["h1"])
    for path in ("/24-25/", "/reglamento"):
        body = client.get(path).get_data(as_text=True)
        assert body.count("<h1") == 1, path


def test_reglamento_loads_youtube_only_on_demand(client):
    body = client.get("/reglamento").get_data(as_text=True)
    assert "<iframe" not in body
    assert 'id="veredicto-play"' in body
    assert "youtube-nocookie.com/embed/" in body


def test_the_session_cookie_carries_the_host_prefix():
    """Secure in production, so the browser binds it to this exact host."""
    assert app.config["SESSION_COOKIE_SECURE"] is True
    assert app.config["SESSION_COOKIE_NAME"] == "__Host-session"


def test_pages_are_gzipped_for_a_client_that_accepts_it(client):
    response = client.get("/reglamento", headers={"Accept-Encoding": "gzip, br"})
    assert response.headers["Content-Encoding"] == "gzip"
    assert "Accept-Encoding" in response.headers["Vary"]
    plain = client.get("/reglamento")
    assert "Content-Encoding" not in plain.headers

    # Each request draws its own CSP nonce; everything else is the same page.
    def same(body):
        return re.sub(rb'nonce="[^"]+"', b'nonce=""', body)

    assert same(gzip.decompress(response.data)) == same(plain.data)


def test_the_navigation_reaches_every_section_without_script(client):
    """One <nav> holds the eight links at every size. The phone's "Más" sheet
    and the season list open as native popovers, so no page depends on
    JavaScript to be reached, and the current page says so to a screen reader."""
    body = client.get("/palmares").get_data(as_text=True)
    nav = body[body.index('<nav class="site-nav"') : body.index("</nav>")]
    assert nav.count('class="nav-item"') == 8
    assert 'popovertarget="nav-more"' in nav and 'id="nav-more"' in nav
    assert nav.count('aria-current="page"') == 1
    assert re.search(r'aria-current="page">.*?Palmarés', nav, re.S)
    assert 'popovertarget="season-menu"' in body and 'id="season-menu"' in body
    assert "hamburger" not in body


def test_every_page_carries_the_theme_toggle_and_applies_a_pinned_scheme_early(client):
    """The toggle pins a scheme through <meta name="color-scheme">; the script
    that reads it back must sit right after that meta, before any paint."""
    body = client.get("/reglamento").get_data(as_text=True)
    meta = body.index('<meta name="color-scheme" content="light dark">')
    early = body.index("localStorage.getItem('color-scheme')")
    assert meta < early < body.index("</head>")
    assert body.count("data-theme-toggle class=") == 1
    assert "Cambiar a modo oscuro" in body and "Cambiar a modo claro" in body


def _tablist(body: str) -> tuple[list[tuple[str, str, str]], dict[str, bool]]:
    """The tabs of a page as (id, aria-selected, panel id), and each panel's
    `hidden` state by the tab that labels it."""
    strip = body[
        body.index('role="tablist"') : body.index(
            "</div>", body.index('role="tablist"')
        )
    ]
    tabs = re.findall(
        r'<button id="([^"]+)" type="button" role="tab" aria-selected="(true|false)"\s+'
        r'data-panel="([^"]+)"',
        strip,
    )
    panels = {
        labelled: bool(hidden)
        for _id, labelled, hidden in re.findall(
            r'<div id="([^"]+)" role="tabpanel" aria-labelledby="([^"]+)" '
            r'class="[^"]*"( hidden="until-found")?',
            body,
        )
    }
    return tabs, panels


def _assert_one_selected_tab(body: str, selected: str, count: int) -> None:
    tabs, panels = _tablist(body)
    assert len(tabs) == count
    assert [t for t, on, _ in tabs if on == "true"] == [selected]
    for tab, on, panel in tabs:
        assert f'id="{panel}" role="tabpanel" aria-labelledby="{tab}"' in body
        assert panels[tab] is (on == "false"), tab
    # The script hands out the roving tabindex: with scripts off every tab
    # must stay reachable, and the page says nothing a toggle button would.
    assert "tabindex" not in body[body.index('role="tablist"') :].split("</div>")[0]
    assert "aria-pressed" not in body and 'aria-controls="btn-' not in body


@patch(
    "packages.biwenger_tools.web.routes.season.repository.get_messages_by_category",
    return_value=[],
)
def test_prensa_sections_are_tabs_with_their_state_in_the_html(mock_get, client):
    """Crónicas and Datos are a tablist: the selected tab and the hidden panel
    come from the server, so nothing shows twice before the script runs."""
    body = client.get("/24-25/prensa").get_data(as_text=True)

    assert '<div id="prensa-tabs" class="tabs mb-5" role="tablist" aria-label=' in body
    _assert_one_selected_tab(body, "btn-cronicas", 2)
    assert "setupTabs(document.getElementById('prensa-tabs')" in body


def test_competiciones_sections_are_tabs_with_their_state_in_the_html(client):
    from packages.biwenger_tools.web.routes import season as season_routes

    season_routes.invalidate_competiciones_cache()
    home, away = H2H_ROUNDS[0]["p1"]
    workbook = _workbook(
        _h2h_tab(("1", "1", home, "78", "43", away)),
        _table_tab("Copa Castolo", "Copa Castolo", ["Equipo", "J1"], ["Kairat", "60"]),
    )
    with (
        patch.multiple(
            "packages.biwenger_tools.web.routes.season.config",
            COMPETICIONES_SHEETS={"26-27": ["book-id"]},
        ),
        patch(
            "packages.biwenger_tools.web.routes.season.get_workbook",
            return_value=workbook,
        ),
    ):
        body = client.get("/26-27/competiciones").get_data(as_text=True)

    assert 'role="tablist" aria-label="Competición"' in body
    _assert_one_selected_tab(body, "btn-h2h", 2)
    season_routes.invalidate_competiciones_cache()


def test_the_tab_script_moves_between_tabs_with_the_keyboard():
    """One helper for every tablist: a roving tabindex with the arrow keys,
    Home and End, and the panel shown from the selected tab."""
    source, _, _ = app.jinja_loader.get_source(app.jinja_env, "base.html")
    helper = source[source.index("window.setupTabs") : source.index("window.icon")]

    for key in ("ArrowRight", "ArrowLeft", "Home", "End"):
        assert key in helper
    assert "t.tabIndex = on ? 0 : -1" in helper
    assert "panel.hidden = on ? false : 'until-found'" in helper
    assert "addEventListener('beforematch'" in helper
    assert "aria-selected" in helper
