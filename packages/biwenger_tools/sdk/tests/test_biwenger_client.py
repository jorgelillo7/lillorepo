from unittest.mock import patch

import pytest
import requests
import requests_mock

from packages.biwenger_tools.sdk.biwenger import (
    ALL_PLAYERS_DATA_URL,
    MARKET_URL,
    SOFASCORE_SCORE_ID,
    BiwengerClient,
    BiwengerError,
    admin_transfers_url,
    clausulazos_url,
    league_board_all_url,
    league_board_url,
)

from .constants import (
    TEST_ACCOUNT_URL,
    TEST_EMAIL,
    TEST_LEAGUE_ID,
    TEST_LEAGUE_USERS_URL,
    TEST_LINEUP_URL,
    TEST_LOGIN_URL,
    TEST_MANAGER_SQUAD_URL_TEMPLATE,
    TEST_MARKET_URL,
    TEST_OFFERS_URL,
    TEST_PASSWORD,
    TEST_PLAYERS_DATA_URL,
)


def test_authentication_success(biwenger_client_authenticated):
    """
    Verifica que el cliente se autentica correctamente y obtiene el user_id.
    El fixture 'biwenger_client_authenticated' ya realiza la autenticación,
    por lo que solo se necesitan las aserciones.
    """
    client = biwenger_client_authenticated
    assert client.user_id == 98765
    assert client.session.headers["X-League"] == "123456"
    assert client.session.headers["X-User"] == "98765"


def test_get_league_users(biwenger_client_authenticated, load_json_fixture):
    """Parses the standings into id→name and drops every excluded id — the
    fixture includes an account (13945871) the caller asks to leave out."""
    client = biwenger_client_authenticated
    with requests_mock.Mocker() as m:
        # Carga la respuesta de usuarios desde el archivo JSON
        mock_response = load_json_fixture("league_users.json")
        m.get(TEST_LEAGUE_USERS_URL, json=mock_response, status_code=200)

        user_map = client.get_league_users(TEST_LEAGUE_USERS_URL, frozenset({13945871}))
        expected_map = {
            1: "Farolillo Oracle United",
            2: "Rayo Entrebirras",
            3: "#NOALOSCLAUSULAZOS",
        }
        assert user_map == expected_map
        assert 13945871 not in user_map


def test_get_league_users_excluding_nobody_returns_everyone(
    biwenger_client_authenticated, load_json_fixture
):
    """The scraper needs the full map — author resolution and participación
    must still see accounts that do not compete."""
    client = biwenger_client_authenticated
    with requests_mock.Mocker() as m:
        mock_response = load_json_fixture("league_users.json")
        m.get(TEST_LEAGUE_USERS_URL, json=mock_response, status_code=200)

        user_map = client.get_league_users(TEST_LEAGUE_USERS_URL, frozenset())
        assert user_map[13945871] == "Reportajes Lloriquin"
        assert len(user_map) == 4


def test_authentication_raises_when_login_returns_no_token():
    """Login response without a token field must raise; we don't want to silently
    proceed with an unauthenticated session."""
    with requests_mock.Mocker() as m:
        m.post(TEST_LOGIN_URL, json={"foo": "bar"}, status_code=200)
        with pytest.raises(BiwengerError, match="no token received"):
            BiwengerClient(
                TEST_EMAIL,
                TEST_PASSWORD,
                TEST_LOGIN_URL,
                TEST_ACCOUNT_URL,
                TEST_LEAGUE_ID,
            )


def test_authentication_raises_when_user_not_in_league(load_json_fixture):
    """If the requested league_id is not in the account response, raise — the
    rest of the client assumes self.user_id is set."""
    with requests_mock.Mocker() as m:
        login_data = load_json_fixture("login_response.json")
        m.post(TEST_LOGIN_URL, json=login_data, status_code=200)
        # Account response with a different league_id than TEST_LEAGUE_ID
        m.get(
            TEST_ACCOUNT_URL,
            json={"data": {"leagues": [{"id": "999999", "user": {"id": 1}}]}},
            status_code=200,
        )
        with pytest.raises(BiwengerError, match="Could not find user ID for league"):
            BiwengerClient(
                TEST_EMAIL,
                TEST_PASSWORD,
                TEST_LOGIN_URL,
                TEST_ACCOUNT_URL,
                TEST_LEAGUE_ID,
            )


def test_get_all_players_data_map_json(
    biwenger_client_authenticated, load_json_fixture
):
    """Verifica que el método procesa una respuesta JSON de jugadores."""
    client = biwenger_client_authenticated
    with requests_mock.Mocker() as m:
        # Carga la respuesta de jugadores desde el archivo JSON
        players_data = load_json_fixture("all_players_data.json")
        m.get(TEST_PLAYERS_DATA_URL, json=players_data, status_code=200)

        players_map = client.get_all_players_data_map(TEST_PLAYERS_DATA_URL)
        assert len(players_map) == 2
        assert players_map[1001]["name"] == "Yamal"


def test_get_all_players_data_map_jsonp(biwenger_client_authenticated):
    """Verifica que el método procesa una respuesta JSONP."""
    client = biwenger_client_authenticated
    with requests_mock.Mocker() as m:
        jsonp_string = (
            'jsonp_12345({"data": {"players": '
            '{"3": {"id": 3, "name": "Mbappé", "teamId": 3}}}}) '
        )
        m.get(TEST_PLAYERS_DATA_URL, text=jsonp_string, status_code=200)

        players_map = client.get_all_players_data_map(TEST_PLAYERS_DATA_URL)
        expected_map = {3: {"id": 3, "name": "Mbappé", "teamId": 3}}
        assert players_map == expected_map
        assert len(players_map) == 1


def test_a_payload_neither_json_nor_jsonp_fails_with_a_clear_error(
    biwenger_client_authenticated,
):
    """An HTML error page used to surface as `'NoneType' has no attribute 'group'`."""
    client = biwenger_client_authenticated
    with requests_mock.Mocker() as m:
        m.get(TEST_PLAYERS_DATA_URL, text="<html>Service Unavailable</html>")
        with pytest.raises(ValueError, match="neither JSON nor JSONP"):
            client.get_all_players_data_map(TEST_PLAYERS_DATA_URL)


def test_get_competition_maps_downloads_once(load_json_fixture):
    """Both maps come from a single request, and without a session.

    Asking for players and teams separately pulled the same ~550-player
    payload twice per market load; the endpoint is public, so no login is
    needed either.
    """
    with requests_mock.Mocker() as m:
        m.get(
            TEST_PLAYERS_DATA_URL,
            json=load_json_fixture("all_players_data.json"),
            status_code=200,
        )

        players_map, teams_map = BiwengerClient.get_competition_maps(
            TEST_PLAYERS_DATA_URL
        )

        assert m.call_count == 1
        assert players_map[1001]["name"] == "Yamal"
        assert isinstance(teams_map, dict)


def test_the_catalogue_is_asked_for_sofascore_points():
    """`score` picks the system `points` and `fitness` are reported in.

    Any id the competition has no base system for (a league's own custom
    scoring is one) comes back as every player on 0 points, which reads as a
    season of nothing. SofaScore is the system the projections are in.
    """
    assert f"score={SOFASCORE_SCORE_ID}" in ALL_PLAYERS_DATA_URL.split("?")[1].split(
        "&"
    )


def test_a_catalogue_with_no_points_anywhere_is_no_data_not_a_season_of_zeros():
    """Nobody on 0 points despite games played is a payload without a scoring
    system, so `points` is dropped rather than read as real zeros."""
    payload = {
        "data": {
            "players": {
                str(i): {"id": i, "points": 0, "playedHome": 3, "playedAway": 2}
                for i in (1, 2, 3)
            }
        }
    }
    with requests_mock.Mocker() as m:
        m.get(TEST_PLAYERS_DATA_URL, json=payload)
        players_map, _ = BiwengerClient.get_competition_maps(TEST_PLAYERS_DATA_URL)
    assert all(p["points"] is None for p in players_map.values())


def test_a_catalogue_with_points_is_left_alone():
    """A real 0 next to real scores is a real 0."""
    payload = {
        "data": {
            "players": {
                "1": {"id": 1, "points": 40, "playedHome": 3, "playedAway": 2},
                "2": {"id": 2, "points": 0, "playedHome": 1, "playedAway": 0},
            }
        }
    }
    with requests_mock.Mocker() as m:
        m.get(TEST_PLAYERS_DATA_URL, json=payload)
        players_map, _ = BiwengerClient.get_competition_maps(TEST_PLAYERS_DATA_URL)
    assert players_map[1]["points"] == 40 and players_map[2]["points"] == 0


def test_get_manager_squad(biwenger_client_authenticated, load_json_fixture):
    """Verifica que get_manager_squad devuelve la plantilla del mánager."""
    client = biwenger_client_authenticated
    with requests_mock.Mocker() as m:
        # Carga la respuesta de la plantilla desde el archivo JSON
        mock_response = load_json_fixture("manager_squad.json")
        m.get(TEST_MANAGER_SQUAD_URL_TEMPLATE.format(manager_id=1), json=mock_response)

        squad = client.get_manager_squad(TEST_MANAGER_SQUAD_URL_TEMPLATE, 1)
        assert len(squad) == 2
        assert squad[0]["name"] == "Yamal"
        assert squad[1]["id"] == 1002


def test_get_market_players(biwenger_client_authenticated, load_json_fixture):
    """Verifica que el método procesa correctamente una respuesta del mercado."""
    client = biwenger_client_authenticated
    with requests_mock.Mocker() as m:
        # Carga la respuesta del mercado desde el archivo JSON
        mock_response = load_json_fixture("market_players.json")
        m.get(TEST_MARKET_URL, json=mock_response, status_code=200)

        market_players = client.get_market_players(TEST_MARKET_URL)
        expected_list = [
            {"id": 2001, "name": "Yamal", "price": 20000000},
            {"id": 2002, "name": "Isco", "price": 7000000},
        ]
        assert market_players == expected_list
        assert len(market_players) == 2


def test_get_market_players_when_the_market_is_disabled(biwenger_client_authenticated):
    """A closed market answers 200 with a null payload, not an empty list.

    `.get("data", {})` returns None for a key that is present and null — the
    default only fires when the key is missing — so chaining `.get("sales")`
    off it raised AttributeError and turned `/teams` into a 500 after every
    squad photo had already been delivered.
    """
    client = biwenger_client_authenticated
    for payload in ({"data": None}, {"data": {"sales": None}}, {}):
        with requests_mock.Mocker() as m:
            m.get(TEST_MARKET_URL, json=payload, status_code=200)
            assert client.get_market_players(TEST_MARKET_URL) == []


# --- Paginators ---


def test_get_all_board_messages_single_page(biwenger_client_authenticated):
    """Single response shorter than `limit` ends pagination."""
    client = biwenger_client_authenticated
    client.get_board_messages = lambda url: {"data": [{"id": 1}, {"id": 2}, {"id": 3}]}
    seen_urls = []
    original = client.get_board_messages

    def spy(url):
        seen_urls.append(url)
        return original(url)

    client.get_board_messages = spy
    messages = client.get_all_board_messages("http://test.com")
    assert len(messages) == 3
    assert seen_urls == ["http://test.com&limit=200&offset=0"]


def test_get_all_board_messages_paginates(biwenger_client_authenticated):
    """Stops once a page is shorter than `limit`."""
    client = biwenger_client_authenticated
    pages = [
        {"data": [{"id": i} for i in range(200)]},
        {"data": [{"id": i} for i in range(200, 250)]},
        {"data": []},
    ]
    seen_urls = []

    def stub(url):
        seen_urls.append(url)
        return pages.pop(0)

    client.get_board_messages = stub
    messages = client.get_all_board_messages("http://test.com")
    assert len(messages) == 250
    assert seen_urls == [
        "http://test.com&limit=200&offset=0",
        "http://test.com&limit=200&offset=200",
    ]


def test_get_all_clausulazos_paginates(biwenger_client_authenticated):
    """Aggregates pages and returns a `{'data': [...]}` envelope."""
    client = biwenger_client_authenticated
    pages = [
        {"data": [{"date": i} for i in range(200)]},
        {"data": [{"date": i} for i in range(50)]},
    ]
    client.get_clausulazos = lambda url: pages.pop(0)
    result = client.get_all_clausulazos("http://api/board?type=transfer")
    assert len(result["data"]) == 250
    assert pages == []


def test_get_all_clausulazos_stops_on_empty(biwenger_client_authenticated):
    """Empty first response yields `{'data': []}`."""
    client = biwenger_client_authenticated
    calls = []

    def stub(url):
        calls.append(url)
        return {"data": []}

    client.get_clausulazos = stub
    result = client.get_all_clausulazos("http://api/board?type=transfer")
    assert result == {"data": []}
    assert len(calls) == 1


def test_get_account_state_cash_only(biwenger_client_authenticated, load_json_fixture):
    """Without squad+all_players, only cash is returned (max_bid=0)."""
    client = biwenger_client_authenticated
    with requests_mock.Mocker() as m:
        m.get(TEST_ACCOUNT_URL, json=load_json_fixture("account_response.json"))
        state = client.get_account_state()
    assert state == {"cash": 10_000_000, "max_bid": 0}


def test_get_account_state_computes_max_bid_with_squad_and_prices(
    biwenger_client_authenticated, load_json_fixture
):
    """max_bid = cash + 25% of squad_value (sum of player.price).

    Verified empirically against Biwenger's displayed "Puja máxima":
    12,972,212 € cash + 25% * 93,450,000 € squad = 36,334,712 € (matches
    Biwenger UI to the euro).
    """
    client = biwenger_client_authenticated
    squad = [{"id": 1}, {"id": 2}, {"id": 3}]
    all_players = {
        1: {"price": 20_000_000},
        2: {"price": 10_000_000},
        3: {"price": 5_000_000},
    }
    with requests_mock.Mocker() as m:
        m.get(TEST_ACCOUNT_URL, json=load_json_fixture("account_response.json"))
        state = client.get_account_state(squad=squad, all_players=all_players)
    # 35M squad value * 25% = 8.75M; cash 10M -> max_bid 18.75M
    assert state["cash"] == 10_000_000
    assert state["max_bid"] == 18_750_000


def test_get_account_state_handles_missing_prices(
    biwenger_client_authenticated, load_json_fixture
):
    """Players not present in all_players don't crash; they contribute 0."""
    client = biwenger_client_authenticated
    squad = [{"id": 1}, {"id": 999}]  # 999 not in lookup
    all_players = {1: {"price": 4_000_000}}
    with requests_mock.Mocker() as m:
        m.get(TEST_ACCOUNT_URL, json=load_json_fixture("account_response.json"))
        state = client.get_account_state(squad=squad, all_players=all_players)
    assert state["max_bid"] == 10_000_000 + 4_000_000 // 4  # cash + 1M


# --- place_market_bid ---


def test_place_market_bid_posts_offer_with_expected_body(
    biwenger_client_authenticated,
):
    """Body shape must be {to: null, type: "purchase", amount, requestedPlayers:[id]}.

    `to=None` is the marker for daily-market players (computer-owned);
    deviating from that shape would route the bid as a user-to-user offer.
    """
    client = biwenger_client_authenticated
    with requests_mock.Mocker() as m:
        m.post(
            TEST_OFFERS_URL,
            json={
                "status": 200,
                "data": {
                    "fromID": 1,
                    "toID": None,
                    "type": "purchase",
                    "amount": 8_480_000,
                    "id": 99,
                    "status": "waiting",
                },
            },
            status_code=200,
        )
        data = client.place_market_bid(
            player_id=20102, amount=8_480_000, offers_url=TEST_OFFERS_URL
        )

    assert data["id"] == 99
    assert data["status"] == "waiting"
    assert m.last_request.json() == {
        "to": None,
        "type": "purchase",
        "amount": 8_480_000,
        "requestedPlayers": [20102],
    }


def test_place_clausulazo_posts_offer_with_expected_body(
    biwenger_client_authenticated,
):
    """Clausulazo body shape: same `/offers` endpoint as bids, but
    `to=<seller_user_id>` (the current owner) and `type="clause"`.

    Response shape mirrors `place_market_bid` (data block has `fromID`,
    `toID`, `amount`, `type`, `status`, `id`).
    """
    client = biwenger_client_authenticated
    captured_response = {
        "status": 200,
        "data": {
            "fromID": 1372802,
            "type": "clause",
            "amount": 1_420_004,
            "created": 1779822946,
            "modified": 1779822946,
            "status": "processed",
            "toID": 12449616,
            "id": 1505330715,
        },
    }
    with requests_mock.Mocker() as m:
        m.post(TEST_OFFERS_URL, json=captured_response, status_code=200)
        data = client.place_clausulazo(
            player_id=99999,
            amount=1_420_004,
            seller_user_id=12449616,
            offers_url=TEST_OFFERS_URL,
        )

    assert data["id"] == 1505330715
    assert data["status"] == "processed"
    assert data["type"] == "clause"
    assert m.last_request.json() == {
        "to": 12449616,
        "type": "clause",
        "amount": 1_420_004,
        "requestedPlayers": [99999],
    }


def test_place_clausulazo_coerces_numeric_args_to_int(biwenger_client_authenticated):
    """Coerce any numeric input to plain int — Biwenger 400s on floats."""
    client = biwenger_client_authenticated
    with requests_mock.Mocker() as m:
        m.post(TEST_OFFERS_URL, json={"data": {}}, status_code=200)
        client.place_clausulazo(
            player_id="99999",  # type: ignore[arg-type]
            amount=1_420_004.0,  # type: ignore[arg-type]
            seller_user_id="12449616",  # type: ignore[arg-type]
            offers_url=TEST_OFFERS_URL,
        )
    body = m.last_request.json()
    assert body == {
        "to": 12449616,
        "type": "clause",
        "amount": 1_420_004,
        "requestedPlayers": [99999],
    }


def test_place_market_bid_coerces_numeric_args_to_int(biwenger_client_authenticated):
    """Callers may pass numpy ints, floats from intermediate maths, etc.; the
    payload must always serialise as plain ints (Biwenger 400s on floats)."""
    client = biwenger_client_authenticated
    with requests_mock.Mocker() as m:
        m.post(TEST_OFFERS_URL, json={"data": {}}, status_code=200)
        client.place_market_bid(
            player_id="20102",  # type: ignore[arg-type]
            amount=8_480_000.0,  # type: ignore[arg-type]
            offers_url=TEST_OFFERS_URL,
        )
    body = m.last_request.json()
    assert body["amount"] == 8_480_000
    assert body["requestedPlayers"] == [20102]
    assert isinstance(body["amount"], int)
    assert isinstance(body["requestedPlayers"][0], int)


def test_place_market_bid_raises_on_4xx(biwenger_client_authenticated):
    """Biwenger returns 4xx when a higher bid already locked the player or
    the offer is otherwise rejected. The SDK surfaces the error so the
    caller can log + continue with the next candidate."""
    client = biwenger_client_authenticated
    with requests_mock.Mocker() as m:
        m.post(TEST_OFFERS_URL, status_code=409, text="conflict")
        with pytest.raises(requests.HTTPError):
            client.place_market_bid(
                player_id=1, amount=1_000_000, offers_url=TEST_OFFERS_URL
            )


def test_place_market_bid_returns_empty_dict_when_data_missing(
    biwenger_client_authenticated,
):
    """Defensive: if Biwenger returns 200 with no `data` field we still
    return an empty dict instead of None so the caller can `.get("id")`."""
    client = biwenger_client_authenticated
    with requests_mock.Mocker() as m:
        m.post(TEST_OFFERS_URL, json={"status": 200}, status_code=200)
        data = client.place_market_bid(
            player_id=1, amount=1, offers_url=TEST_OFFERS_URL
        )
    assert data == {}


def test_get_account_state_unknown_league_returns_zeros(
    biwenger_client_authenticated, load_json_fixture
):
    """When the league_id isn't found in the response, both fields are 0."""
    client = biwenger_client_authenticated
    client.league_id = "doesnotexist"
    with requests_mock.Mocker() as m:
        m.get(TEST_ACCOUNT_URL, json=load_json_fixture("account_response.json"))
        state = client.get_account_state()
    assert state == {"cash": 0, "max_bid": 0}


def test_get_report_rows_parses_columns_and_rows(biwenger_client_authenticated):
    """report/* endpoints return {columns, rows}; the SDK zips them into dicts
    keyed by column name so callers can pull values by the label the UI uses."""
    url = "https://biwenger.as.com/api/v2/league/340703/report/rounds?mode=total"
    payload = {
        "status": 200,
        "data": {
            "columns": [
                {"name": "Usuario", "type": "user"},
                {"name": "Jornadas ganadas", "type": "number"},
                {"name": "Posición media", "type": "ordinal"},
            ],
            "rows": [
                [{"id": 7728610, "name": "Rayo Entrebirras"}, "11", 2.8],
                [{"id": 1372802, "name": "Farolillo Oracle United"}, "3", 3.8],
            ],
        },
    }
    with requests_mock.Mocker() as m:
        m.get(url, json=payload, status_code=200)
        rows = biwenger_client_authenticated.get_report_rows(url)
    assert len(rows) == 2
    assert rows[0]["Usuario"]["id"] == 7728610
    assert rows[0]["Jornadas ganadas"] == "11"
    assert rows[0]["Posición media"] == 2.8
    assert rows[1]["Usuario"]["name"] == "Farolillo Oracle United"


def test_get_report_rows_empty_payload(biwenger_client_authenticated):
    """Missing columns/rows → empty list, no exception."""
    url = "https://biwenger.as.com/api/v2/league/340703/report/roundPoints?mode=total"
    with requests_mock.Mocker() as m:
        m.get(url, json={"status": 200, "data": {}}, status_code=200)
        rows = biwenger_client_authenticated.get_report_rows(url)
    assert rows == []


# --- transfer_player / revert_transfer / apply_bonus ---

TEST_TRANSFER_URL = "https://biwenger.as.com/api/v2/league/123456/transfer"
TEST_BONUS_URL = "https://biwenger.as.com/api/v2/league/123456/bonus"


def test_transfer_player_posts_expected_body_and_url(biwenger_client_authenticated):
    """Body shape must be {to, amount, player, operation: "transfer"};
    `to=0` is the free-agency marker so it must round-trip untouched."""
    client = biwenger_client_authenticated
    with requests_mock.Mocker() as m:
        m.post(TEST_TRANSFER_URL, status_code=204)
        result = client.transfer_player(
            player_id=20102, manager_id=0, amount=10_000_000
        )

    assert result is None
    assert m.last_request.url == TEST_TRANSFER_URL
    assert m.last_request.json() == {
        "to": 0,
        "amount": 10_000_000,
        "player": 20102,
        "operation": "transfer",
    }


def test_transfer_player_coerces_numeric_args_to_int(biwenger_client_authenticated):
    client = biwenger_client_authenticated
    with requests_mock.Mocker() as m:
        m.post(TEST_TRANSFER_URL, status_code=204)
        client.transfer_player(
            player_id="20102",  # type: ignore[arg-type]
            manager_id="7728610",  # type: ignore[arg-type]
            amount=10_000_000.0,  # type: ignore[arg-type]
        )
    body = m.last_request.json()
    assert body == {
        "to": 7728610,
        "amount": 10_000_000,
        "player": 20102,
        "operation": "transfer",
    }


def test_transfer_player_not_retried_on_failure(biwenger_client_authenticated):
    """A 500 must NOT be retried — a retried transfer would double-assign
    the player and double-charge the manager."""
    client = biwenger_client_authenticated
    with requests_mock.Mocker() as m:
        m.post(TEST_TRANSFER_URL, status_code=500, text="boom")
        with pytest.raises(requests.HTTPError):
            client.transfer_player(player_id=1, manager_id=2, amount=1_000_000)
    assert m.call_count == 1


def test_revert_transfer_posts_expected_body(biwenger_client_authenticated):
    """Body shape must be {to: 0, amount, player, offer, operation:
    "revertOffer"} — `amount` is the SAME positive value as the original
    transfer, and `offer` references it."""
    client = biwenger_client_authenticated
    with requests_mock.Mocker() as m:
        m.post(TEST_TRANSFER_URL, status_code=204)
        result = client.revert_transfer(
            player_id=20102, amount=10_000_000, offer_id=555
        )

    assert result is None
    assert m.last_request.json() == {
        "to": 0,
        "amount": 10_000_000,
        "player": 20102,
        "offer": 555,
        "operation": "revertOffer",
    }


def test_revert_transfer_not_retried_on_failure(biwenger_client_authenticated):
    """Same non-idempotency risk as `transfer_player`: no retry on failure."""
    client = biwenger_client_authenticated
    with requests_mock.Mocker() as m:
        m.post(TEST_TRANSFER_URL, status_code=503, text="unavailable")
        with pytest.raises(requests.HTTPError):
            client.revert_transfer(player_id=1, amount=1_000_000, offer_id=1)
    assert m.call_count == 1


def test_apply_bonus_posts_expected_body(biwenger_client_authenticated):
    """Body shape must be {amount: {user_id: signed_delta, ...}, reason}.
    The full league member map is sent, 0 for untouched managers."""
    client = biwenger_client_authenticated
    with requests_mock.Mocker() as m:
        m.post(TEST_BONUS_URL, status_code=204)
        result = client.apply_bonus(
            amounts={1372802: -5_000_000, 7728610: 0, 12449616: 5_000_000},
            reason="Penalización por alineación indebida",
        )

    assert result is None
    assert m.last_request.json() == {
        "amount": {"1372802": -5_000_000, "7728610": 0, "12449616": 5_000_000},
        "reason": "Penalización por alineación indebida",
    }


def test_apply_bonus_not_retried_on_failure(biwenger_client_authenticated):
    """A failing bonus POST must NOT be retried — a retry would apply
    every manager's delta twice."""
    client = biwenger_client_authenticated
    with requests_mock.Mocker() as m:
        m.post(TEST_BONUS_URL, status_code=500, text="boom")
        with pytest.raises(requests.HTTPError):
            client.apply_bonus(amounts={1: -1_000_000}, reason="test")
    assert m.call_count == 1


# ---------------------------------------------------------------------------
# The write path — the calls that move money or decide how the squad plays.
#
# Every test below covers something that had no test at all, or a retry
# stance stated only in a docstring. The distinction they pin is the one
# that costs money if it drifts: reads and idempotent writes retry, admin
# mutations must not, because Biwenger answers them 204 with no body and no
# idempotency key.
# ---------------------------------------------------------------------------


def _no_backoff():
    """Skip `retry_http_request`'s real sleeps (2 + 5 + 10 s)."""
    return patch("core.sdk.http.time.sleep")


def test_set_lineup_sends_the_formation_starters_reserves_and_captain(
    biwenger_client_authenticated,
):
    """The only call that writes the XI. Biwenger reads `playersID` and
    `reservesID` positionally, so their order is part of the contract."""
    client = biwenger_client_authenticated
    with requests_mock.Mocker() as m:
        m.put(TEST_LINEUP_URL, json={"status": 200}, status_code=200)

        client.set_lineup(
            TEST_LINEUP_URL,
            formation="4-4-2",
            players_id=[1, 2, 3],
            reserves_id=[7, 8],
            captain=3,
        )

    assert m.last_request.json() == {
        "lineup": {
            "type": "4-4-2",
            "playersID": [1, 2, 3],
            "reservesID": [7, 8],
            "captain": 3,
        }
    }


@pytest.mark.parametrize("captain", [None, 0])
def test_set_lineup_sends_zero_when_no_starter_can_wear_the_armband(
    biwenger_client_authenticated, captain
):
    """No starter under the 3M MV cap must still apply the lineup. Biwenger
    spells "no captain" as 0; sending null would reject the whole payload and
    the squad would keep yesterday's XI."""
    client = biwenger_client_authenticated
    with requests_mock.Mocker() as m:
        m.put(TEST_LINEUP_URL, json={"status": 200}, status_code=200)

        client.set_lineup(
            TEST_LINEUP_URL,
            formation="4-4-2",
            players_id=[1],
            reserves_id=[],
            captain=captain,
        )

    assert m.last_request.json()["lineup"]["captain"] == 0


def test_set_lineup_retries_a_transient_failure(biwenger_client_authenticated):
    """A Biwenger 5xx at 07:15 must not cost the matchday. The retry is the
    difference between a lineup applied and a squad left as it was."""
    client = biwenger_client_authenticated
    with requests_mock.Mocker() as m, _no_backoff():
        m.put(
            TEST_LINEUP_URL,
            [{"status_code": 502}, {"json": {"status": 200}, "status_code": 200}],
        )

        result = client.set_lineup(
            TEST_LINEUP_URL,
            formation="4-4-2",
            players_id=[1],
            reserves_id=[],
            captain=1,
        )

    assert result == {"status": 200}
    assert m.call_count == 2


def test_set_lineup_does_not_retry_a_payload_biwenger_refused(
    biwenger_client_authenticated,
):
    """A 4xx means the payload is wrong (invalid captain, bad formation).
    Retrying it just fails three more times and delays the error."""
    client = biwenger_client_authenticated
    with requests_mock.Mocker() as m, _no_backoff():
        m.put(TEST_LINEUP_URL, status_code=403, json={"message": "Invalid captain"})

        with pytest.raises(requests.HTTPError):
            client.set_lineup(
                TEST_LINEUP_URL,
                formation="4-4-2",
                players_id=[1],
                reserves_id=[],
                captain=1,
            )

    assert m.call_count == 1


def test_decide_offer_refuses_a_decision_biwenger_does_not_understand(
    biwenger_client_authenticated,
):
    """Guard before the request, not after: an unknown verb must never reach
    the API, where its meaning would be Biwenger's guess rather than ours."""
    client = biwenger_client_authenticated
    with requests_mock.Mocker() as m:
        with pytest.raises(ValueError):
            client.decide_offer(1, "maybe", offers_url=TEST_OFFERS_URL)

    assert m.call_count == 0


def test_decide_offer_puts_the_decision_to_the_offer_and_returns_its_data(
    biwenger_client_authenticated,
):
    """The id goes in the path, the verdict in the body."""
    client = biwenger_client_authenticated
    with requests_mock.Mocker() as m:
        m.put(
            f"{TEST_OFFERS_URL}/42",
            json={"status": 200, "data": {"id": 42, "status": "processed"}},
        )

        data = client.decide_offer(42, "accepted", offers_url=TEST_OFFERS_URL)

    assert m.last_request.json() == {"status": "accepted"}
    assert data == {"id": 42, "status": "processed"}


def test_decide_offer_returns_the_status_biwenger_settled_on(
    biwenger_client_authenticated,
):
    """What the caller asked for and what happened are different things: an
    accept comes back `processed` once Biwenger has executed the transfer.
    The confirmation sent to the chat must quote the settled status."""
    client = biwenger_client_authenticated
    with requests_mock.Mocker() as m:
        m.put(
            f"{TEST_OFFERS_URL}/7",
            json={"status": 200, "data": {"id": 7, "status": "rejected"}},
        )

        data = client.decide_offer(7, "rejected", offers_url=TEST_OFFERS_URL)

    assert data["status"] == "rejected"


def test_decide_offer_raises_when_biwenger_refuses(biwenger_client_authenticated):
    """An offer already withdrawn or decided elsewhere must surface, not be
    reported to the user as done."""
    client = biwenger_client_authenticated
    with requests_mock.Mocker() as m:
        m.put(f"{TEST_OFFERS_URL}/9", status_code=404)

        with pytest.raises(requests.HTTPError):
            client.decide_offer(9, "accepted", offers_url=TEST_OFFERS_URL)


def _no_bid_check_wait():
    return patch("packages.biwenger_tools.sdk.biwenger.time.sleep")


def test_place_market_bid_is_sent_again_only_when_it_did_not_go_in(
    biwenger_client_authenticated,
):
    """Auto-bid must not lose a bid it already decided to place."""
    client = biwenger_client_authenticated
    with requests_mock.Mocker() as m, _no_bid_check_wait():
        m.get(MARKET_URL, json={"data": {"offers": [{"requestedPlayers": [11]}]}})
        m.post(
            TEST_OFFERS_URL,
            [
                {"status_code": 500},
                {"json": {"data": {"id": 1, "status": "pending"}}, "status_code": 200},
            ],
        )

        data = client.place_market_bid(
            player_id=10, amount=5_000_000, offers_url=TEST_OFFERS_URL
        )

    assert data == {"id": 1, "status": "pending"}
    assert [r.method for r in m.request_history] == ["POST", "GET", "POST"]


@pytest.mark.parametrize(
    "lost", [{"status_code": 502}, {"exc": requests.exceptions.ReadTimeout}]
)
def test_place_market_bid_whose_answer_was_lost_is_not_sent_twice(
    biwenger_client_authenticated, lost
):
    """The POST has no idempotency key: a second one opens a second offer."""
    bid = {"id": 7, "requestedPlayers": [10], "to": None, "amount": 5_000_000}
    with requests_mock.Mocker() as m, _no_bid_check_wait():
        m.post(TEST_OFFERS_URL, **lost)
        m.get(MARKET_URL, json={"data": {"offers": [bid]}})
        data = biwenger_client_authenticated.place_market_bid(
            player_id=10, amount=5_000_000, offers_url=TEST_OFFERS_URL
        )
    assert data == bid
    assert [r.method for r in m.request_history] == ["POST", "GET"]


@pytest.mark.parametrize(
    ("lost", "waiting"),
    [
        ({"exc": requests.exceptions.ReadTimeout}, []),
        ({"status_code": 502}, [{"requestedPlayers": [10], "amount": 1_000_000}]),
    ],
)
def test_place_market_bid_in_doubt_is_the_caller_s_to_know(
    biwenger_client_authenticated, lost, waiting
):
    with requests_mock.Mocker() as m, _no_bid_check_wait():
        m.post(TEST_OFFERS_URL, **lost)
        m.get(MARKET_URL, json={"data": {"offers": waiting}})
        with pytest.raises(requests.RequestException):
            biwenger_client_authenticated.place_market_bid(
                player_id=10, amount=5_000_000, offers_url=TEST_OFFERS_URL
            )
    assert [r.method for r in m.request_history] == ["POST", "GET"]


def test_place_market_bid_that_cannot_be_checked_is_not_sent_twice(
    biwenger_client_authenticated,
):
    with requests_mock.Mocker() as m, _no_bid_check_wait():
        m.post(TEST_OFFERS_URL, status_code=503)
        m.get(MARKET_URL, status_code=500)
        with pytest.raises(requests.HTTPError) as failure:
            biwenger_client_authenticated.place_market_bid(
                player_id=10, amount=5_000_000, offers_url=TEST_OFFERS_URL
            )
    assert failure.value.response.status_code == 503
    assert [r.method for r in m.request_history] == ["POST", "GET"]


def test_place_clausulazo_is_sent_once_even_on_a_transient_failure(
    biwenger_client_authenticated,
):
    """Unlike the market bid, a clausulazo is never retried: a 503 or a
    timeout may have paid, and a second POST could pay twice."""
    client = biwenger_client_authenticated
    with requests_mock.Mocker() as m, _no_backoff():
        m.post(
            TEST_OFFERS_URL,
            [
                {"status_code": 503},
                {"json": {"data": {"id": 2}}, "status_code": 200},
            ],
        )
        with pytest.raises(requests.HTTPError):
            client.place_clausulazo(
                player_id=10,
                amount=9_000_000,
                seller_user_id=5,
                offers_url=TEST_OFFERS_URL,
            )

    assert m.call_count == 1


def test_release_player_moves_no_money(biwenger_client_authenticated):
    """The undo path for a transfer we made ourselves. `amount: 0` is the
    whole safety property — a non-zero value here charges somebody for a
    player being taken away from them."""
    client = biwenger_client_authenticated
    with requests_mock.Mocker() as m:
        m.post(TEST_TRANSFER_URL, status_code=204)

        client.release_player(player_id=77, transfer_url=TEST_TRANSFER_URL)

    assert m.last_request.json() == {
        "to": 0,
        "amount": 0,
        "player": 77,
        "operation": "transfer",
    }


def test_release_player_does_not_retry(biwenger_client_authenticated):
    """Admin mutations answer 204 with an empty body and carry no idempotency
    key, so a retry after a lost response applies the operation twice. One
    attempt, then the error — the caller re-reads Biwenger to find out what
    actually happened."""
    client = biwenger_client_authenticated
    with requests_mock.Mocker() as m, _no_backoff():
        m.post(TEST_TRANSFER_URL, status_code=500)

        with pytest.raises(requests.HTTPError):
            client.release_player(player_id=77, transfer_url=TEST_TRANSFER_URL)

    assert m.call_count == 1


# --- read-path gaps the spec had flagged ---------------------------------
#
# Biwenger answers `{"data": null}` when it has nothing to say — a closed
# market, a league mid-maintenance. Every reader below already defends against
# it; only two of them proved it. A maintenance window exercises all of them at
# once, which is the worst moment to find out.

TEST_STANDINGS_URL = "http://api.biwenger.com/league/123456?fields=standings"
TEST_USER_OFFERS_URL = "http://api.biwenger.com/user?fields=offers"
TEST_USER_LINEUP_URL = "http://api.biwenger.com/user?fields=lineup"


@pytest.mark.parametrize(
    "url, call, empty",
    [
        (
            TEST_LEAGUE_USERS_URL,
            lambda c, u: c.get_league_users(u, frozenset()),
            {},
        ),
        (TEST_STANDINGS_URL, lambda c, u: c.get_standings_full(u), []),
        (
            TEST_MANAGER_SQUAD_URL_TEMPLATE.format(manager_id=42),
            lambda c, _: c.get_manager_squad(TEST_MANAGER_SQUAD_URL_TEMPLATE, 42),
            [],
        ),
        (TEST_USER_OFFERS_URL, lambda c, u: c.get_received_offers(u), []),
        (
            TEST_USER_LINEUP_URL,
            lambda c, u: c.get_current_lineup_player_ids(u),
            set(),
        ),
    ],
)
def test_a_null_envelope_reads_as_empty_not_as_a_crash(
    biwenger_client_authenticated, url, call, empty
):
    with requests_mock.Mocker() as m:
        m.get(url, json={"status": 200, "data": None}, status_code=200)
        assert call(biwenger_client_authenticated, url) == empty


def test_get_standings_full_returns_the_table_in_order(biwenger_client_authenticated):
    """The palmarés and the season rollover read this and nothing tested it."""
    payload = {
        "status": 200,
        "data": {
            "standings": [
                {"position": 1, "name": "Farolillo Oracle United", "points": 1420},
                {"position": 2, "name": "Los Lloros CF", "points": 1388},
            ]
        },
    }
    with requests_mock.Mocker() as m:
        m.get(TEST_STANDINGS_URL, json=payload, status_code=200)
        standings = biwenger_client_authenticated.get_standings_full(TEST_STANDINGS_URL)
    # Biwenger's own order is the ranking; the SDK must not re-sort it.
    assert [row["position"] for row in standings] == [1, 2]
    assert standings[0]["name"] == "Farolillo Oracle United"
    assert standings[1]["points"] == 1388


def test_get_all_clausulazos_accepts_a_dict_shaped_page(
    biwenger_client_authenticated,
):
    """`data` as a dict, values taken in order.

    Pinned rather than removed: no test produced this shape, but nobody has
    established that Biwenger never sends it either, and a defence that only
    fires during a format change is exactly the one you cannot delete on a
    hunch. If a feed is ever seen returning it, name the feed here.
    """
    base = "http://api.biwenger.com/league/123456/board?type=transfer"
    client = biwenger_client_authenticated
    with requests_mock.Mocker() as m:
        m.get(
            f"{base}&limit=50&offset=0",
            json={"data": {"a": {"id": 1}, "b": {"id": 2}}},
            status_code=200,
        )
        m.get(f"{base}&limit=50&offset=50", json={"data": []}, status_code=200)
        result = client.get_all_clausulazos(base, limit=50)
    assert result == {"data": [{"id": 1}, {"id": 2}]}


def test_get_all_board_messages_stops_at_the_page_holding_until_type(
    biwenger_client_authenticated,
):
    """The board pages newest first; the page holding `until_type` is the last
    one a season read needs, so the rest of the history is never requested."""
    client = biwenger_client_authenticated
    pages = [
        {"data": [{"type": "market"}] * 200},
        {"data": [{"type": "bonus"}] * 150 + [{"type": "seasonStarted"}] * 50},
        {"data": [{"type": "article"}] * 200},
    ]
    seen_urls = []

    def stub(url):
        seen_urls.append(url)
        return pages.pop(0)

    client.get_board_messages = stub
    messages = client.get_all_board_messages(
        "http://test.com", until_type="seasonStarted"
    )
    assert len(messages) == 400
    assert len(seen_urls) == 2


def test_league_board_all_url_filters_no_type():
    assert "type=" not in league_board_all_url(TEST_LEAGUE_ID)
    # The board 400s on parameters it does not filter on, `lang` included.
    assert league_board_all_url(TEST_LEAGUE_ID).endswith("/board?fields=*")


# --- board feeds are chosen by `type`, and the wrong one fails silently ---
#
# A mismatched type returns 200 and an empty list, indistinguishable from a
# quiet league: the draft polled `transfer` for its own movements and was
# blind for a whole season without a single error.


def test_each_board_builder_pins_its_own_type():
    assert "type=text" in league_board_url(TEST_LEAGUE_ID)
    assert "type=transfer" in league_board_url(TEST_LEAGUE_ID, "transfer")
    assert "type=transfer" in clausulazos_url(TEST_LEAGUE_ID)
    # An admin transfer is not a clause and never shows up in `transfer`.
    assert "type=adminTransfer" in admin_transfers_url(TEST_LEAGUE_ID)
    assert "type=transfer&" not in admin_transfers_url(TEST_LEAGUE_ID)


# --- The saved lineup, read by ids ---


def test_get_current_lineup_reads_captain_formation_and_bench(
    biwenger_client_authenticated,
):
    """The projection asks for ids, not inlined players.

    `lineup(date,formation,players)` returned ~9.6 KB of player objects the
    squad read already holds, and no formation at all — Biwenger calls that
    field `type`, so asking for `formation` silently returned nothing and the
    log line printed None for a season. `lineup(date,type,captain,playersID,
    reservesID)` is ~200 B and carries the captain and the bench besides.
    """
    payload = {
        "status": 200,
        "data": {
            "lineup": {
                "type": "4-4-2",
                "date": 1782245619,
                "captain": {"id": 26566},
                "playersID": [26566, 30789, None] + [None] * 8,
                "reservesID": [41221, None, None, None],
            }
        },
    }
    with requests_mock.Mocker() as m:
        m.get(TEST_USER_LINEUP_URL, json=payload, status_code=200)
        current = biwenger_client_authenticated.get_current_lineup(TEST_USER_LINEUP_URL)

    assert current["player_ids"] == {26566, 30789}
    assert current["formation"] == "4-4-2"
    assert current["captain_id"] == 26566
    assert current["reserve_ids"] == [41221, None, None, None]


def test_an_empty_slot_makes_the_lineup_short_not_smaller(
    biwenger_client_authenticated,
):
    """`playersID` has one slot per position and sends `null` for an unfilled
    one. Eight ids is an incomplete eleven, not an eight-man team — the
    caller has to be able to tell."""
    payload = {
        "status": 200,
        "data": {
            "lineup": {
                "type": "4-4-2",
                "captain": None,
                "playersID": [1, 2, None, 4] + [None] * 7,
                "reservesID": [],
            }
        },
    }
    with requests_mock.Mocker() as m:
        m.get(TEST_USER_LINEUP_URL, json=payload, status_code=200)
        current = biwenger_client_authenticated.get_current_lineup(TEST_USER_LINEUP_URL)

    assert current["player_ids"] == {1, 2, 4}
    assert len(current["player_ids"]) < 11
    assert current["captain_id"] is None


def test_get_current_lineup_player_ids_still_returns_just_the_ids(
    biwenger_client_authenticated,
):
    """`/ofertas` asks only "is this player a starter" and must not have to
    learn a new shape."""
    payload = {
        "status": 200,
        "data": {
            "lineup": {"type": "4-4-2", "playersID": [7, 8], "captain": {"id": 7}}
        },
    }
    with requests_mock.Mocker() as m:
        m.get(TEST_USER_LINEUP_URL, json=payload, status_code=200)
        ids = biwenger_client_authenticated.get_current_lineup_player_ids(
            TEST_USER_LINEUP_URL
        )

    assert ids == {7, 8}


# --- Rounds, from the competition host ---


def test_get_round_reports_the_matchday_and_its_games(biwenger_client_authenticated):
    """Biwenger's own answer to "is this matchday closed".

    The reglamento's *jornada única* says a round is not final until every
    match in it is played; today the platform infers that from Jornada
    Perfecta. Here it is stated: a round `active` whose games are a mix of
    `finished` and `preview` is open, and its points are provisional.
    """
    payload = {
        "status": 200,
        "data": {
            "id": 4901,
            "name": "Jornada 3",
            "status": "active",
            "games": [
                {"id": 1, "status": "finished", "date": 1782245619},
                {"id": 2, "status": "preview", "date": 1782345619},
            ],
            "season": {"rounds": [{"id": 4899, "status": "finished"}]},
        },
    }
    url = "https://cf.biwenger.com/api/v2/rounds/la-liga"
    with requests_mock.Mocker() as m:
        m.get(url, json=payload, status_code=200)
        data = biwenger_client_authenticated.get_round()

    assert data["status"] == "active"
    assert {g["status"] for g in data["games"]} == {"finished", "preview"}


def test_get_round_asks_the_cf_host_without_the_api_session(
    biwenger_client_authenticated,
):
    """`cf.biwenger.com` is behind Cloudflare: it 403s the authenticated API
    session *and* a bare client, and answers a browser User-Agent. Sending the
    session there is the mistake this pins."""
    url = "https://cf.biwenger.com/api/v2/rounds/la-liga/4899"
    with requests_mock.Mocker() as m:
        m.get(url, json={"status": 200, "data": {"id": 4899}}, status_code=200)
        biwenger_client_authenticated.get_round(4899)
        request = m.request_history[-1]

    assert request.headers["User-Agent"].startswith("Mozilla/")
    assert "Authorization" not in request.headers


def test_fetch_round_needs_no_login():
    """A tick that only asks when the next match starts must not log in to
    Biwenger every quarter of an hour: the round read is unauthenticated, so
    it is callable without a client."""
    from packages.biwenger_tools.sdk.biwenger import fetch_round

    url = "https://cf.biwenger.com/api/v2/rounds/la-liga"
    with requests_mock.Mocker() as m:
        m.get(url, json={"status": 200, "data": {"id": 4911}}, status_code=200)
        data = fetch_round()

    assert data["id"] == 4911
    assert len(m.request_history) == 1


def test_get_round_league_reports_standings_and_lineups(biwenger_client_authenticated):
    """Unlike `get_round` (cf host, unauthenticated), `/rounds/league` sits on
    the authenticated api host and is the only read that carries what each
    manager actually fielded — `lineup.players` — alongside `points`."""
    payload = {
        "status": 200,
        "data": {
            "league": {
                "standings": [
                    {
                        "id": 1372802,
                        "points": 46,
                        "lineup": {
                            "type": "4-4-2",
                            "captain": {"id": 30},
                            "players": [1, 10, 11, 12, 13, 20, 21, 22, 23, 30, 31],
                            "reserves": [None, None, None, None],
                        },
                    }
                ]
            }
        },
    }
    url = "https://biwenger.as.com/api/v2/rounds/league"
    with requests_mock.Mocker() as m:
        m.get(url, json=payload, status_code=200)
        data = biwenger_client_authenticated.get_round_league()
        request = m.request_history[-1]

    assert "Authorization" in request.headers
    standings = data["league"]["standings"]
    assert standings[0]["points"] == 46
    assert standings[0]["lineup"]["players"][-1] == 31


def test_get_round_league_asks_for_a_specific_round(biwenger_client_authenticated):
    url = "https://biwenger.as.com/api/v2/rounds/league/4899"
    with requests_mock.Mocker() as m:
        m.get(url, json={"status": 200, "data": {"league": {}}}, status_code=200)
        data = biwenger_client_authenticated.get_round_league(4899)

    assert data == {"league": {}}


def test_get_round_league_returns_empty_on_a_missing_data_block(
    biwenger_client_authenticated,
):
    url = "https://biwenger.as.com/api/v2/rounds/league"
    with requests_mock.Mocker() as m:
        m.get(url, json={"status": 200}, status_code=200)
        data = biwenger_client_authenticated.get_round_league()

    assert data == {}


# --- The inbox filter ---


def test_received_offers_keep_only_waiting_offers_addressed_to_me(
    biwenger_client_authenticated,
):
    """The user endpoint also returns offers I sent and ones already settled.
    A null `from` is Biwenger's own public-market offer and has to reach the
    caller as sent: the recommendation renders it differently from a rival's."""
    me, rival = 98765, 111
    offers = [
        {"id": 1, "status": "waiting", "to": {"id": me}, "from": {"id": rival}},
        {"id": 2, "status": "waiting", "to": {"id": me}, "from": None},
        {"id": 3, "status": "waiting", "to": {"id": rival}, "from": {"id": me}},
        {"id": 4, "status": "accepted", "to": {"id": me}, "from": {"id": rival}},
    ]
    with requests_mock.Mocker() as m:
        m.get(
            TEST_USER_OFFERS_URL,
            json={"status": 200, "data": {"offers": offers}},
            status_code=200,
        )
        inbox = biwenger_client_authenticated.get_received_offers(TEST_USER_OFFERS_URL)

    assert [o["id"] for o in inbox] == [1, 2]
    assert inbox[1]["from"] is None


# --- What opening a session costs, and what it carries ---


def test_opening_a_session_costs_one_login_and_one_account_read(load_json_fixture):
    """Biwenger's quota is per account and shared by every caller; a client
    per operation spends two requests before doing any work."""
    with requests_mock.Mocker() as m:
        m.post(TEST_LOGIN_URL, json=load_json_fixture("login_response.json"))
        m.get(TEST_ACCOUNT_URL, json=load_json_fixture("account_response.json"))
        BiwengerClient(
            TEST_EMAIL, TEST_PASSWORD, TEST_LOGIN_URL, TEST_ACCOUNT_URL, TEST_LEAGUE_ID
        )
        assert [r.method for r in m.request_history] == ["POST", "GET"]


def test_the_session_carries_the_web_identity_alongside_the_token(
    biwenger_client_authenticated,
):
    """The identity headers are set on the login and must travel with the
    bearer token on every later call, not only on the login itself."""
    headers = biwenger_client_authenticated.session.headers
    assert headers["Authorization"] == "Bearer test_token_12345"
    assert headers["X-Lang"] == "es"
    assert headers["X-Version"]
    assert "Mozilla" in headers["User-Agent"]


# --- board_entry_key ---


def _transfer_entry(date=1790406962, team="Cebollitas FC", icon="i/u/1.png?v=1"):
    return {
        "type": "transfer",
        "title": "",
        "date": date,
        "fixed": False,
        "author": None,
        "content": [
            {
                "type": "clause",
                "player": 30512,
                "from": {"id": 13753285, "name": team, "icon": icon},
                "to": {"id": 1372802, "name": "Farolillo", "icon": "i/u/2.png"},
                "amount": 12_500_000,
            }
        ],
    }


def _round_entry(score_id=11, date=1790003365, comments=3):
    return {
        "type": "roundFinished",
        "title": "",
        "date": date,
        "fixed": False,
        "author": None,
        "content": {
            "round": {"id": 4715, "name": "Jornada 3"},
            "scoreID": score_id,
            "results": [{"user": {"id": 1}, "points": 50, "bonus": 0}],
            "article": {"id": 9, "title": "Crónica", "comments": comments},
        },
    }


def test_board_entry_key_ignores_names_icons_and_comment_counts():
    """Teams rename themselves, icons carry cache busters and a round's article
    counts comments; none of it is the movement, so none of it may change the key."""
    from packages.biwenger_tools.sdk.biwenger import board_entry_key

    assert board_entry_key(_transfer_entry()) == board_entry_key(
        _transfer_entry(team="Cebollitas Renamed", icon="i/u/1.png?v=82")
    )
    assert board_entry_key(_round_entry(comments=3)) == board_entry_key(
        _round_entry(comments=40)
    )


def test_board_entry_key_separates_entries_in_the_same_second():
    from packages.biwenger_tools.sdk.biwenger import board_entry_key

    other = _transfer_entry()
    other["content"][0]["player"] = 99999
    assert board_entry_key(_transfer_entry()) != board_entry_key(other)
    assert board_entry_key(_transfer_entry()) != board_entry_key(
        _transfer_entry(date=1790406963)
    )


def test_a_republished_round_keeps_its_own_key():
    """A score correction republishes the whole round under a new scoreID; the
    archive keeps both, and the rebuild decides to count the round once."""
    from packages.biwenger_tools.sdk.biwenger import board_entry_key

    assert board_entry_key(_round_entry(score_id=11)) != board_entry_key(
        _round_entry(score_id=12, date=1790090000)
    )


# --- the list-for-sale call (POST /market) ----------------------------------


def test_list_squad_for_sale_posts_the_whole_team_at_a_share_of_its_value(
    biwenger_client_authenticated,
):
    client = biwenger_client_authenticated
    with requests_mock.Mocker() as m:
        m.post(TEST_MARKET_URL, status_code=204)

        client.list_squad_for_sale(100, market_url=TEST_MARKET_URL)

    assert m.call_count == 1
    assert m.last_request.json() == {"type": "team", "price": 100}


def test_withdraw_all_sales_posts_remove(biwenger_client_authenticated):
    client = biwenger_client_authenticated
    with requests_mock.Mocker() as m:
        m.post(TEST_MARKET_URL, status_code=204)

        client.withdraw_all_sales(market_url=TEST_MARKET_URL)

    assert m.last_request.json() == {"type": "remove"}


def test_a_refused_listing_is_raised_and_never_retried(biwenger_client_authenticated):
    """A mutation: a failure reaches the caller after exactly one attempt."""
    client = biwenger_client_authenticated
    with requests_mock.Mocker() as m:
        m.post(TEST_MARKET_URL, status_code=503)
        with pytest.raises(requests.HTTPError):
            client.list_squad_for_sale(100, market_url=TEST_MARKET_URL)

    assert m.call_count == 1


def test_my_pending_bids_leave_out_the_offers_made_to_me(
    biwenger_client_authenticated,
):
    """`data.offers` on the market read also carries the offers received for
    the user's listed players (`to` = the user). Only the user's own market
    bids — `to: null` — are pending bids; counting the others spent money
    the user was about to receive (17/10: 5.96M of it)."""
    client = biwenger_client_authenticated
    mine = {"amount": 1_000_000, "requestedPlayers": [7], "to": None}
    received = {
        "amount": 2_813_100,
        "requestedPlayers": [9045],
        "from": None,
        "to": {"id": client.user_id},
    }
    with requests_mock.Mocker() as m:
        m.get(
            TEST_MARKET_URL,
            json={"data": {"sales": [], "offers": [mine, received]}},
        )

        bids = client.get_my_pending_bids(market_url=TEST_MARKET_URL)

    assert bids == [mine]


def test_an_old_app_version_is_upgraded_from_biwengers_own_answer(load_json_fixture):
    """26/10: Biwenger moved to 632 and answered every 628 request with 400
    "Old version" — the whole digest would have failed the next morning. The
    answer carries the new number (`?cb=632`); the client takes it and retries
    once."""
    old = {
        "status": 400,
        "message": "Old version",
        "userMessage": "<a href='#' onclick='location.href=&#039;?cb=632&amp;'>",
    }
    with requests_mock.Mocker() as m:
        m.post(TEST_LOGIN_URL, json=load_json_fixture("login_response.json"))
        account = load_json_fixture("account_response.json")
        m.get(
            TEST_ACCOUNT_URL,
            [{"json": old, "status_code": 400}, {"json": account, "status_code": 200}],
        )
        client = BiwengerClient(
            TEST_EMAIL, TEST_PASSWORD, TEST_LOGIN_URL, TEST_ACCOUNT_URL, TEST_LEAGUE_ID
        )
        assert client.session.headers["X-Version"] == "632"
        assert m.request_history[-1].headers["X-Version"] == "632"


def test_raise_market_bid_puts_the_new_amount_on_the_same_offer(
    biwenger_client_authenticated,
):
    """Raising a waiting bid is a PUT of `{amount}` on its offer id — the
    same call the app makes; the offer keeps its id and stays waiting. A
    second POST would open a separate offer for the same player."""
    client = biwenger_client_authenticated
    with requests_mock.Mocker() as m:
        m.put(
            f"{TEST_OFFERS_URL}/204972115",
            json={
                "status": 200,
                "data": {"id": 204972115, "amount": 10_700_061, "status": "waiting"},
            },
        )
        data = client.raise_market_bid(
            offer_id=204972115, amount=10_700_061.0, offers_url=TEST_OFFERS_URL
        )
        request = m.request_history[-1]

    assert request.method == "PUT"
    assert request.json() == {"amount": 10_700_061}
    assert data == {"id": 204972115, "amount": 10_700_061, "status": "waiting"}


# --- superseded_by ---


def test_an_entry_biwenger_folded_later_moves_into_is_superseded():
    """Moves made moments apart share one board entry whose date moves to the
    latest: the entry read mid-burst is the later one, not a lost movement."""
    from packages.biwenger_tools.sdk.biwenger import superseded_by

    first = _transfer_entry()
    folded = _transfer_entry(date=first["date"] + 97, team="Cebollitas Renamed")
    folded["content"].append({**folded["content"][0], "player": 99999})

    assert superseded_by(first, folded)
    assert not superseded_by(folded, first)


def test_an_entry_is_not_superseded_by_a_different_or_distant_one():
    from packages.biwenger_tools.sdk.biwenger import superseded_by

    entry = _transfer_entry()
    other_move = _transfer_entry(date=entry["date"] + 60)
    other_move["content"][0]["player"] = 99999
    days_later = _transfer_entry(date=entry["date"] + 86_400)

    assert not superseded_by(entry, other_move)
    assert not superseded_by(entry, days_later)
    assert not superseded_by(entry, entry)
