"""Tests for the Biwenger bot webhook."""

import inspect
import re
import sys
import threading
import time
from unittest.mock import patch

import pytest
import requests

import packages.biwenger_tools.bot.app as bot_app
import packages.biwenger_tools.bot.config as cfg
from packages.biwenger_tools.bot.api_client import ApiError
from packages.biwenger_tools.bot.app import app
from packages.biwenger_tools.bot.menu import (
    KEYBOARD_ROWS,
    MAIN_MENU_ACTIONS,
    MORE_ACTIONS,
)

# The real helper, captured before the autouse fixture makes it synchronous.
_REAL_RUN_IN_BACKGROUND = bot_app._run_in_background

_VALID_SECRET = "test-secret"
_VALID_CHAT = "111222333"
_VALID_DRAFT_CHAT = "444555666"
_API_URL = "https://biwenger-api.example.run.app"


@pytest.fixture(autouse=True)
def patch_config():
    """Set known config values for every test."""
    cfg.TELEGRAM_WEBHOOK_SECRET = _VALID_SECRET
    cfg.TELEGRAM_CHAT_ID = _VALID_CHAT
    cfg.TELEGRAM_DRAFT_CHAT_ID = _VALID_DRAFT_CHAT
    cfg.TELEGRAM_BOT_TOKEN = "test-token"
    cfg.BIWENGER_API_URL = _API_URL
    cfg.OWNER_TELEGRAM_ID = ""
    yield


@pytest.fixture(autouse=True)
def run_background_sync():
    """Force `_run_in_background` to run sync so the test thread sees the
    mocked api call before asserting. Production keeps the daemon-thread
    behaviour."""
    with patch(
        "packages.biwenger_tools.bot.app._run_in_background",
        side_effect=lambda fn, *a, **kw: fn(*a, **kw),
    ):
        yield


@pytest.fixture(autouse=True)
def public_gate_closed():
    """Chats outside the owner's and the draft group's ask the api whether
    they are public members; by default nobody is, and no network is hit."""
    with patch(
        "packages.biwenger_tools.bot.app.api_client.call_api_json",
        return_value={"allowed": False},
    ):
        yield


@pytest.fixture
def client():
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


def _update(chat_id, text):
    return {"update_id": 1, "message": {"chat": {"id": chat_id}, "text": text}}


def _group_update(chat_id, text, user_id):
    """Webhook body for a group text message — carries `from` (sender)."""
    return {
        "update_id": 1,
        "message": {
            "chat": {"id": chat_id},
            "text": text,
            "from": {"id": user_id},
        },
    }


def _service_message_update(chat_id):
    """Webhook body for a Telegram service message — no `text` at all."""
    return {
        "update_id": 1,
        "message": {"chat": {"id": chat_id}, "new_chat_member": {"id": 999}},
    }


def _callback_update(
    chat_id, data, message_id=42, query_id="cb-1", from_user_id=None, text=""
):
    """Webhook body for an inline-keyboard tap.

    `text` is the tapped message's body. Telegram always sends it and the
    offer flow writes its verdict on top of it, so it is worth being able to
    set here."""
    callback_query = {
        "id": query_id,
        "data": data,
        "message": {
            "chat": {"id": chat_id},
            "message_id": message_id,
            "text": text,
        },
    }
    if from_user_id is not None:
        callback_query["from"] = {"id": from_user_id}
    return {"update_id": 2, "callback_query": callback_query}


def _post(client, body, secret=_VALID_SECRET):
    return client.post(
        "/telegram/webhook",
        json=body,
        headers={"X-Telegram-Bot-Api-Secret-Token": secret},
    )


# --- Auth ---


def test_wrong_secret_returns_401(client):
    resp = _post(client, _update(_VALID_CHAT, "/mercado"), secret="wrong")
    assert resp.status_code == 401


def test_correct_secret_returns_200(client):
    with patch("packages.biwenger_tools.bot.app.api_client.call_api"):
        resp = _post(client, _update(_VALID_CHAT, "/mercado"))
    assert resp.status_code == 200


# --- Chat filter ---


def test_wrong_chat_id_is_silently_ignored(client):
    with patch("packages.biwenger_tools.bot.app.api_client.call_api") as mock_call:
        resp = _post(client, _update("999999", "/mercado"))
    assert resp.status_code == 200
    mock_call.assert_not_called()


def test_wrong_chat_callback_is_silently_ignored(client):
    with patch("packages.biwenger_tools.bot.app.api_client.call_api") as mock_call:
        resp = _post(client, _callback_update("999999", "analizar:1"))
    assert resp.status_code == 200
    mock_call.assert_not_called()


# --- Direct text commands → api route mapping ---


@pytest.mark.parametrize(
    "command,path,method,params",
    [
        ("/mercado", "/market", "GET", None),
        ("/alinear", "/lineups/auto-pick", "POST", None),
        ("/preview", "/lineups/auto-pick", "POST", {"dry_run": "1"}),
        ("/recomendar", "/budget/recommendations", "GET", None),
        ("/pujar", "/market/auto-bid", "POST", None),
        ("/scrapper", "/scraper/trigger", "POST", None),
        ("/emergencia", "/emergency/clausulazo/preview", "POST", None),
        ("/ofertas", "/offers/inbox", "POST", None),
    ],
)
def test_text_command_calls_api(client, command, path, method, params):
    with patch("packages.biwenger_tools.bot.app.api_client.call_api") as mock_call:
        resp = _post(client, _update(_VALID_CHAT, command))
    assert resp.status_code == 200
    mock_call.assert_called_once_with(_API_URL, path, method=method, params=params)


def test_command_with_botname_suffix_routes_correctly(client):
    with patch("packages.biwenger_tools.bot.app.api_client.call_api") as mock_call:
        resp = _post(client, _update(_VALID_CHAT, "/mercado@biwenger_tools_bot"))
    assert resp.status_code == 200
    mock_call.assert_called_once_with(_API_URL, "/market", method="GET", params=None)


def test_preview_text_command_calls_api_with_dry_run(client):
    """`/preview` calls /lineups/auto-pick with `?dry_run=1`."""
    with patch("packages.biwenger_tools.bot.app.api_client.call_api") as mock_call:
        resp = _post(client, _update(_VALID_CHAT, "/preview"))
    assert resp.status_code == 200
    mock_call.assert_called_once_with(
        _API_URL, "/lineups/auto-pick", method="POST", params={"dry_run": "1"}
    )


def test_api_call_failure_sends_error_message(client):
    with (
        patch(
            "packages.biwenger_tools.bot.app.api_client.call_api",
            side_effect=ApiError(500, "permission denied", {}),
        ),
        patch("packages.biwenger_tools.bot.app.send_telegram_message") as mock_send,
    ):
        resp = _post(client, _update(_VALID_CHAT, "/mercado"))
    assert resp.status_code == 200
    # first call = ACK, second call = error
    assert mock_send.call_count == 2
    error_text = mock_send.call_args_list[1].kwargs.get("text", "")
    assert "permission denied" in error_text


def test_api_call_failure_html_escapes_exception_message(client):
    """The api's reason is escaped: markup in it would make the second
    Telegram send 400 too and leave the user with no feedback at all."""
    with (
        patch(
            "packages.biwenger_tools.bot.app.api_client.call_api",
            side_effect=ApiError(500, "<error>boom & boom</error>", {}),
        ),
        patch("packages.biwenger_tools.bot.app.send_telegram_message") as mock_send,
    ):
        resp = _post(client, _update(_VALID_CHAT, "/pujar"))
    assert resp.status_code == 200
    error_text = mock_send.call_args_list[1].kwargs.get("text", "")
    # The exception text is escaped before landing in the body.
    assert "&lt;error&gt;boom &amp; boom&lt;/error&gt;" in error_text
    # The literal raw `<error>` substring must NOT leak through.
    assert "<error>" not in error_text


def test_an_api_failure_without_a_reason_never_shows_the_url(client):
    """`requests` puts the internal api URL in its message; the chat gets a
    fixed line and the log keeps the detail."""
    raw = "500 Server Error: Internal Server Error for url: https://api.run.app/x"
    with (
        patch(
            "packages.biwenger_tools.bot.app.api_client.call_api",
            side_effect=requests.HTTPError(raw),
        ),
        patch("packages.biwenger_tools.bot.app.send_telegram_message") as mock_send,
    ):
        _post(client, _update(_VALID_CHAT, "/mercado"))
    error_text = mock_send.call_args_list[1].kwargs["text"]
    assert "run.app" not in error_text
    assert "no se pudo completar" in error_text


def test_a_timeout_says_the_action_is_still_running(client):
    """On a client timeout the api may still finish (an offer accepted, a
    pick applied): the chat must not read it as a failure to retry."""
    with (
        patch(
            "packages.biwenger_tools.bot.app.api_client.call_api",
            side_effect=requests.Timeout("read timed out"),
        ),
        patch("packages.biwenger_tools.bot.app.send_telegram_message") as mock_send,
    ):
        _post(client, _update(_VALID_CHAT, "/mercado"))
    assert "tardando" in mock_send.call_args_list[1].kwargs["text"]


def test_background_work_is_waited_for_up_to_the_deadline():
    """A fast call ends before the webhook answers, so it runs with CPU."""
    done = []
    _REAL_RUN_IN_BACKGROUND(lambda: (time.sleep(0.05), done.append(True)))
    assert done == [True]


def test_slow_background_work_does_not_hold_the_webhook_past_the_deadline():
    """Past the wait the webhook answers and the work goes on: a held worker
    is what made Telegram redeliver the update."""
    release = threading.Event()
    with patch.object(bot_app, "BACKGROUND_WAIT_S", 0.05):
        start = time.monotonic()
        _REAL_RUN_IN_BACKGROUND(release.wait, 5)
        elapsed = time.monotonic() - start
    release.set()
    assert elapsed < 1


# --- /analizar opens the manager picker ---


def test_analizar_text_command_opens_manager_picker(client):
    """`/analizar` does NOT call /teams directly — it opens the picker."""
    fake_managers = [
        {"id": 1, "name": "Jorge", "is_me": True},
        {"id": 2, "name": "Pepe", "is_me": False},
    ]
    with (
        patch(
            "packages.biwenger_tools.bot.app.api_client.list_managers",
            return_value=fake_managers,
        ),
        patch("packages.biwenger_tools.bot.app.api_client.call_api") as mock_call,
        patch("packages.biwenger_tools.bot.app.send_telegram_message") as mock_send,
    ):
        resp = _post(client, _update(_VALID_CHAT, "/analizar"))
    assert resp.status_code == 200
    mock_call.assert_not_called()
    # The picker message carries an inline keyboard with one row per manager
    # plus the TODOS row.
    markup = mock_send.call_args.kwargs.get("reply_markup")
    assert markup is not None
    rows = markup["inline_keyboard"]
    assert len(rows) == 3  # 2 managers + TODOS
    assert rows[-1][0]["callback_data"] == "analizar:all"


def test_analizar_text_command_handles_manager_fetch_failure(client):
    """If `/managers` is unreachable, the bot tells the user instead of
    sending an empty keyboard."""
    with (
        patch(
            "packages.biwenger_tools.bot.app.api_client.list_managers",
            return_value=None,
        ),
        patch("packages.biwenger_tools.bot.app.send_telegram_message") as mock_send,
    ):
        resp = _post(client, _update(_VALID_CHAT, "/analizar"))
    assert resp.status_code == 200
    text = mock_send.call_args.kwargs.get("text", "")
    assert "No pude cargar la lista" in text


# --- /menu attaches the persistent reply keyboard ---


def test_menu_sends_persistent_reply_keyboard(client):
    """`/menu` (and `/start` via the alias) attach the persistent reply
    keyboard. Buttons carry the label as their `text` — Telegram sends
    that text back to the bot when tapped (no callback_query)."""
    with patch("packages.biwenger_tools.bot.app.send_telegram_message") as mock_send:
        resp = _post(client, _update(_VALID_CHAT, "/menu"))
    assert resp.status_code == 200
    markup = mock_send.call_args.kwargs.get("reply_markup")
    assert markup is not None
    assert markup.get("is_persistent") is True
    assert markup.get("resize_keyboard") is True
    assert markup.get("input_field_placeholder")
    # Rows derived from the source rather than hard-coded: a test that breaks
    # whenever a button is added is pinning the count, not the layout.
    shown = [[b["text"] for b in row] for row in markup["keyboard"]]
    assert shown == [[label for _, label in row] for row in KEYBOARD_ROWS]


def test_the_keyboard_colours_the_daily_reads_and_the_emergency():
    from packages.biwenger_tools.bot.menu import main_menu_reply_keyboard

    styles = {
        b["text"]: b.get("style")
        for row in main_menu_reply_keyboard()["keyboard"]
        for b in row
    }
    assert styles["🚨 Emergencia"] == "danger"
    assert styles["📊 Analizar"] == "primary"
    assert styles["⚙️ Más"] is None


def test_the_mas_label_opens_the_submenu(client):
    with patch("packages.biwenger_tools.bot.app.send_telegram_message") as mock_send:
        resp = _post(client, _update(_VALID_CHAT, "⚙️ Más"))
    assert resp.status_code == 200
    rows = mock_send.call_args.kwargs["reply_markup"]["inline_keyboard"]
    data = [b["callback_data"] for row in rows for b in row]
    assert data == [f"m:{key}" for key, _ in MORE_ACTIONS]


def test_a_submenu_action_turns_the_submenu_into_its_status(client):
    """No new message for the status: the submenu tapped becomes it."""
    with (
        patch("packages.biwenger_tools.bot.app.answer_callback_query"),
        patch("packages.biwenger_tools.bot.app.edit_message_text") as mock_edit,
        patch("packages.biwenger_tools.bot.app.send_telegram_message") as mock_send,
        patch("packages.biwenger_tools.bot.app._run_in_background") as mock_bg,
    ):
        resp = _post(client, _callback_update(_VALID_CHAT, "m:comparar"))
    assert resp.status_code == 200
    assert "Comparar" in mock_edit.call_args.kwargs["text"]
    mock_send.assert_not_called()
    assert mock_bg.call_args[0][1] == "comparar"


def test_a_submenu_picker_clears_the_submenu_and_opens(client):
    with (
        patch("packages.biwenger_tools.bot.app.answer_callback_query"),
        patch("packages.biwenger_tools.bot.app.edit_message_text") as mock_edit,
        patch("packages.biwenger_tools.bot.app._open_pact_picker") as mock_pact,
    ):
        resp = _post(client, _callback_update(_VALID_CHAT, "m:pacto"))
    assert resp.status_code == 200
    mock_edit.assert_called_once()
    mock_pact.assert_called_once()


def test_a_label_moved_into_the_submenu_still_works_when_typed(client):
    """A keyboard pinned before the move still sends the old label."""
    with patch("packages.biwenger_tools.bot.app._dispatch_action") as mock:
        resp = _post(client, _update(_VALID_CHAT, "⚖️ Comparar"))
    assert resp.status_code == 200
    assert mock.call_args[0][0] == "comparar"


def test_start_aliases_menu(client):
    with patch("packages.biwenger_tools.bot.app.send_telegram_message") as mock_send:
        resp = _post(client, _update(_VALID_CHAT, "/start"))
    assert resp.status_code == 200
    markup = mock_send.call_args.kwargs.get("reply_markup")
    assert markup is not None
    assert markup.get("is_persistent") is True


# --- Reply-keyboard label routing ---


@pytest.mark.parametrize(
    "label,path,method",
    [
        ("🛒 Mercado", "/market", "GET"),
        ("📋 Alinear", "/lineups/auto-pick", "POST"),
        ("💡 Recomendar", "/budget/recommendations", "GET"),
        ("💸 Pujar", "/market/auto-bid", "POST"),
        ("🧹 Scraper", "/scraper/trigger", "POST"),
        ("📥 Ofertas", "/offers/inbox", "POST"),
        ("🚨 Emergencia", "/emergency/clausulazo/preview", "POST"),
    ],
)
def test_reply_keyboard_label_dispatches_action(client, label, path, method):
    """Tapping a button on the persistent keyboard sends the label as
    plain text; the bot must route it to the matching api endpoint."""
    with patch("packages.biwenger_tools.bot.app.api_client.call_api") as mock_call:
        resp = _post(client, _update(_VALID_CHAT, label))
    assert resp.status_code == 200
    mock_call.assert_called_once_with(_API_URL, path, method=method, params=None)


def test_reply_keyboard_analizar_label_opens_picker(client):
    """The '📊 Analizar' label opens the manager picker (no direct api
    call), same as the `/analizar` slash command."""
    fake_managers = [
        {"id": 1, "name": "Jorge", "is_me": True},
        {"id": 2, "name": "Pepe", "is_me": False},
    ]
    with (
        patch(
            "packages.biwenger_tools.bot.app.api_client.list_managers",
            return_value=fake_managers,
        ),
        patch("packages.biwenger_tools.bot.app.api_client.call_api") as mock_call,
        patch("packages.biwenger_tools.bot.app.send_telegram_message") as mock_send,
    ):
        resp = _post(client, _update(_VALID_CHAT, "📊 Analizar"))
    assert resp.status_code == 200
    mock_call.assert_not_called()
    markup = mock_send.call_args.kwargs.get("reply_markup")
    assert markup is not None
    # Manager picker is still INLINE (one-shot two-step flow).
    assert "inline_keyboard" in markup


# --- callback_query handling (inline keyboards — manager picker only) ---


def test_analizar_id_callback_calls_teams_with_filter(client):
    """A manager tap calls `/teams?manager=<id>` and edits the picker."""
    with (
        patch("packages.biwenger_tools.bot.app.answer_callback_query"),
        patch("packages.biwenger_tools.bot.app.edit_message_text") as mock_edit,
        patch("packages.biwenger_tools.bot.app.api_client.call_api") as mock_call,
    ):
        resp = _post(client, _callback_update(_VALID_CHAT, "analizar:7"))
    assert resp.status_code == 200
    mock_edit.assert_called_once()
    mock_call.assert_called_once_with(
        _API_URL, "/teams", method="GET", params={"manager": "7"}
    )


def test_analizar_all_callback_calls_teams_without_filter(client):
    """The TODOS tap fires `/teams` with no `manager` param (legacy flow)."""
    with (
        patch("packages.biwenger_tools.bot.app.answer_callback_query"),
        patch("packages.biwenger_tools.bot.app.edit_message_text"),
        patch("packages.biwenger_tools.bot.app.api_client.call_api") as mock_call,
    ):
        resp = _post(client, _callback_update(_VALID_CHAT, "analizar:all"))
    assert resp.status_code == 200
    mock_call.assert_called_once_with(_API_URL, "/teams", method="GET", params=None)


def test_emergencia_confirm_callback_calls_execute_with_query_params(client):
    """`e:c:<player>:<owner>:<amount>` → POST /emergency/clausulazo/execute
    with the same three ids the user saw and approved in the preview.
    The preview text stays intact (only its inline keyboard is stripped)
    and the "ejecutando…" status arrives as a fresh send."""
    with (
        patch("packages.biwenger_tools.bot.app.answer_callback_query"),
        patch(
            "packages.biwenger_tools.bot.app.edit_message_reply_markup"
        ) as mock_strip,
        patch("packages.biwenger_tools.bot.app.send_telegram_message") as mock_send,
        patch("packages.biwenger_tools.bot.app.api_client.call_api") as mock_call,
    ):
        resp = _post(
            client, _callback_update(_VALID_CHAT, "e:c:42:7:5000000:1800000000")
        )
    assert resp.status_code == 200
    # Preview keyboard removed (no text edit so the preview stays readable).
    mock_strip.assert_called_once()
    assert mock_strip.call_args.kwargs["reply_markup"] == {"inline_keyboard": []}
    # New "ejecutando…" message goes as a fresh send.
    mock_send.assert_called_once()
    assert "ejecutando" in mock_send.call_args.kwargs["text"].lower()
    mock_call.assert_called_once_with(
        _API_URL,
        "/emergency/clausulazo/execute",
        method="POST",
        params={
            "player_id": "42",
            "owner_id": "7",
            "amount": "5000000",
            "issued": "1800000000",
        },
    )


def test_an_emergencia_button_without_issue_time_is_passed_on_for_the_api_to_refuse(
    client,
):
    """A button pinned before `issued` existed still reaches the api, which
    answers it as stale instead of the tap dying silently."""
    with (
        patch("packages.biwenger_tools.bot.app.answer_callback_query"),
        patch(
            "packages.biwenger_tools.bot.app.edit_message_reply_markup"
        ) as mock_strip,
        patch("packages.biwenger_tools.bot.app.send_telegram_message") as mock_send,
        patch("packages.biwenger_tools.bot.app.api_client.call_api") as mock_call,
    ):
        resp = _post(client, _callback_update(_VALID_CHAT, "e:c:42:7:5000000"))
    assert resp.status_code == 200
    # Preview keyboard removed (no text edit so the preview stays readable).
    mock_strip.assert_called_once()
    assert mock_strip.call_args.kwargs["reply_markup"] == {"inline_keyboard": []}
    # New "ejecutando…" message goes as a fresh send.
    mock_send.assert_called_once()
    assert "ejecutando" in mock_send.call_args.kwargs["text"].lower()
    mock_call.assert_called_once_with(
        _API_URL,
        "/emergency/clausulazo/execute",
        method="POST",
        params={"player_id": "42", "owner_id": "7", "amount": "5000000"},
    )


def test_rebuild_confirm_callback_calls_rebuild_execute_with_plan_id(client):
    """`e:r:<plan_id>` → POST /emergency/rebuild/execute with that plan id.
    Mirrors `e:c:...`'s confirm flow but for the whole rebuild basket."""
    with (
        patch("packages.biwenger_tools.bot.app.answer_callback_query"),
        patch(
            "packages.biwenger_tools.bot.app.edit_message_reply_markup"
        ) as mock_strip,
        patch("packages.biwenger_tools.bot.app.send_telegram_message") as mock_send,
        patch("packages.biwenger_tools.bot.app.api_client.call_api") as mock_call,
    ):
        resp = _post(client, _callback_update(_VALID_CHAT, "e:r:abc123"))
    assert resp.status_code == 200
    mock_strip.assert_called_once()
    assert "reconstruyendo" in mock_send.call_args.kwargs["text"].lower()
    mock_call.assert_called_once_with(
        _API_URL,
        "/emergency/rebuild/execute",
        method="POST",
        params={"plan_id": "abc123"},
    )


def test_emergencia_selector_position_callback_refines_with_force_position(client):
    """`e:p:<position>` → POST /preview?force_position=<position>.
    Strips the selector keyboard so it can't be re-tapped."""
    with (
        patch("packages.biwenger_tools.bot.app.answer_callback_query"),
        patch(
            "packages.biwenger_tools.bot.app.edit_message_reply_markup"
        ) as mock_strip,
        patch("packages.biwenger_tools.bot.app.send_telegram_message"),
        patch("packages.biwenger_tools.bot.app.api_client.call_api") as mock_call,
    ):
        resp = _post(client, _callback_update(_VALID_CHAT, "e:p:3"))
    assert resp.status_code == 200
    mock_strip.assert_called_once()
    mock_call.assert_called_once_with(
        _API_URL,
        "/emergency/clausulazo/preview",
        method="POST",
        params={"force_position": "3"},
    )


def test_emergencia_selector_weakest_callback_refines_with_force_weakest(client):
    """`e:m` → POST /preview?force_weakest=1."""
    with (
        patch("packages.biwenger_tools.bot.app.answer_callback_query"),
        patch("packages.biwenger_tools.bot.app.edit_message_reply_markup"),
        patch("packages.biwenger_tools.bot.app.send_telegram_message"),
        patch("packages.biwenger_tools.bot.app.api_client.call_api") as mock_call,
    ):
        resp = _post(client, _callback_update(_VALID_CHAT, "e:m"))
    assert resp.status_code == 200
    mock_call.assert_called_once_with(
        _API_URL,
        "/emergency/clausulazo/preview",
        method="POST",
        params={"force_weakest": "1"},
    )


def test_emergencia_cancel_callback_edits_message_and_does_not_call_api(client):
    with (
        patch("packages.biwenger_tools.bot.app.answer_callback_query"),
        patch("packages.biwenger_tools.bot.app.edit_message_text") as mock_edit,
        patch("packages.biwenger_tools.bot.app.api_client.call_api") as mock_call,
    ):
        resp = _post(client, _callback_update(_VALID_CHAT, "e:n"))
    assert resp.status_code == 200
    mock_call.assert_not_called()
    text = mock_edit.call_args.kwargs.get("text", "")
    assert "cancelada" in text.lower()


def test_emergencia_confirm_with_malformed_payload_is_ignored(client):
    """A malformed `e:c:not_a_number` callback must not POST to /execute
    (Biwenger would 400 with no useful context). Drop on the floor."""
    with (
        patch("packages.biwenger_tools.bot.app.answer_callback_query"),
        patch("packages.biwenger_tools.bot.app.edit_message_text"),
        patch("packages.biwenger_tools.bot.app.api_client.call_api") as mock_call,
    ):
        resp = _post(client, _callback_update(_VALID_CHAT, "e:c:notanint:7:5000000"))
    assert resp.status_code == 200
    mock_call.assert_not_called()


def test_unknown_callback_prefix_is_ignored(client):
    with (
        patch("packages.biwenger_tools.bot.app.answer_callback_query"),
        patch("packages.biwenger_tools.bot.app.api_client.call_api") as mock_call,
    ):
        resp = _post(client, _callback_update(_VALID_CHAT, "bogus:value"))
    assert resp.status_code == 200
    mock_call.assert_not_called()


# --- /ofertas callback (o:a|r|i:<id>) handling ----------------------------


def test_ofertas_accept_callback_posts_decide_accepted(client):
    """`o:a:<id>` → POST /offers/decide?decision=accepted; keyboard stripped.
    Also: the callback ack carries a "⏳ Aceptando…" toast so the user gets
    instant feedback while the cold-start api PUT runs in background."""
    with (
        patch("packages.biwenger_tools.bot.app.answer_callback_query") as mock_ack,
        patch(
            "packages.biwenger_tools.bot.app.edit_message_reply_markup"
        ) as mock_strip,
        patch("packages.biwenger_tools.bot.app.api_client.call_api") as mock_call,
    ):
        resp = _post(client, _callback_update(_VALID_CHAT, "o:a:12345"))
    assert resp.status_code == 200
    mock_strip.assert_called_once()
    # answer_callback_query was called with the "⏳ Aceptando…" toast.
    ack_args = mock_ack.call_args
    assert ack_args.kwargs.get("text", "") or ack_args.args[-1:] == ()
    # The toast text is the third positional arg (token, cb_id, text=) — assert
    # via kwargs since the call uses keyword form.
    assert "Aceptando" in mock_ack.call_args.kwargs.get("text", "")
    mock_call.assert_called_once_with(
        _API_URL,
        "/offers/decide",
        method="POST",
        params={"offer_id": "12345", "decision": "accepted"},
    )


def test_ofertas_reject_callback_posts_decide_rejected(client):
    """`o:r:<id>` → POST /offers/decide?decision=rejected + "⏳ Rechazando…" toast."""
    with (
        patch("packages.biwenger_tools.bot.app.answer_callback_query") as mock_ack,
        patch("packages.biwenger_tools.bot.app.edit_message_reply_markup"),
        patch("packages.biwenger_tools.bot.app.api_client.call_api") as mock_call,
    ):
        resp = _post(client, _callback_update(_VALID_CHAT, "o:r:12345"))
    assert resp.status_code == 200
    assert "Rechazando" in mock_ack.call_args.kwargs.get("text", "")
    mock_call.assert_called_once_with(
        _API_URL,
        "/offers/decide",
        method="POST",
        params={"offer_id": "12345", "decision": "rejected"},
    )


def test_ofertas_ignore_callback_edits_message_and_does_not_call_api(client):
    """`o:i:<id>` strips the keyboard, writes "ignorada" across the offer,
    and never hits the api.

    The id used to be the whole message. It is no longer quoted because the
    offer it belongs to is right underneath — see `_verdict_over`."""
    with (
        patch("packages.biwenger_tools.bot.app.answer_callback_query"),
        patch("packages.biwenger_tools.bot.app.edit_message_reply_markup"),
        patch("packages.biwenger_tools.bot.app.edit_message_text") as mock_edit,
        patch("packages.biwenger_tools.bot.app.api_client.call_api") as mock_call,
    ):
        resp = _post(client, _callback_update(_VALID_CHAT, "o:i:12345"))
    assert resp.status_code == 200
    mock_call.assert_not_called()
    text = mock_edit.call_args.kwargs.get("text", "")
    assert "ignorada" in text.lower()


def test_ofertas_malformed_callback_is_ignored(client):
    """Garbage in the `o:` payload must not hit the api."""
    with (
        patch("packages.biwenger_tools.bot.app.answer_callback_query"),
        patch("packages.biwenger_tools.bot.app.api_client.call_api") as mock_call,
    ):
        resp = _post(client, _callback_update(_VALID_CHAT, "o:x:999"))
    assert resp.status_code == 200
    mock_call.assert_not_called()


def test_ofertas_non_int_offer_id_is_ignored(client):
    """`o:a:notanint` must NOT POST (would 400 server-side with no context)."""
    with (
        patch("packages.biwenger_tools.bot.app.answer_callback_query"),
        patch("packages.biwenger_tools.bot.app.edit_message_reply_markup"),
        patch("packages.biwenger_tools.bot.app.api_client.call_api") as mock_call,
    ):
        resp = _post(client, _callback_update(_VALID_CHAT, "o:a:notanint"))
    assert resp.status_code == 200
    mock_call.assert_not_called()


# --- /help, /version, unknown ---


def test_help_sends_message(client):
    with patch("packages.biwenger_tools.bot.app.send_telegram_message") as mock_send:
        resp = _post(client, _update(_VALID_CHAT, "/help"))
    assert resp.status_code == 200
    mock_send.assert_called_once()
    call_kwargs = mock_send.call_args.kwargs
    assert call_kwargs.get("chat_id") == _VALID_CHAT


def test_version_includes_bot_and_api(client):
    """`/version` includes the bot SHA and the api's /version response."""
    cfg.GIT_COMMIT = "abc1234"
    cfg.DEPLOY_TIME = "17/05/2026 14:00"
    api_meta = {
        "service": "biwenger-api",
        "commit": "def5678",
        "deploy_time": "18/05/2026 16:00",
    }
    with (
        patch(
            "packages.biwenger_tools.bot.app.api_client.get_api_version",
            return_value=api_meta,
        ),
        patch("packages.biwenger_tools.bot.app.send_telegram_message") as mock_send,
    ):
        resp = _post(client, _update(_VALID_CHAT, "/version"))
    assert resp.status_code == 200
    text = mock_send.call_args.kwargs.get("text", "")
    assert "abc1234" in text
    assert "17/05/2026 14:00" in text
    assert "def5678" in text
    assert "18/05/2026 16:00" in text


def test_version_tolerates_api_unreachable(client):
    """If biwenger-api /version fails, bot still reports its own version."""
    cfg.GIT_COMMIT = "abc1234"
    cfg.DEPLOY_TIME = "17/05/2026 14:00"
    with (
        patch(
            "packages.biwenger_tools.bot.app.api_client.get_api_version",
            return_value=None,
        ),
        patch("packages.biwenger_tools.bot.app.send_telegram_message") as mock_send,
    ):
        resp = _post(client, _update(_VALID_CHAT, "/version"))
    assert resp.status_code == 200
    text = mock_send.call_args.kwargs.get("text", "")
    assert "abc1234" in text
    assert "unreachable" in text


def test_unknown_command_is_ignored(client):
    with (
        patch("packages.biwenger_tools.bot.app.api_client.call_api") as mock_call,
        patch("packages.biwenger_tools.bot.app.send_telegram_message") as mock_send,
    ):
        resp = _post(client, _update(_VALID_CHAT, "/unknown"))
    assert resp.status_code == 200
    mock_call.assert_not_called()
    mock_send.assert_not_called()


def test_empty_body_does_not_crash(client):
    resp = client.post(
        "/telegram/webhook",
        data="",
        content_type="application/json",
        headers={"X-Telegram-Bot-Api-Secret-Token": _VALID_SECRET},
    )
    assert resp.status_code == 200


# --- Draft group: routing and command surface -----------------------------


@pytest.mark.parametrize(
    "command,path,method,params",
    [
        (
            "/soy Jorge",
            "/draft/register",
            "POST",
            {"telegram_user_id": "777", "name": "Jorge"},
        ),
        ("/estado", "/draft/state", "GET", None),
        (
            "/deshacer",
            "/draft/undo",
            "POST",
            {"telegram_user_id": "777"},
        ),
        ("/exportar", "/draft/export", "GET", None),
    ],
)
def test_draft_command_from_group_reaches_right_api_path(
    client, command, path, method, params
):
    with (
        patch(
            "packages.biwenger_tools.bot.app._call_draft_api",
            return_value={"message": "ok"},
        ) as mock_call,
        patch("packages.biwenger_tools.bot.app.send_telegram_message"),
    ):
        resp = _post(client, _group_update(_VALID_DRAFT_CHAT, command, "777"))
    assert resp.status_code == 200
    mock_call.assert_called_once_with(path, method, params)


def test_pick_command_calls_draft_pick_with_query(client):
    with (
        patch(
            "packages.biwenger_tools.bot.app._call_draft_api",
            return_value={"status": "ok", "message": "Fichado: Rodrygo"},
        ) as mock_call,
        patch("packages.biwenger_tools.bot.app.send_telegram_message") as mock_send,
    ):
        resp = _post(client, _group_update(_VALID_DRAFT_CHAT, "/pick Rodrygo", "777"))
    assert resp.status_code == 200
    mock_call.assert_called_once_with(
        "/draft/pick", "POST", {"telegram_user_id": "777", "query": "Rodrygo"}
    )
    assert "Fichado: Rodrygo" in mock_send.call_args.kwargs.get("text", "")


def test_pick_ambiguous_renders_candidate_keyboard(client):
    """An ambiguous /pick renders one button per candidate, callback_data
    `d:<requesting_user_id>:<player_id>` — so a later tap both resolves the
    player and can verify the tapper is the same user who ran /pick."""
    candidates = [
        {"player_id": 1, "name": "Rodrygo", "team": "Real Madrid", "price": 20_000_000},
        {"player_id": 2, "name": "Rodri", "team": "Man City", "price": 15_000_000},
    ]
    with (
        patch(
            "packages.biwenger_tools.bot.app._call_draft_api",
            return_value={
                "status": "ambiguous",
                "candidates": candidates,
                "message": "¿Cuál de estos?",
            },
        ),
        patch("packages.biwenger_tools.bot.app.send_telegram_message") as mock_send,
    ):
        resp = _post(client, _group_update(_VALID_DRAFT_CHAT, "/pick rodri", "777"))
    assert resp.status_code == 200
    markup = mock_send.call_args.kwargs.get("reply_markup")
    assert markup is not None
    rows = markup["inline_keyboard"]
    assert len(rows) == 2
    assert rows[0][0]["callback_data"] == "d:777:1"
    assert rows[1][0]["callback_data"] == "d:777:2"


def test_bare_soy_posts_the_manager_picker_instead_of_failing(client):
    """`/soy` with no name is what Telegram sends when the command is tapped
    from the `/` menu, so it must offer the managers rather than error out."""
    managers = [
        {"manager_id": 11, "name": "Ruben", "claimed_by": ""},
        {"manager_id": 22, "name": "Javi", "claimed_by": "999"},
    ]
    with (
        patch(
            "packages.biwenger_tools.bot.app._call_draft_api",
            return_value={"managers": managers, "message": "¿Quién eres?"},
        ) as mock_api,
        patch("packages.biwenger_tools.bot.app.send_telegram_message") as mock_send,
    ):
        resp = _post(client, _group_update(_VALID_DRAFT_CHAT, "/soy", "777"))
    assert resp.status_code == 200
    assert mock_api.call_args.args[0] == "/draft/managers"
    rows = mock_send.call_args.kwargs["reply_markup"]["inline_keyboard"]
    assert rows[0][0]["callback_data"] == "s:11"
    assert rows[0][1]["text"].startswith("✅")


def test_soy_picker_tap_registers_that_manager(client):
    with (
        patch(
            "packages.biwenger_tools.bot.app._call_draft_api",
            return_value={"message": "ok"},
        ) as mock_api,
        patch("packages.biwenger_tools.bot.app.send_telegram_message"),
        patch("packages.biwenger_tools.bot.app.answer_callback_query"),
    ):
        resp = _post(
            client, _callback_update(_VALID_DRAFT_CHAT, "s:22", from_user_id="777")
        )
    assert resp.status_code == 200
    path, _method, payload = mock_api.call_args.args[:3]
    assert path == "/draft/register"
    assert payload == {"telegram_user_id": "777", "manager_id": "22"}


def test_exportar_sends_one_message_per_manager_block(client):
    """`messages` carries pre-split blocks — a single 105-pick listing would
    blow past Telegram's 4096-char limit."""
    with (
        patch(
            "packages.biwenger_tools.bot.app._call_draft_api",
            return_value={
                "message": "resumen",
                "messages": ["Ruben\n1. Messi", "Javi"],
            },
        ),
        patch("packages.biwenger_tools.bot.app.send_telegram_message") as mock_send,
    ):
        resp = _post(client, _group_update(_VALID_DRAFT_CHAT, "/exportar", "777"))
    assert resp.status_code == 200
    sent = [c.kwargs["text"] for c in mock_send.call_args_list]
    assert sent == ["resumen", "Ruben\n1. Messi", "Javi"]


def test_bare_pick_asks_for_a_player_without_calling_the_api(client):
    with (
        patch("packages.biwenger_tools.bot.app._call_draft_api") as mock_api,
        patch("packages.biwenger_tools.bot.app.send_telegram_message") as mock_send,
    ):
        resp = _post(client, _group_update(_VALID_DRAFT_CHAT, "/pick", "777"))
    assert resp.status_code == 200
    mock_api.assert_not_called()
    assert "/pick" in mock_send.call_args.kwargs["text"]


def test_admin_command_from_draft_group_is_refused(client):
    """None of the owner-only commands are reachable from the draft group."""
    with (
        patch("packages.biwenger_tools.bot.app.api_client.call_api") as mock_call,
        patch("packages.biwenger_tools.bot.app._call_draft_api") as mock_draft_call,
        patch("packages.biwenger_tools.bot.app.send_telegram_message") as mock_send,
    ):
        resp = _post(client, _group_update(_VALID_DRAFT_CHAT, "/emergencia", "777"))
    assert resp.status_code == 200
    mock_call.assert_not_called()
    mock_draft_call.assert_not_called()
    mock_send.assert_not_called()


def test_group_message_does_not_consult_label_dispatch(client):
    """Plain chatter in the group that happens to match an admin menu label
    must not fire the matching admin action — the group branch must skip
    `_try_dispatch_label` entirely."""
    with (
        patch("packages.biwenger_tools.bot.app._try_dispatch_label") as mock_label,
        patch("packages.biwenger_tools.bot.app.api_client.call_api") as mock_call,
    ):
        resp = _post(client, _group_update(_VALID_DRAFT_CHAT, "🚨 Emergencia", "777"))
    assert resp.status_code == 200
    mock_label.assert_not_called()
    mock_call.assert_not_called()


def test_draft_command_from_unknown_chat_is_dropped(client):
    with patch("packages.biwenger_tools.bot.app._call_draft_api") as mock_call:
        resp = _post(client, _group_update("000111222", "/estado", "777"))
    assert resp.status_code == 200
    mock_call.assert_not_called()


def test_service_message_with_empty_text_is_ignored(client):
    """Telegram service messages (e.g. someone added to the group) carry a
    chat id but no `text` at all — must be dropped silently."""
    with (
        patch("packages.biwenger_tools.bot.app._call_draft_api") as mock_call,
        patch("packages.biwenger_tools.bot.app.send_telegram_message") as mock_send,
    ):
        resp = _post(client, _service_message_update(_VALID_DRAFT_CHAT))
    assert resp.status_code == 200
    mock_call.assert_not_called()
    mock_send.assert_not_called()


# --- Draft group: callback routing (d: prefix + confirm) -------------------


@pytest.mark.parametrize("data", ["e:n", "o:a:123", "analizar:1"])
def test_admin_callback_prefix_from_draft_group_is_refused(client, data):
    with (
        patch("packages.biwenger_tools.bot.app.answer_callback_query") as mock_ack,
        patch("packages.biwenger_tools.bot.app.api_client.call_api") as mock_call,
        patch("packages.biwenger_tools.bot.app.edit_message_text") as mock_edit,
        patch(
            "packages.biwenger_tools.bot.app.edit_message_reply_markup"
        ) as mock_strip,
    ):
        resp = _post(client, _callback_update(_VALID_DRAFT_CHAT, data))
    assert resp.status_code == 200
    mock_call.assert_not_called()
    mock_edit.assert_not_called()
    mock_strip.assert_not_called()
    mock_ack.assert_called_once()


def test_draft_pick_confirm_rejects_different_user(client):
    """Only the user who ran /pick may confirm the ambiguous candidate —
    a tap from anyone else must not call the api nor strip the keyboard."""
    with (
        patch("packages.biwenger_tools.bot.app.answer_callback_query") as mock_ack,
        patch("packages.biwenger_tools.bot.app._call_draft_api") as mock_call,
        patch(
            "packages.biwenger_tools.bot.app.edit_message_reply_markup"
        ) as mock_strip,
    ):
        resp = _post(
            client,
            _callback_update(_VALID_DRAFT_CHAT, "d:777:1234", from_user_id="888"),
        )
    assert resp.status_code == 200
    mock_call.assert_not_called()
    mock_strip.assert_not_called()
    toast = mock_ack.call_args.kwargs.get("text", "")
    assert "Solo quien pidió" in toast


def test_draft_pick_confirm_succeeds_for_requesting_user(client):
    with (
        patch("packages.biwenger_tools.bot.app.answer_callback_query"),
        patch(
            "packages.biwenger_tools.bot.app.edit_message_reply_markup"
        ) as mock_strip,
        patch("packages.biwenger_tools.bot.app.edit_message_text") as mock_edit,
        patch(
            "packages.biwenger_tools.bot.app._call_draft_api",
            return_value={"message": "Fichaje confirmado: Rodrygo"},
        ) as mock_call,
    ):
        resp = _post(
            client,
            _callback_update(_VALID_DRAFT_CHAT, "d:777:1234", from_user_id="777"),
        )
    assert resp.status_code == 200
    mock_strip.assert_called_once()
    mock_call.assert_called_once_with(
        "/draft/pick/confirm",
        "POST",
        {"telegram_user_id": "777", "player_id": 1234},
    )
    text = mock_edit.call_args.kwargs.get("text", "")
    assert "Rodrygo" in text


def test_draft_callback_from_unknown_chat_is_dropped(client):
    with patch("packages.biwenger_tools.bot.app._call_draft_api") as mock_call:
        resp = _post(
            client,
            _callback_update("000111222", "d:777:1234", from_user_id="777"),
        )
    assert resp.status_code == 200
    mock_call.assert_not_called()


def test_soy_picker_stays_up_for_the_rest_of_the_league(client):
    """Seven people register from one picker: the first tap must not strip
    it for the other six. A repeated tap is answered with nothing by the api."""
    with (
        patch(
            "packages.biwenger_tools.bot.app._call_draft_api",
            return_value={"message": "ok"},
        ),
        patch("packages.biwenger_tools.bot.app.send_telegram_message"),
        patch("packages.biwenger_tools.bot.app.answer_callback_query") as mock_ack,
        patch("packages.biwenger_tools.bot.app.edit_message_reply_markup") as mock_edit,
    ):
        resp = _post(
            client, _callback_update(_VALID_DRAFT_CHAT, "s:22", from_user_id="777")
        )
    assert resp.status_code == 200
    assert mock_ack.call_args.kwargs.get("text"), "acknowledge with a visible toast"
    mock_edit.assert_not_called()


def test_every_menu_action_has_a_slash_command(client):
    """Wiring an action into `_ACTION_ROUTES` and the menu is not enough — the
    typed command goes through an explicit `elif` chain, and `/comparar`
    shipped registered in Telegram, listed in the help and reachable by button,
    while typing it did nothing at all."""
    from packages.biwenger_tools.bot.app import _ACTION_ROUTES, _dispatch_action

    source = inspect.getsource(sys.modules["packages.biwenger_tools.bot.app"])
    dispatched = set(re.findall(r'_dispatch_action\(\s*"([a-z_]+)"', source))

    # `analizar` opens the manager picker instead of dispatching directly.
    missing = set(_ACTION_ROUTES) - dispatched - {"analizar"}
    assert not missing, f"acciones sin comando: {sorted(missing)}"
    assert _dispatch_action  # imported for the reader, not called here


def test_comparar_command_dispatches(client):
    with patch("packages.biwenger_tools.bot.app._dispatch_action") as mock:
        resp = _post(client, _update(_VALID_CHAT, "/comparar"))
    assert resp.status_code == 200
    mock.assert_called_once()
    assert mock.call_args[0][0] == "comparar"


def test_saldos_command_dispatches(client):
    with patch("packages.biwenger_tools.bot.app._dispatch_action") as mock:
        resp = _post(client, _update(_VALID_CHAT, "/saldos"))
    assert resp.status_code == 200
    mock.assert_called_once()
    assert mock.call_args[0][0] == "saldos"


# --- The decision is written onto the offer it settled --------------------

_OFFER_TEXT = (
    "📥 Oferta entrante\n\n"
    "Jugador: Neto (MED)\n"
    "Cantidad: 788.400 €\n"
    "Recomendación: ✅ ACEPTAR"
)


def test_accepting_writes_the_verdict_onto_the_offer_message(client):
    """The record has to say which offer it settled. "Oferta Aceptada · id
    1657307609" named neither the player nor the price, leaving the reader to
    correlate an id against the message above."""
    with (
        patch("packages.biwenger_tools.bot.app.answer_callback_query"),
        patch("packages.biwenger_tools.bot.app.edit_message_reply_markup"),
        patch("packages.biwenger_tools.bot.app.edit_message_text") as mock_edit,
        patch("packages.biwenger_tools.bot.app.api_client.call_api") as mock_call,
    ):
        resp = _post(
            client, _callback_update(_VALID_CHAT, "o:a:12345", text=_OFFER_TEXT)
        )
    assert resp.status_code == 200
    mock_call.assert_called_once()
    text = mock_edit.call_args.kwargs.get("text", "")
    assert "OFERTA ACEPTADA" in text
    assert "Neto (MED)" in text  # the offer is still readable underneath
    assert "788.400" in text


def test_rejecting_says_so_rather_than_reusing_the_accept_banner(client):
    with (
        patch("packages.biwenger_tools.bot.app.answer_callback_query"),
        patch("packages.biwenger_tools.bot.app.edit_message_reply_markup"),
        patch("packages.biwenger_tools.bot.app.edit_message_text") as mock_edit,
        patch("packages.biwenger_tools.bot.app.api_client.call_api"),
    ):
        _post(client, _callback_update(_VALID_CHAT, "o:r:12345", text=_OFFER_TEXT))
    text = mock_edit.call_args.kwargs.get("text", "")
    assert "OFERTA RECHAZADA" in text


def test_a_failed_decision_leaves_the_offer_unstamped(client):
    """The outcome is Biwenger's to confirm. Stamping "ACEPTADA" on a transfer
    the api refused would be a message that lies."""
    with (
        patch("packages.biwenger_tools.bot.app.answer_callback_query"),
        patch("packages.biwenger_tools.bot.app.edit_message_reply_markup"),
        patch("packages.biwenger_tools.bot.app.edit_message_text") as mock_edit,
        patch(
            "packages.biwenger_tools.bot.app.api_client.call_api",
            side_effect=RuntimeError("boom"),
        ),
        patch("packages.biwenger_tools.bot.app.send_telegram_message") as mock_send,
    ):
        _post(client, _callback_update(_VALID_CHAT, "o:a:12345", text=_OFFER_TEXT))

    banners = [
        c.kwargs.get("text", "")
        for c in mock_edit.call_args_list
        if "ACEPTADA" in c.kwargs.get("text", "")
    ]
    assert banners == []
    mock_send.assert_called_once()  # the error still reaches the chat


def test_the_echoed_offer_text_is_escaped_before_it_goes_back_out():
    """Telegram's HTML parser is strict and this repo has been bitten twice.
    The body comes back as plain text and is re-sent inside an HTML message,
    so a `&` in a player's name must not be able to drop the whole thing."""
    from packages.biwenger_tools.bot.app import _verdict_over

    out = _verdict_over("Jugador: Sanders & Co <b>", "✅ <b>OK</b>")
    assert "&amp;" in out and "&lt;b&gt;" in out
    assert "<b>OK</b>" in out  # the banner keeps its own markup


def test_a_verdict_without_the_original_text_is_still_sent():
    """Telegram omits `text` for a media message, and an older offer message
    may predate this. Degrade to the banner alone rather than an empty edit."""
    from packages.biwenger_tools.bot.app import _verdict_over

    assert _verdict_over("", "⏰ <b>IGNORADA</b>") == "⏰ <b>IGNORADA</b>"


# --- Portadas (image attachments) ---


def _photo_update(chat_id, caption="Titular", file_ids=("small", "big")):
    return {
        "update_id": 1,
        "message": {
            "chat": {"id": chat_id},
            "from": {"id": 1},
            "caption": caption,
            "photo": [{"file_id": f} for f in file_ids],
        },
    }


def _document_update(chat_id, caption="Titular", mime_type="image/jpeg"):
    return {
        "update_id": 1,
        "message": {
            "chat": {"id": chat_id},
            "from": {"id": 1},
            "caption": caption,
            "document": {"file_id": "doc-1", "mime_type": mime_type},
        },
    }


def test_owner_document_publishes_the_portada(client):
    with (
        patch(
            "packages.biwenger_tools.bot.app.api_client.call_api_json",
            return_value={"message": "📰 Portada publicada"},
        ) as mock_call,
        patch("packages.biwenger_tools.bot.app.send_telegram_message") as mock_send,
    ):
        resp = _post(client, _document_update(_VALID_CHAT, "2026-08-14 Titular"))

    assert resp.status_code == 200
    mock_call.assert_called_once_with(
        _API_URL,
        "/periodico/portada",
        payload={
            "file_id": "doc-1",
            "caption": "2026-08-14 Titular",
            "kind": "document",
        },
        timeout=180,
    )
    # Ack first, then whatever the api wrote — verbatim.
    assert mock_send.call_count == 2
    assert "📰 Portada publicada" in mock_send.call_args.kwargs["text"]


def test_owner_photo_sends_the_largest_size(client):
    with (
        patch(
            "packages.biwenger_tools.bot.app.api_client.call_api_json",
            return_value={"message": "ok"},
        ) as mock_call,
        patch("packages.biwenger_tools.bot.app.send_telegram_message"),
    ):
        resp = _post(client, _photo_update(_VALID_CHAT))

    assert resp.status_code == 200
    assert mock_call.call_args.kwargs["payload"]["file_id"] == "big"
    assert mock_call.call_args.kwargs["payload"]["kind"] == "photo"


def test_draft_group_photo_is_ignored(client):
    """The league supergroup must not be able to publish front pages — every
    member can post a photo there."""
    with (
        patch("packages.biwenger_tools.bot.app.api_client.call_api_json") as mock_call,
        patch("packages.biwenger_tools.bot.app.send_telegram_message") as mock_send,
    ):
        resp = _post(client, _photo_update(_VALID_DRAFT_CHAT))

    assert resp.status_code == 200
    mock_call.assert_not_called()
    mock_send.assert_not_called()


def test_portada_failure_is_reported_instead_of_leaving_the_ack_hanging(client):
    """The upload runs in a background thread; without this the owner watches
    "subiendo…" forever when the bucket refuses the write."""
    with (
        patch(
            "packages.biwenger_tools.bot.app.api_client.call_api_json",
            side_effect=ApiError(403, "403 Forbidden", {}),
        ),
        patch("packages.biwenger_tools.bot.app.send_telegram_message") as mock_send,
    ):
        resp = _post(client, _document_update(_VALID_CHAT))

    assert resp.status_code == 200
    assert "❌" in mock_send.call_args.kwargs["text"]
    assert "403 Forbidden" in mock_send.call_args.kwargs["text"]


def test_non_image_document_falls_through_to_the_text_path(client):
    """A CSV dropped in the owner chat is not a front page."""
    with (
        patch("packages.biwenger_tools.bot.app.api_client.call_api_json") as mock_call,
        patch("packages.biwenger_tools.bot.app.send_telegram_message"),
    ):
        resp = _post(client, _document_update(_VALID_CHAT, mime_type="text/csv"))

    assert resp.status_code == 200
    mock_call.assert_not_called()


# --- /pacto edits the non-aggression pact ---


def test_pacto_command_opens_the_pact_picker(client):
    """One toggle per rival manager, marked with its current state. Mine is
    absent: there is no pact with yourself."""
    fake_managers = [
        {"id": 1, "name": "Jorge", "is_me": True, "pacted": False},
        {"id": 2, "name": "Pablo", "is_me": False, "pacted": True},
        {"id": 3, "name": "Ana", "is_me": False, "pacted": False},
    ]
    with (
        patch(
            "packages.biwenger_tools.bot.app.api_client.list_pact_managers",
            return_value=fake_managers,
        ),
        patch("packages.biwenger_tools.bot.app.send_telegram_message") as mock_send,
    ):
        resp = _post(client, _update(_VALID_CHAT, "/pacto"))
    assert resp.status_code == 200
    rows = mock_send.call_args.kwargs["reply_markup"]["inline_keyboard"]
    assert [r[0]["callback_data"] for r in rows] == ["pact:2", "pact:3"]
    assert rows[0][0]["text"].startswith("🤝")
    assert rows[1][0]["text"].startswith("⚔️")


def test_pacto_command_says_it_is_working_before_the_picker_arrives(client):
    """The picker sits behind a cold start plus a Biwenger league call. Without
    a "procesando…" line the command looks ignored — and doing the fetch inside
    the webhook would block the worker past Telegram's timeout, which is how a
    slow call turns into a retried webhook and a duplicated picker."""
    with (
        patch(
            "packages.biwenger_tools.bot.app.api_client.list_pact_managers",
            return_value=[{"id": 2, "name": "Pablo", "is_me": False, "pacted": True}],
        ),
        patch("packages.biwenger_tools.bot.app.send_telegram_message") as mock_send,
    ):
        resp = _post(client, _update(_VALID_CHAT, "/pacto"))
    assert resp.status_code == 200
    first = mock_send.call_args_list[0].kwargs["text"]
    assert "procesando" in first.lower()
    # The picker still arrives, with its keyboard.
    assert mock_send.call_args_list[-1].kwargs.get("reply_markup") is not None


def test_reply_keyboard_pacto_label_opens_the_pact_picker(client):
    """The '🤝 Pacto' button opens the same picker as `/pacto` — it is a picker,
    not an api action, so it must not reach the generic dispatcher."""
    with (
        patch(
            "packages.biwenger_tools.bot.app.api_client.list_pact_managers",
            return_value=[{"id": 2, "name": "Pablo", "is_me": False, "pacted": True}],
        ),
        patch("packages.biwenger_tools.bot.app.api_client.call_api") as mock_call,
        patch("packages.biwenger_tools.bot.app.send_telegram_message") as mock_send,
    ):
        resp = _post(client, _update(_VALID_CHAT, "🤝 Pacto"))
    assert resp.status_code == 200
    mock_call.assert_not_called()
    rows = mock_send.call_args_list[-1].kwargs["reply_markup"]["inline_keyboard"]
    assert [r[0]["callback_data"] for r in rows] == ["pact:2"]


def test_every_menu_button_has_somewhere_to_go():
    """A button whose key is neither an api route nor a picker is dead on tap."""
    from packages.biwenger_tools.bot.app import _ACTION_ROUTES, _PICKER_ACTIONS

    keys = {k for k, _ in MAIN_MENU_ACTIONS + MORE_ACTIONS}
    dead = keys - set(_ACTION_ROUTES) - set(_PICKER_ACTIONS)
    assert not dead, f"botones sin destino: {sorted(dead)}"


def test_pacto_command_handles_a_fetch_failure(client):
    with (
        patch(
            "packages.biwenger_tools.bot.app.api_client.list_pact_managers",
            return_value=None,
        ),
        patch("packages.biwenger_tools.bot.app.send_telegram_message") as mock_send,
    ):
        resp = _post(client, _update(_VALID_CHAT, "/pacto"))
    assert resp.status_code == 200
    assert "No pude cargar el pacto" in mock_send.call_args.kwargs.get("text", "")


def test_pact_callback_toggles_the_manager_and_redraws_in_place(client):
    """The tap posts the toggle and edits the same message, so the picker
    stays one message however many managers get flipped.

    It redraws from the toggle's **own** response. `/pact/toggle` already
    returns the refreshed list, and re-fetching `/pact` afterwards paid for a
    second Biwenger league round trip per tap — which is what made the button
    feel like it had not registered.
    """
    with (
        patch("packages.biwenger_tools.bot.app.answer_callback_query"),
        patch(
            "packages.biwenger_tools.bot.app.api_client.call_api_json",
            return_value={
                "status": "ok",
                "manager_id": 2,
                "pacted": True,
                "managers": [
                    {"id": 2, "name": "Pablo", "is_me": False, "pacted": True}
                ],
            },
        ) as mock_call,
        patch(
            "packages.biwenger_tools.bot.app.api_client.list_pact_managers"
        ) as mock_refetch,
        patch("packages.biwenger_tools.bot.app.edit_message_text") as mock_edit,
    ):
        resp = _post(client, _callback_update(_VALID_CHAT, "pact:2"))
    assert resp.status_code == 200
    mock_call.assert_called_once_with(
        _API_URL, "/pact/toggle", payload={"manager_id": 2}
    )
    mock_refetch.assert_not_called()
    mock_edit.assert_called_once()
    rows = mock_edit.call_args.kwargs["reply_markup"]["inline_keyboard"]
    assert rows[0][0]["text"].startswith("🤝")


def test_pact_callback_acknowledges_the_tap_with_a_toast(client):
    """Between the tap and the redraw sits a cold start and a Biwenger call.
    Without a toast the button looks dead and gets tapped twice."""
    with (
        patch("packages.biwenger_tools.bot.app.answer_callback_query") as mock_ack,
        patch(
            "packages.biwenger_tools.bot.app.api_client.call_api_json",
            return_value={"managers": []},
        ),
        patch("packages.biwenger_tools.bot.app.edit_message_text"),
    ):
        resp = _post(client, _callback_update(_VALID_CHAT, "pact:2"))
    assert resp.status_code == 200
    assert mock_ack.call_args.kwargs.get("text", "")


def test_pact_callback_ignores_a_malformed_manager_id(client):
    with (
        patch("packages.biwenger_tools.bot.app.answer_callback_query"),
        patch("packages.biwenger_tools.bot.app.api_client.call_api_json") as mock_call,
        patch("packages.biwenger_tools.bot.app.edit_message_text"),
    ):
        resp = _post(client, _callback_update(_VALID_CHAT, "pact:nope"))
    assert resp.status_code == 200
    mock_call.assert_not_called()


# --- public league info: allowlisted private chats -------------------------

_MEMBER = "777"
_APP = "packages.biwenger_tools.bot.app"


def _private_update(user_id, text):
    """A private chat: Telegram gives it the sender's own id."""
    return {
        "update_id": 1,
        "message": {"chat": {"id": user_id}, "text": text, "from": {"id": user_id}},
    }


def _public_api(members=(777,), post_raises=None):
    """`call_api_json` double: GET /public/members answers the allowlist,
    every POST is recorded (and may raise)."""
    calls = []

    def fake(base_url, path, method="POST", payload=None, timeout=60):
        calls.append((method, path, payload))
        if path == "/public/check":
            return {"allowed": str(payload["chat_id"]) in {str(m) for m in members}}
        if method == "GET" and path == "/public/members":
            return {"members": list(members)}
        if post_raises:
            raise post_raises
        return {"members": list(members)}

    return fake, calls


def _posts(calls):
    """Every POST but the gate check, which every message makes."""
    return [
        (path, payload)
        for method, path, payload in calls
        if method == "POST" and path != "/public/check"
    ]


def _checks(calls):
    return [payload for _, path, payload in calls if path == "/public/check"]


def test_allowlisted_member_saldos_calls_the_public_api(client):
    fake, calls = _public_api()
    with (
        patch(f"{_APP}.api_client.call_api_json", side_effect=fake),
        patch(f"{_APP}.send_telegram_message"),
    ):
        _post(client, _private_update(_MEMBER, "/saldos"))
    assert _posts(calls) == [("/public/league/cash", {"chat_id": _MEMBER})]


def test_allowlisted_member_movimientos_calls_the_public_api(client):
    fake, calls = _public_api()
    with (
        patch(f"{_APP}.api_client.call_api_json", side_effect=fake),
        patch(f"{_APP}.send_telegram_message"),
    ):
        _post(client, _private_update(_MEMBER, "/movimientos"))
    assert _posts(calls) == [("/public/movements", {"chat_id": _MEMBER})]


def test_admin_command_from_a_public_member_gets_the_help_not_the_api(client):
    fake, calls = _public_api()
    with (
        patch(f"{_APP}.api_client.call_api_json", side_effect=fake),
        patch(f"{_APP}.api_client.call_api") as admin_call,
        patch(f"{_APP}.send_telegram_message") as send,
    ):
        _post(client, _private_update(_MEMBER, "/alinear"))
    admin_call.assert_not_called()
    assert _posts(calls) == []
    assert "/movimientos" in send.call_args.kwargs["text"]
    assert send.call_args.kwargs["chat_id"] == _MEMBER


def test_public_member_message_does_not_consult_label_dispatch(client):
    fake, _ = _public_api()
    with (
        patch(f"{_APP}.api_client.call_api_json", side_effect=fake),
        patch(f"{_APP}._try_dispatch_label") as label,
        patch(f"{_APP}.send_telegram_message"),
    ):
        _post(client, _private_update(_MEMBER, "💰 Saldos"))
    label.assert_not_called()


def test_admin_callback_from_a_public_member_is_refused(client):
    with (
        patch(f"{_APP}.api_client.call_api") as call,
        patch(f"{_APP}.api_client.call_api_json") as call_json,
    ):
        _post(client, _callback_update(_MEMBER, "o:a:1", from_user_id=_MEMBER))
    call.assert_not_called()
    call_json.assert_not_called()


def test_photo_from_a_public_member_is_ignored(client):
    body = {
        "update_id": 1,
        "message": {
            "chat": {"id": _MEMBER},
            "from": {"id": _MEMBER},
            "photo": [{"file_id": "f", "width": 10, "height": 10}],
            "caption": "Titular",
        },
    }
    with patch(f"{_APP}._handle_portada") as portada:
        _post(client, body)
    portada.assert_not_called()


def test_unlisted_private_chat_is_silently_ignored(client):
    fake, calls = _public_api(members=())
    with (
        patch(f"{_APP}.api_client.call_api_json", side_effect=fake),
        patch(f"{_APP}.send_telegram_message") as send,
    ):
        _post(client, _private_update(_MEMBER, "/saldos"))
    send.assert_not_called()
    assert _posts(calls) == []


def test_an_unlisted_group_is_ignored(client):
    fake, calls = _public_api(members=())
    with (
        patch(f"{_APP}.api_client.call_api_json", side_effect=fake),
        patch(f"{_APP}.send_telegram_message") as send,
    ):
        _post(client, _group_update("-100123", "/saldos", _MEMBER))
    send.assert_not_called()
    assert _posts(calls) == []


def test_a_group_the_owner_added_gets_the_public_set(client):
    """The owner can open a group with the bot and a mate, to see what the
    mate asks; it counts only once its own id is on the allowlist."""
    fake, calls = _public_api(members=(-100123,))
    with (
        patch(f"{_APP}.api_client.call_api_json", side_effect=fake),
        patch(f"{_APP}.send_telegram_message"),
    ):
        _post(
            client,
            _group_update("-100123", "/saldos@biwenger_tools_bot", _MEMBER),
        )
    assert _posts(calls) == [("/public/league/cash", {"chat_id": "-100123"})]


def test_an_unknown_chat_is_offered_to_the_owner_without_a_reply(client):
    fake, calls = _public_api(members=())
    body = _group_update("-100123", "/saldos", _MEMBER)
    body["message"]["chat"]["title"] = "Grupo Manu"
    with (
        patch(f"{_APP}.api_client.call_api_json", side_effect=fake),
        patch(f"{_APP}.send_telegram_message") as send,
    ):
        _post(client, body)
    send.assert_not_called()
    assert _checks(calls) == [{"chat_id": "-100123", "title": "Grupo Manu"}]


def test_publico_list_offers_unknown_chats_to_authorize(client):
    def fake(base_url, path, method="POST", payload=None, timeout=60):
        return {"members": [], "names": {}, "pending": {"-100123": "Grupo Manu"}}

    with (
        patch(f"{_APP}.api_client.call_api_json", side_effect=fake),
        patch(f"{_APP}.send_telegram_message") as send,
    ):
        _post(client, _update(_VALID_CHAT, "/publico"))
    button = send.call_args.kwargs["reply_markup"]["inline_keyboard"][0][0]
    assert button["callback_data"] == "pub:add:-100123"
    assert "Grupo Manu" in button["text"]


def test_publico_authorize_tap_adds_the_chat_and_scopes_its_menu(client):
    from packages.biwenger_tools.bot.setup_commands import PUBLIC_COMMANDS

    fake, calls = _public_api(members=(-100123,))
    with (
        patch(f"{_APP}.api_client.call_api_json", side_effect=fake),
        patch(f"{_APP}.answer_callback_query"),
        patch(f"{_APP}.edit_message_text"),
        patch(f"{_APP}.register_bot_commands") as register,
    ):
        _post(client, _callback_update(_VALID_CHAT, "pub:add:-100123"))
    assert _posts(calls) == [("/public/members", {"user_id": -100123, "action": "add"})]
    register.assert_called_once_with(
        "test-token", PUBLIC_COMMANDS, scope={"type": "chat", "chat_id": -100123}
    )


def test_removing_a_group_clears_its_menu(client):
    fake, _ = _public_api(members=())
    with (
        patch(f"{_APP}.api_client.call_api_json", side_effect=fake),
        patch(f"{_APP}.answer_callback_query"),
        patch(f"{_APP}.edit_message_text"),
        patch(f"{_APP}.delete_bot_commands") as delete,
    ):
        _post(client, _callback_update(_VALID_CHAT, "pub:rm:-100123"))
    delete.assert_called_once_with(
        "test-token", scope={"type": "chat", "chat_id": -100123}
    )


def test_a_removed_member_is_ignored_again(client):
    fake_in, _ = _public_api()
    fake_out, calls_out = _public_api(members=())
    with (
        patch(f"{_APP}.api_client.call_api_json", side_effect=fake_in),
        patch(f"{_APP}.send_telegram_message"),
    ):
        _post(client, _private_update(_MEMBER, "/ayuda"))
    with (
        patch(f"{_APP}.api_client.call_api_json", side_effect=fake_out),
        patch(f"{_APP}.send_telegram_message") as send,
    ):
        _post(client, _private_update(_MEMBER, "/saldos"))
    send.assert_not_called()
    assert _posts(calls_out) == []


def test_public_failure_hides_the_exception(client):
    fake, _ = _public_api(post_raises=RuntimeError("secret detail"))
    with (
        patch(f"{_APP}.api_client.call_api_json", side_effect=fake),
        patch(f"{_APP}.send_telegram_message") as send,
    ):
        _post(client, _private_update(_MEMBER, "/saldos"))
    last = send.call_args.kwargs["text"]
    assert "No disponible" in last
    assert "secret detail" not in last


def test_publico_adds_a_numeric_id(client):
    fake, calls = _public_api(members=(123456,))
    with (
        patch(f"{_APP}.api_client.call_api_json", side_effect=fake),
        patch(f"{_APP}.send_telegram_message"),
    ):
        _post(client, _update(_VALID_CHAT, "/publico 123456"))
    assert _posts(calls) == [("/public/members", {"user_id": 123456, "action": "add"})]


def test_publico_lists_members_with_remove_buttons(client):
    fake, _ = _public_api()
    with (
        patch(f"{_APP}.api_client.call_api_json", side_effect=fake),
        patch(f"{_APP}.send_telegram_message") as send,
    ):
        _post(client, _update(_VALID_CHAT, "/publico"))
    markup = send.call_args.kwargs["reply_markup"]
    assert markup["inline_keyboard"][0][0]["callback_data"] == "pub:rm:777"


def test_publico_remove_tap_redraws_in_place(client):
    fake, calls = _public_api(members=())
    with (
        patch(f"{_APP}.api_client.call_api_json", side_effect=fake),
        patch(f"{_APP}.answer_callback_query"),
        patch(f"{_APP}.edit_message_text") as edit,
    ):
        _post(client, _callback_update(_VALID_CHAT, "pub:rm:777", message_id=9))
    assert _posts(calls) == [("/public/members", {"user_id": 777, "action": "remove"})]
    assert edit.call_args.kwargs["message_id"] == 9


def test_publico_rejects_a_non_numeric_id(client):
    with (
        patch(f"{_APP}.api_client.call_api_json") as call_json,
        patch(f"{_APP}.send_telegram_message") as send,
    ):
        _post(client, _update(_VALID_CHAT, "/publico abc"))
    call_json.assert_not_called()
    assert "número" in send.call_args.kwargs["text"]


def test_publico_is_owner_only(client):
    fake, calls = _public_api()
    with (
        patch(f"{_APP}.api_client.call_api_json", side_effect=fake),
        patch(f"{_APP}.send_telegram_message") as send,
    ):
        _post(client, _private_update(_MEMBER, "/publico 1"))
        _post(client, _group_update(_VALID_DRAFT_CHAT, "/publico 1", _MEMBER))
    assert _posts(calls) == []
    assert "/movimientos" in send.call_args_list[0].kwargs["text"]


def test_publico_list_shows_each_member_by_name(client):
    def fake(base_url, path, method="POST", payload=None, timeout=60):
        return {"members": [777], "names": {"777": "Manu"}}

    with (
        patch(f"{_APP}.api_client.call_api_json", side_effect=fake),
        patch(f"{_APP}.send_telegram_message") as send,
    ):
        _post(client, _update(_VALID_CHAT, "/publico"))
    sent = send.call_args.kwargs
    assert "Manu" in sent["text"] and "777" in sent["text"]
    assert "Manu" in sent["reply_markup"]["inline_keyboard"][0][0]["text"]


def test_publico_adds_an_id_with_a_name(client):
    fake, calls = _public_api(members=(777,))
    with (
        patch(f"{_APP}.api_client.call_api_json", side_effect=fake),
        patch(f"{_APP}.send_telegram_message"),
    ):
        _post(client, _update(_VALID_CHAT, "/publico 777 Manu"))
    assert _posts(calls) == [
        ("/public/members", {"user_id": 777, "action": "add", "name": "Manu"})
    ]


# --- public /analizar ---


def _analizar_api(members=(-100123,)):
    calls = []

    def fake(base_url, path, method="POST", payload=None, timeout=60):
        calls.append((method, path, payload))
        if path == "/public/check":
            return {"allowed": str(payload["chat_id"]) in {str(m) for m in members}}
        if path == "/public/managers":
            return {"managers": [{"id": 2, "name": "Manu"}]}
        return {}

    return fake, calls


def test_public_analizar_opens_a_rivals_picker(client):
    fake, calls = _analizar_api()
    with (
        patch(f"{_APP}.api_client.call_api_json", side_effect=fake),
        patch(f"{_APP}.send_telegram_message") as send,
    ):
        _post(client, _group_update("-100123", "/analizar", _MEMBER))
    markup = send.call_args.kwargs["reply_markup"]
    assert markup["inline_keyboard"] == [[{"text": "👤 Manu", "callback_data": "pa:2"}]]
    assert ("POST", "/public/managers", {"chat_id": "-100123"}) in calls


def test_public_analizar_tap_calls_the_public_api(client):
    fake, calls = _analizar_api()
    with (
        patch(f"{_APP}.api_client.call_api_json", side_effect=fake),
        patch(f"{_APP}.answer_callback_query"),
        patch(f"{_APP}.edit_message_text"),
    ):
        _post(client, _callback_update("-100123", "pa:2", from_user_id=_MEMBER))
    assert ("POST", "/public/teams", {"chat_id": "-100123", "manager_id": 2}) in calls


def test_public_analizar_tap_from_an_unlisted_chat_is_ignored(client):
    fake, calls = _analizar_api(members=())
    with (
        patch(f"{_APP}.api_client.call_api_json", side_effect=fake),
        patch(f"{_APP}.answer_callback_query"),
        patch(f"{_APP}.edit_message_text") as edit,
    ):
        _post(client, _callback_update("-100123", "pa:2", from_user_id=_MEMBER))
    assert not [c for c in calls if c[1] == "/public/teams"]
    edit.assert_not_called()


def test_allowlisted_chat_top_calls_the_public_api(client):
    fake, calls = _public_api(members=(-100123,))
    with (
        patch(f"{_APP}.api_client.call_api_json", side_effect=fake),
        patch(f"{_APP}.send_telegram_message"),
    ):
        _post(client, _group_update("-100123", "/top", _MEMBER))
    assert _posts(calls) == [("/public/top", {"chat_id": "-100123"})]


def test_owner_top_calls_the_league_top_route(client):
    with (
        patch(f"{_APP}.api_client.call_api") as call,
        patch(f"{_APP}.send_telegram_message"),
    ):
        _post(client, _update(_VALID_CHAT, "/top"))
    assert call.call_args.args[1] == "/league/top"


# --- Who may act in the owner's chat ---------------------------------------


def test_only_the_owner_is_obeyed_in_the_owner_chat(client):
    """The owner's chat is a group: someone added to it is not the owner."""
    cfg.OWNER_TELEGRAM_ID = "42"
    with patch(f"{_APP}._handle_owner_message") as handle:
        _post(client, _group_update(_VALID_CHAT, "/saldos", 99))
        handle.assert_not_called()
        _post(client, _group_update(_VALID_CHAT, "/saldos", 42))
        handle.assert_called_once_with("/saldos")


def test_only_the_owner_s_taps_are_obeyed_in_the_owner_chat(client):
    cfg.OWNER_TELEGRAM_ID = "42"
    with (
        patch(f"{_APP}._handle_callback") as handle,
        patch(f"{_APP}.answer_callback_query"),
    ):
        _post(client, _callback_update(_VALID_CHAT, "m:version", from_user_id=99))
        handle.assert_not_called()
        _post(client, _callback_update(_VALID_CHAT, "m:version", from_user_id=42))
        handle.assert_called_once()


# --- The webhook never asks Telegram to redeliver ----------------------------


def test_a_handler_that_raises_still_answers_200(client):
    with patch(f"{_APP}._handle_owner_message", side_effect=RuntimeError("x")):
        resp = _post(client, _update(_VALID_CHAT, "/saldos"))
    assert resp.status_code == 200


def test_a_wrong_secret_is_still_a_401(client):
    assert (
        _post(client, _update(_VALID_CHAT, "/saldos"), secret="no").status_code == 401
    )


# --- Public chats --------------------------------------------------------------


def test_chatter_in_a_public_group_costs_no_api_call_and_no_reply(client):
    with (
        patch(f"{_APP}.api_client.call_api_json") as api,
        patch(f"{_APP}.send_telegram_message") as send,
    ):
        _post(client, _group_update("-100999", "jaja qué golazo", 5))
    api.assert_not_called()
    send.assert_not_called()


def test_a_superscript_is_not_a_chat_id():
    from packages.biwenger_tools.bot.app import _chat_number

    assert _chat_number("²") is None
    assert _chat_number("-100123") == -100123


# --- the public chats' buttons under the help ---


def test_the_public_help_carries_the_menu_buttons(client):
    fake, _ = _public_api()
    with (
        patch(f"{_APP}.api_client.call_api_json", side_effect=fake),
        patch(f"{_APP}.send_telegram_message") as send,
    ):
        _post(client, _private_update(_MEMBER, "/ayuda"))
    rows = send.call_args.kwargs["reply_markup"]["inline_keyboard"]
    data = [b.get("callback_data") for row in rows for b in row]
    assert {"pm:saldos", "pm:movimientos", "pm:analizar", "pm:top"} <= set(data)
    assert all(
        b["style"] == "primary" for row in rows for b in row if "callback_data" in b
    )


def test_a_public_menu_tap_runs_that_command(client):
    fake, calls = _public_api(members=(-100123,))
    with (
        patch(f"{_APP}.api_client.call_api_json", side_effect=fake),
        patch(f"{_APP}.answer_callback_query"),
        patch(f"{_APP}.send_telegram_message"),
    ):
        _post(client, _callback_update("-100123", "pm:saldos", from_user_id=_MEMBER))
    assert _posts(calls) == [("/public/league/cash", {"chat_id": "-100123"})]


def test_a_public_menu_tap_from_an_unlisted_chat_is_ignored(client):
    fake, calls = _public_api(members=())
    with (
        patch(f"{_APP}.api_client.call_api_json", side_effect=fake),
        patch(f"{_APP}.answer_callback_query") as ack,
        patch(f"{_APP}.send_telegram_message") as send,
    ):
        _post(client, _callback_update("-100123", "pm:saldos", from_user_id=_MEMBER))
    assert _posts(calls) == []
    send.assert_not_called()
    ack.assert_not_called()


def test_an_unknown_public_menu_key_does_nothing(client):
    fake, calls = _public_api(members=(-100123,))
    with (
        patch(f"{_APP}.api_client.call_api_json", side_effect=fake),
        patch(f"{_APP}.answer_callback_query"),
        patch(f"{_APP}.send_telegram_message") as send,
    ):
        _post(client, _callback_update("-100123", "pm:alinear", from_user_id=_MEMBER))
    assert _posts(calls) == []
    send.assert_not_called()


# --- /deshacer asks first; /liberar is routed ---


def test_deshacer_offers_a_button_naming_the_pick(client):
    body = {"status": "confirm", "pick_number": 23, "message": "¿Deshacer?"}
    with (
        patch("packages.biwenger_tools.bot.app._call_draft_api", return_value=body),
        patch("packages.biwenger_tools.bot.app.send_telegram_message") as mock_send,
    ):
        _post(client, _update(_VALID_DRAFT_CHAT, "/deshacer"))
    markup = mock_send.call_args.kwargs["reply_markup"]
    assert markup["inline_keyboard"][0][0]["callback_data"] == "u:23"
    assert markup["inline_keyboard"][0][0]["style"] == "danger"


def test_the_undo_button_sends_the_pick_it_names(client):
    with (
        patch("packages.biwenger_tools.bot.app.answer_callback_query"),
        patch("packages.biwenger_tools.bot.app.edit_message_reply_markup"),
        patch(
            "packages.biwenger_tools.bot.app._call_draft_api",
            return_value={"status": "reverted", "message": "ok"},
        ) as mock_call,
        patch("packages.biwenger_tools.bot.app.send_telegram_message"),
    ):
        _post(client, _callback_update(_VALID_DRAFT_CHAT, "u:23", from_user_id="999"))
    mock_call.assert_called_once_with(
        "/draft/undo", "POST", {"telegram_user_id": "999", "pick": "23"}
    )


def test_liberar_is_routed_with_the_caller(client):
    with (
        patch(
            "packages.biwenger_tools.bot.app._call_draft_api",
            return_value={"message": "ok"},
        ) as mock_call,
        patch("packages.biwenger_tools.bot.app.send_telegram_message"),
    ):
        _post(client, _update(_VALID_DRAFT_CHAT, "/liberar Javi"))
    assert mock_call.call_args.args[0] == "/draft/release"
    assert mock_call.call_args.args[2]["name"] == "Javi"


# --- Draft outcomes the api already posted ---


def test_a_pick_the_api_already_posted_is_not_posted_again(client):
    with (
        patch(
            "packages.biwenger_tools.bot.app._call_draft_api",
            return_value={
                "status": "applied",
                "message": "✅ Javi ficha",
                "sent": True,
            },
        ),
        patch("packages.biwenger_tools.bot.app.send_telegram_message") as mock_send,
    ):
        _post(client, _update(_VALID_DRAFT_CHAT, "/pick Rodrygo"))
    mock_send.assert_not_called()


def test_a_pick_from_an_api_that_did_not_post_is_relayed(client):
    with (
        patch(
            "packages.biwenger_tools.bot.app._call_draft_api",
            return_value={"status": "applied", "message": "✅ Javi ficha"},
        ),
        patch("packages.biwenger_tools.bot.app.send_telegram_message") as mock_send,
    ):
        _post(client, _update(_VALID_DRAFT_CHAT, "/pick Rodrygo"))
    assert mock_send.call_args.kwargs["text"] == "✅ Javi ficha"


def test_a_failed_pick_the_api_already_posted_is_not_reported_twice(client):
    body = {"status": "rejected", "message": "❌ falló", "sent": True}
    with (
        patch(
            "packages.biwenger_tools.bot.app._call_draft_api",
            side_effect=ApiError(500, "❌ falló", body),
        ),
        patch("packages.biwenger_tools.bot.app.send_telegram_message") as mock_send,
    ):
        _post(client, _update(_VALID_DRAFT_CHAT, "/pick Rodrygo"))
    mock_send.assert_not_called()


def test_a_draft_refusal_relays_the_api_text_not_the_url(client):
    body = {"message": "❌ El servidor del draft ha fallado."}
    with (
        patch(
            "packages.biwenger_tools.bot.app._call_draft_api",
            side_effect=ApiError(500, body["message"], body),
        ),
        patch("packages.biwenger_tools.bot.app.send_telegram_message") as mock_send,
    ):
        _post(client, _update(_VALID_DRAFT_CHAT, "/estado"))
    assert mock_send.call_args.kwargs["text"] == body["message"]
    assert mock_send.call_args.kwargs["chat_id"] == _VALID_DRAFT_CHAT


def test_a_draft_pick_timeout_says_it_is_still_running(client):
    with (
        patch(
            "packages.biwenger_tools.bot.app._call_draft_api",
            side_effect=requests.Timeout("read timed out"),
        ),
        patch("packages.biwenger_tools.bot.app.send_telegram_message") as mock_send,
    ):
        _post(client, _update(_VALID_DRAFT_CHAT, "/pick Rodrygo"))
    assert "tardando" in mock_send.call_args.kwargs["text"]


def test_draft_writes_get_a_longer_timeout_than_reads():
    with patch(
        "packages.biwenger_tools.bot.app.api_client.call_api_json", return_value={}
    ) as mock_call:
        bot_app._call_draft_api("/draft/pick", "POST", {})
        bot_app._call_draft_api("/draft/state", "GET", None)
    assert (
        mock_call.call_args_list[0].kwargs["timeout"] == bot_app.DRAFT_WRITE_TIMEOUT_S
    )
    assert mock_call.call_args_list[1].kwargs["timeout"] == 60


# --- /estado as a table with buttons, and the draft group's keyboard ---

_STATE_API = "packages.biwenger_tools.bot.app._call_draft_api"


def test_estado_is_a_rich_table_with_refresh_and_export(client):
    body = {"message": "texto", "rich": "<table></table>"}
    with (
        patch(_STATE_API, return_value=body),
        patch("packages.biwenger_tools.bot.app.send_rich_message") as rich,
    ):
        _post(client, _update(_VALID_DRAFT_CHAT, "/estado"))
    kwargs = rich.call_args.kwargs
    assert kwargs["rich_html"] == "<table></table>"
    assert kwargs["fallback_text"] == "texto"
    data = [b["callback_data"] for b in kwargs["reply_markup"]["inline_keyboard"][0]]
    assert data == ["r:estado", "x:export"]


def test_estado_without_a_table_sends_the_text_with_the_buttons(client):
    with (
        patch(_STATE_API, return_value={"message": "texto"}),
        patch("packages.biwenger_tools.bot.app.send_telegram_message") as send,
    ):
        _post(client, _update(_VALID_DRAFT_CHAT, "/estado"))
    assert send.call_args.kwargs["text"] == "texto"
    assert send.call_args.kwargs["reply_markup"]["inline_keyboard"]


def test_refresh_redraws_the_estado_in_place(client):
    with (
        patch("packages.biwenger_tools.bot.app.answer_callback_query"),
        patch(_STATE_API, return_value={"message": "t", "rich": "<p>n</p>"}),
        patch(
            "packages.biwenger_tools.bot.app.edit_rich_message", return_value=True
        ) as edit,
        patch("packages.biwenger_tools.bot.app.send_rich_message") as rich,
    ):
        _post(
            client,
            _callback_update(
                _VALID_DRAFT_CHAT, "r:estado", message_id=77, from_user_id="5"
            ),
        )
    assert edit.call_args.kwargs["message_id"] == 77
    rich.assert_not_called()


def test_export_button_runs_the_export(client):
    with (
        patch("packages.biwenger_tools.bot.app.answer_callback_query"),
        patch(_STATE_API, return_value={"message": "csv"}) as call,
        patch("packages.biwenger_tools.bot.app.send_telegram_message"),
    ):
        _post(client, _callback_update(_VALID_DRAFT_CHAT, "x:export", from_user_id="5"))
    assert call.call_args.args[:2] == ("/draft/export", "GET")


def test_a_draft_keyboard_label_runs_its_command(client):
    with (
        patch(_STATE_API, return_value={"message": "t", "rich": "<p>x</p>"}) as call,
        patch("packages.biwenger_tools.bot.app.send_rich_message"),
    ):
        _post(client, _update(_VALID_DRAFT_CHAT, "📊 Estado"))
    assert call.call_args.args[0] == "/draft/state"


def test_menu_pins_the_draft_keyboard(client):
    with patch("packages.biwenger_tools.bot.app.send_telegram_message") as send:
        _post(client, _update(_VALID_DRAFT_CHAT, "/menu"))
    keyboard = send.call_args.kwargs["reply_markup"]["keyboard"]
    assert [b["text"] for b in keyboard[0]] == ["📊 Estado", "📤 Exportar", "🙋 Soy"]


def test_chatter_that_contains_a_label_runs_nothing(client):
    with patch(_STATE_API) as call:
        _post(client, _update(_VALID_DRAFT_CHAT, "mirad el 📊 Estado de esto"))
    call.assert_not_called()


def test_the_draft_keyboard_offers_estado_exportar_and_soy():
    from packages.biwenger_tools.bot import menu

    labels = [b["text"] for b in menu.draft_reply_keyboard()["keyboard"][0]]
    assert labels == ["📊 Estado", "📤 Exportar", "🙋 Soy"]


# --- the public reply keyboard, for allowlisted chats ---


@pytest.mark.parametrize("command", ["/menu", "/teclado"])
def test_menu_pins_the_public_keyboard_and_refreshes_the_group_list(client, command):
    fake, _ = _public_api(members=(-100123,))
    with (
        patch(f"{_APP}.api_client.call_api_json", side_effect=fake),
        patch(f"{_APP}.send_telegram_message") as send,
        patch(f"{_APP}.register_bot_commands") as register,
    ):
        _post(client, _group_update("-100123", command, _MEMBER))
    keyboard = send.call_args.kwargs["reply_markup"]["keyboard"]
    assert [b["text"] for b in keyboard[0]] == ["💰 Saldos", "📋 Movimientos"]
    assert all(b["style"] == "primary" for row in keyboard for b in row)
    assert register.call_args.kwargs["scope"] == {"type": "chat", "chat_id": -100123}


def test_menu_in_a_private_chat_sets_no_chat_scoped_list(client):
    fake, _ = _public_api()
    with (
        patch(f"{_APP}.api_client.call_api_json", side_effect=fake),
        patch(f"{_APP}.send_telegram_message") as send,
        patch(f"{_APP}.register_bot_commands") as register,
    ):
        _post(client, _private_update(_MEMBER, "/menu"))
    assert "keyboard" in send.call_args.kwargs["reply_markup"]
    register.assert_not_called()


def test_a_public_keyboard_label_runs_its_command(client):
    fake, calls = _public_api(members=(-100123,))
    with (
        patch(f"{_APP}.api_client.call_api_json", side_effect=fake),
        patch(f"{_APP}.send_telegram_message"),
    ):
        _post(client, _group_update("-100123", "💰 Saldos", _MEMBER))
    assert _posts(calls) == [("/public/league/cash", {"chat_id": "-100123"})]


def test_group_chatter_still_costs_no_api_call(client):
    fake, calls = _public_api(members=(-100123,))
    with (
        patch(f"{_APP}.api_client.call_api_json", side_effect=fake),
        patch(f"{_APP}.send_telegram_message") as send,
    ):
        _post(client, _group_update("-100123", "qué saldos más tristes", _MEMBER))
    assert calls == []
    send.assert_not_called()


def test_a_label_from_an_unlisted_chat_is_ignored(client):
    fake, calls = _public_api(members=())
    with (
        patch(f"{_APP}.api_client.call_api_json", side_effect=fake),
        patch(f"{_APP}.send_telegram_message") as send,
    ):
        _post(client, _group_update("-100999", "💰 Saldos", _MEMBER))
    assert _posts(calls) == []
    send.assert_not_called()


# --- the situation, pick numbers on buttons, candidates seen by the asker ---

_DRAFT_API = "packages.biwenger_tools.bot.app._call_draft_api"
_SEND = "packages.biwenger_tools.bot.app.send_telegram_message"
_ACK = "packages.biwenger_tools.bot.app.answer_callback_query"


def test_ambiguous_candidates_are_shown_to_the_asker_only(client):
    body = {
        "status": "ambiguous",
        "pick_number": 9,
        "candidates": [{"player_id": 1, "name": "Rodri", "team": "X", "price": 1}],
        "message": "¿Cuál?",
    }
    with patch(_DRAFT_API, return_value=body), patch(_SEND, return_value=True) as send:
        _post(client, _group_update(_VALID_DRAFT_CHAT, "/pick rodri", "777"))
    assert send.call_count == 1
    assert send.call_args.kwargs["ephemeral"] == {"receiver_user_id": 777}
    button = send.call_args.kwargs["reply_markup"]["inline_keyboard"][0][0]
    assert button["callback_data"] == "d:777:1:9"


def test_ambiguous_candidates_go_public_when_the_private_send_fails(client):
    body = {
        "status": "ambiguous",
        "candidates": [{"player_id": 1, "name": "Rodri", "team": "X", "price": 1}],
        "message": "¿Cuál?",
    }
    with patch(_DRAFT_API, return_value=body), patch(_SEND, return_value=False) as send:
        _post(client, _group_update(_VALID_DRAFT_CHAT, "/pick rodri", "777"))
    assert send.call_count == 2
    assert "ephemeral" not in send.call_args.kwargs


def test_a_button_with_a_pick_number_sends_it(client):
    with (
        patch(_ACK),
        patch("packages.biwenger_tools.bot.app.edit_message_reply_markup"),
        patch(_DRAFT_API, return_value={"status": "applied", "sent": True}) as call,
        patch(_SEND),
    ):
        _post(
            client,
            _callback_update(_VALID_DRAFT_CHAT, "d:777:5:12", from_user_id="777"),
        )
    assert call.call_args.args[2] == {
        "telegram_user_id": "777",
        "player_id": 5,
        "pick": "12",
    }


def test_a_button_with_a_garbled_pick_number_is_dropped(client):
    with patch(_ACK), patch(_DRAFT_API) as call:
        _post(
            client, _callback_update(_VALID_DRAFT_CHAT, "d:777:5:x", from_user_id="777")
        )
    call.assert_not_called()


def test_the_situation_button_answers_the_tapper_only(client):
    body = {"status": "ok", "message": "💡", "reply_markup": {"inline_keyboard": []}}
    with (
        patch(_ACK) as ack,
        patch(_DRAFT_API, return_value=body) as call,
        patch(_SEND, return_value=True) as send,
    ):
        _post(
            client,
            _callback_update(
                _VALID_DRAFT_CHAT, "g:4", from_user_id="777", query_id="q-9"
            ),
        )
    assert call.call_args.args[:3] == (
        "/draft/situation",
        "POST",
        {"telegram_user_id": "777"},
    )
    assert send.call_args.kwargs["ephemeral"] == {
        "callback_query_id": "q-9",
        "receiver_user_id": 777,
    }
    ack.assert_called_once()


def test_situation_off_turn_is_a_toast(client):
    body = {"status": "rejected", "message": "Esto es <b>para quien</b> tiene el turno"}
    with (
        patch(_ACK) as ack,
        patch(_DRAFT_API, return_value=body),
        patch(_SEND) as send,
    ):
        _post(client, _callback_update(_VALID_DRAFT_CHAT, "g:4", from_user_id="777"))
    send.assert_not_called()
    assert ack.call_args.kwargs["text"] == "Esto es para quien tiene el turno"


def test_a_relayed_turn_message_keeps_its_keyboard(client):
    markup = {"inline_keyboard": [[{"text": "💡", "callback_data": "g:2"}]]}
    body = {"status": "applied", "message": "✅ ficha", "reply_markup": markup}
    with patch(_DRAFT_API, return_value=body), patch(_SEND) as send:
        _post(client, _update(_VALID_DRAFT_CHAT, "/pick Rodrygo"))
    assert send.call_args.kwargs["reply_markup"] == markup


# --- a member group becomes a supergroup ---


def _migration_update(chat_id, **ids):
    """Telegram's service notice of a group upgrade: `migrate_to_chat_id` in
    the old group, `migrate_from_chat_id` in the new supergroup."""
    return {
        "update_id": 1,
        "message": {"chat": {"id": chat_id, "title": "IA friends"}, **ids},
    }


def _migration_api(migrated):
    calls = []

    def fake(base_url, path, method="POST", payload=None, timeout=60):
        calls.append((path, payload))
        return {"migrated": migrated}

    return fake, calls


@pytest.mark.parametrize(
    "update",
    [
        _migration_update(-5, migrate_to_chat_id=-1005),
        _migration_update(-1005, migrate_from_chat_id=-5),
    ],
)
def test_a_member_group_upgrade_moves_its_access(client, update):
    fake, calls = _migration_api(migrated=True)
    with (
        patch(f"{_APP}.api_client.call_api_json", side_effect=fake),
        patch(f"{_APP}.register_bot_commands") as register,
        patch(f"{_APP}.send_telegram_message") as send,
    ):
        assert _post(client, update).status_code == 200
    assert calls == [("/public/members/migrate", {"from": -5, "to": -1005})]
    assert register.call_args.kwargs["scope"] == {"type": "chat", "chat_id": -1005}
    assert send.call_args.kwargs["chat_id"] == _VALID_CHAT
    assert "supergrupo" in send.call_args.kwargs["text"]


def test_an_unlisted_group_upgrade_tells_nobody(client):
    fake, calls = _migration_api(migrated=False)
    with (
        patch(f"{_APP}.api_client.call_api_json", side_effect=fake),
        patch(f"{_APP}.register_bot_commands") as register,
        patch(f"{_APP}.send_telegram_message") as send,
    ):
        _post(client, _migration_update(-7, migrate_to_chat_id=-1007))
    assert len(calls) == 1
    register.assert_not_called()
    send.assert_not_called()


def test_a_configured_chat_upgrade_is_not_sent_to_the_api(client):
    with (
        patch(f"{_APP}.api_client.call_api_json") as api,
        patch(f"{_APP}.send_telegram_message") as send,
    ):
        _post(
            client,
            _migration_update(int(_VALID_DRAFT_CHAT), migrate_to_chat_id=-1009),
        )
    api.assert_not_called()
    send.assert_not_called()
