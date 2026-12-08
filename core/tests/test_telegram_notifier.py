from unittest.mock import MagicMock

import pytest
import requests
import requests_mock

from core.sdk.telegram import (
    TELEGRAM_DELETE_COMMANDS_URL,
    TELEGRAM_EDIT_MESSAGE_URL,
    TELEGRAM_FILE_DOWNLOAD_URL,
    TELEGRAM_GET_FILE_URL,
    TELEGRAM_MAX_RICH_LENGTH,
    TELEGRAM_SEND_MESSAGE_URL,
    TELEGRAM_SEND_RICH_URL,
    TELEGRAM_SET_COMMANDS_URL,
    TELEGRAM_SET_MENU_BUTTON_URL,
    configure_bot_commands,
    download_telegram_file,
    edit_rich_message,
    extract_webhook_callback,
    extract_webhook_media,
    extract_webhook_update,
    parse_command,
    register_bot_commands,
    rich_paragraphs,
    rich_table,
    send_rich_message,
    send_telegram_message,
    send_telegram_photo,
    set_webhook,
    split_message,
    validate_webhook_secret,
)

TEST_BOT_TOKEN = "test_bot_token"
TEST_CHAT_ID = "123456789"


def test_send_telegram_message_success(caplog):
    with requests_mock.Mocker() as m:
        m.post(
            TELEGRAM_SEND_MESSAGE_URL.format(token=TEST_BOT_TOKEN),
            json={"ok": True},
            status_code=200,
        )

        ok = send_telegram_message(TEST_BOT_TOKEN, TEST_CHAT_ID, "hello <b>world</b>")

        assert ok is True
        assert m.called_once
        body = m.last_request.json()
        assert body["chat_id"] == TEST_CHAT_ID
        assert body["text"] == "hello <b>world</b>"
        assert body["parse_mode"] == "HTML"
        assert body["link_preview_options"] == {"is_disabled": True}
        assert "disable_web_page_preview" not in body
        assert any("Telegram message sent" in r.message for r in caplog.records)


def test_a_long_message_goes_out_in_parts_cut_on_line_breaks():
    line = "<b>" + "x" * 90 + "</b>"
    text = "\n".join([line] * 100)  # ~9,800 characters
    with requests_mock.Mocker() as m:
        m.post(
            TELEGRAM_SEND_MESSAGE_URL.format(token=TEST_BOT_TOKEN), json={"ok": True}
        )
        markup = {"inline_keyboard": [[{"text": "ok", "callback_data": "x"}]]}
        assert send_telegram_message(
            TEST_BOT_TOKEN, TEST_CHAT_ID, text, reply_markup=markup
        )
        bodies = [r.json() for r in m.request_history]
    assert len(bodies) == 3
    assert all(len(b["text"]) <= 4096 for b in bodies)
    assert all(b["text"].count("<b>") == b["text"].count("</b>") for b in bodies)
    assert "\n".join(b["text"] for b in bodies) == text
    assert [("reply_markup" in b) for b in bodies] == [False, False, True]


def test_an_ephemeral_message_carries_its_receiver():
    with requests_mock.Mocker() as m:
        m.post(
            TELEGRAM_SEND_MESSAGE_URL.format(token=TEST_BOT_TOKEN), json={"ok": True}
        )
        assert send_telegram_message(
            TEST_BOT_TOKEN, TEST_CHAT_ID, "solo tú", ephemeral={"receiver_user_id": 7}
        )
        body = m.last_request.json()
    assert body["ephemeral_message_parameters"] == {"receiver_user_id": 7}


def test_a_plain_message_has_no_ephemeral_parameters():
    with requests_mock.Mocker() as m:
        m.post(
            TELEGRAM_SEND_MESSAGE_URL.format(token=TEST_BOT_TOKEN), json={"ok": True}
        )
        send_telegram_message(TEST_BOT_TOKEN, TEST_CHAT_ID, "todos")
        assert "ephemeral_message_parameters" not in m.last_request.json()


def test_split_message_cuts_a_single_overlong_line_hard():
    parts = split_message("y" * 5000, limit=4096)
    assert [len(p) for p in parts] == [4096, 904]


def test_send_telegram_message_returns_false_and_logs_on_api_failure(caplog):
    """4xx/5xx must surface as `return False` (not just a log line) so
    callers can decide whether to swallow or re-raise. Auto-bid uses
    this to bubble HTML-parse 400s up to the bot as an actionable 500."""
    with requests_mock.Mocker() as m:
        m.post(TELEGRAM_SEND_MESSAGE_URL.format(token=TEST_BOT_TOKEN), status_code=500)
        ok = send_telegram_message(TEST_BOT_TOKEN, TEST_CHAT_ID, "hi")
        assert ok is False
        assert any(
            "Failed to send Telegram message" in r.message for r in caplog.records
        )


def test_a_failed_call_never_logs_the_token(caplog):
    """A `requests` error's text carries the URL, and the URL the token."""
    token = "123456:SECRET-TOKEN"
    with requests_mock.Mocker() as m:
        m.post(
            TELEGRAM_SEND_MESSAGE_URL.format(token=token),
            exc=requests.ConnectionError(f"Max retries exceeded with url: /bot{token}"),
        )
        assert send_telegram_message(token, TEST_CHAT_ID, "hi") is False
        m.post(TELEGRAM_SEND_MESSAGE_URL.format(token=token), status_code=400)
        assert send_telegram_message(token, TEST_CHAT_ID, "hi") is False
    logged = " ".join(f"{r.getMessage()} {r.__dict__}" for r in caplog.records)
    assert "SECRET-TOKEN" not in logged


def test_a_429_waits_and_sends_once_more(monkeypatch):
    waits = []
    monkeypatch.setattr("core.sdk.telegram._sleep", waits.append)
    with requests_mock.Mocker() as m:
        m.post(
            TELEGRAM_SEND_MESSAGE_URL.format(token=TEST_BOT_TOKEN),
            [
                {
                    "status_code": 429,
                    "json": {
                        "ok": False,
                        "error_code": 429,
                        "description": "Too Many Requests: retry after 3",
                        "parameters": {"retry_after": 3},
                    },
                },
                {"json": {"ok": True}},
            ],
        )
        assert send_telegram_message(TEST_BOT_TOKEN, TEST_CHAT_ID, "hi") is True
        assert m.call_count == 2
    assert waits == [3]


def test_a_timeout_is_not_sent_again():
    """The message may have arrived: a second send could duplicate it."""
    with requests_mock.Mocker() as m:
        m.post(
            TELEGRAM_SEND_MESSAGE_URL.format(token=TEST_BOT_TOKEN),
            exc=requests.ReadTimeout,
        )
        assert send_telegram_message(TEST_BOT_TOKEN, TEST_CHAT_ID, "hi") is False
        assert m.call_count == 1


def test_html_telegram_cannot_parse_is_sent_again_as_plain_text():
    refused = {
        "status_code": 400,
        "json": {
            "ok": False,
            "error_code": 400,
            "description": "Bad Request: can't parse entities: unclosed tag",
        },
    }
    with requests_mock.Mocker() as m:
        m.post(
            TELEGRAM_SEND_MESSAGE_URL.format(token=TEST_BOT_TOKEN),
            [refused, {"json": {"ok": True}}],
        )
        ok = send_telegram_message(TEST_BOT_TOKEN, TEST_CHAT_ID, "<b>A &amp; B <3")
        retry = m.request_history[-1].json()
    assert ok is True
    assert "parse_mode" not in retry and retry["text"] == "A & B <3"


def test_a_photo_caption_is_plain_text_by_default():
    url = f"https://api.telegram.org/bot{TEST_BOT_TOKEN}/sendPhoto"
    with requests_mock.Mocker() as m:
        m.post(url, json={"ok": True})
        assert send_telegram_photo(TEST_BOT_TOKEN, TEST_CHAT_ID, b"png", "A&B <3")
        assert "parse_mode" not in m.last_request.text


def test_set_webhook_says_when_telegram_refuses():
    url = f"https://api.telegram.org/bot{TEST_BOT_TOKEN}/setWebhook"
    with requests_mock.Mocker() as m:
        m.post(url, status_code=400, json={"ok": False, "description": "bad url"})
        assert set_webhook(TEST_BOT_TOKEN, "https://x", "s") is False
        m.post(url, json={"ok": True})
        assert set_webhook(TEST_BOT_TOKEN, "https://x", "s") is True
        assert m.last_request.json()["allowed_updates"] == [
            "message",
            "callback_query",
        ]


def test_an_empty_command_list_clears_the_scope():
    with requests_mock.Mocker() as m:
        m.post(
            TELEGRAM_DELETE_COMMANDS_URL.format(token=TEST_BOT_TOKEN), json={"ok": True}
        )
        m.post(
            TELEGRAM_SET_MENU_BUTTON_URL.format(token=TEST_BOT_TOKEN), json={"ok": True}
        )
        assert configure_bot_commands(TEST_BOT_TOKEN, []) is True
        methods = [r.url.rsplit("/", 1)[-1] for r in m.request_history]
    assert methods == ["deleteMyCommands", "setChatMenuButton"]


# --- parse_command ---


def test_parse_command_strips_botname():
    assert parse_command("/analizar@biwenger_bot") == "/analizar"


def test_parse_command_lowercases():
    assert parse_command("/HELP") == "/help"


def test_parse_command_strips_arguments():
    assert parse_command("/myteam foo bar") == "/myteam"


def test_parse_command_empty_string():
    assert parse_command("") == ""


def test_parse_command_whitespace_only():
    assert parse_command("   ") == ""


# --- validate_webhook_secret ---


def _mock_request(secret: str) -> MagicMock:
    req = MagicMock()
    req.headers.get = lambda key, default="": (
        secret if key == "X-Telegram-Bot-Api-Secret-Token" else default
    )
    return req


def test_validate_webhook_secret_match():
    assert validate_webhook_secret(_mock_request("abc123"), "abc123") is True


def test_validate_webhook_secret_mismatch():
    assert validate_webhook_secret(_mock_request("wrong"), "abc123") is False


def test_validate_webhook_secret_empty_header():
    assert validate_webhook_secret(_mock_request(""), "abc123") is False


def test_validate_webhook_secret_unconfigured_rejects_everything():
    """An unset secret must close the webhook, not open it: an empty header
    compared to an empty secret used to match."""
    assert validate_webhook_secret(_mock_request(""), "") is False
    assert validate_webhook_secret(_mock_request("anything"), "") is False


# --- extract_webhook_update ---


def _mock_json_request(body: dict) -> MagicMock:
    req = MagicMock()
    req.get_json = MagicMock(return_value=body)
    return req


def test_extract_webhook_update_normal():
    req = _mock_json_request(
        {
            "message": {
                "chat": {"id": 42},
                "text": "/help",
                "from": {"id": 999},
            }
        }
    )
    chat_id, text, user_id = extract_webhook_update(req)
    assert chat_id == "42"
    assert text == "/help"
    assert user_id == "999"


def test_extract_webhook_update_empty_body():
    req = MagicMock()
    req.get_json = MagicMock(return_value=None)
    chat_id, text, user_id = extract_webhook_update(req)
    assert chat_id == ""
    assert text == ""
    assert user_id == ""


def test_extract_webhook_update_strips_text_whitespace():
    req = _mock_json_request({"message": {"chat": {"id": 1}, "text": "  /random  "}})
    _, text, _user_id = extract_webhook_update(req)
    assert text == "/random"


def test_extract_webhook_update_no_text_key():
    req = _mock_json_request({"message": {"chat": {"id": 1}}})
    _, text, _user_id = extract_webhook_update(req)
    assert text == ""


def test_extract_webhook_update_no_from_key():
    """Telegram service messages (e.g. a user added to the group) carry a
    chat id but no `from`/`text` — must not raise."""
    req = _mock_json_request({"message": {"chat": {"id": 1}}})
    chat_id, text, user_id = extract_webhook_update(req)
    assert chat_id == "1"
    assert text == ""
    assert user_id == ""


# --- register_bot_commands / configure_bot_commands scope ---

TEST_COMMANDS = [{"command": "help", "description": "Show help"}]


def test_register_bot_commands_without_scope_omits_scope_field():
    with requests_mock.Mocker() as m:
        m.post(
            TELEGRAM_SET_COMMANDS_URL.format(token=TEST_BOT_TOKEN), json={"ok": True}
        )
        register_bot_commands(TEST_BOT_TOKEN, TEST_COMMANDS)
        body = m.last_request.json()
        assert "scope" not in body


def test_register_bot_commands_with_scope_sends_it():
    scope = {"type": "chat", "chat_id": TEST_CHAT_ID}
    with requests_mock.Mocker() as m:
        m.post(
            TELEGRAM_SET_COMMANDS_URL.format(token=TEST_BOT_TOKEN), json={"ok": True}
        )
        register_bot_commands(TEST_BOT_TOKEN, TEST_COMMANDS, scope=scope)
        body = m.last_request.json()
        assert body["scope"] == scope


def test_configure_bot_commands_without_scope_resets_menu_button():
    with requests_mock.Mocker() as m:
        m.post(
            TELEGRAM_SET_COMMANDS_URL.format(token=TEST_BOT_TOKEN), json={"ok": True}
        )
        m.post(
            TELEGRAM_SET_MENU_BUTTON_URL.format(token=TEST_BOT_TOKEN), json={"ok": True}
        )
        configure_bot_commands(TEST_BOT_TOKEN, TEST_COMMANDS)
        menu_calls = [
            r
            for r in m.request_history
            if r.url == TELEGRAM_SET_MENU_BUTTON_URL.format(token=TEST_BOT_TOKEN)
        ]
        assert len(menu_calls) == 1


def test_configure_bot_commands_with_scope_skips_menu_button_reset():
    scope = {"type": "chat", "chat_id": TEST_CHAT_ID}
    with requests_mock.Mocker() as m:
        m.post(
            TELEGRAM_SET_COMMANDS_URL.format(token=TEST_BOT_TOKEN), json={"ok": True}
        )
        m.post(
            TELEGRAM_SET_MENU_BUTTON_URL.format(token=TEST_BOT_TOKEN), json={"ok": True}
        )
        configure_bot_commands(TEST_BOT_TOKEN, TEST_COMMANDS, scope=scope)
        body = m.request_history[0].json()
        assert body["scope"] == scope
        menu_calls = [
            r
            for r in m.request_history
            if r.url == TELEGRAM_SET_MENU_BUTTON_URL.format(token=TEST_BOT_TOKEN)
        ]
        assert len(menu_calls) == 0


# --- extract_webhook_callback ---


def test_extract_webhook_callback_carries_the_tapped_message_text():
    """The body of the message the button sat under. Telegram always sends
    it and it was being dropped, which is why a decision confirmation could
    only quote an id — the offer's own text was one field away."""
    req = _mock_json_request(
        {
            "callback_query": {
                "id": "cb-1",
                "data": "o:a:12345",
                "message": {
                    "chat": {"id": 42},
                    "message_id": 7,
                    "text": "📥 Oferta entrante\nJugador: Neto (MED)",
                },
            }
        }
    )
    cb = extract_webhook_callback(req)
    assert cb["data"] == "o:a:12345"
    assert cb["message_id"] == 7
    assert "Neto (MED)" in cb["text"]


def test_extract_webhook_callback_defaults_the_text_when_absent():
    """A media message has no `text`; callers must get "" rather than None."""
    req = _mock_json_request(
        {
            "callback_query": {
                "id": "cb-1",
                "data": "o:i:1",
                "message": {"chat": {"id": 42}, "message_id": 7},
            }
        }
    )
    assert extract_webhook_callback(req)["text"] == ""


def test_extract_webhook_callback_returns_none_for_a_plain_message():
    assert extract_webhook_callback(_mock_json_request({"message": {}})) is None


# --- extract_webhook_media ---


def _media_request(message: dict) -> MagicMock:
    return _mock_json_request({"update_id": 1, "message": message})


def test_extract_webhook_media_prefers_the_document():
    """A document keeps the original bytes; the `photo` Telegram builds beside
    it is the recompressed copy, unreadable for a newspaper page."""
    req = _media_request(
        {
            "chat": {"id": 7},
            "from": {"id": 9},
            "caption": "  2026-08-14 Titular  ",
            "document": {"file_id": "doc-1", "mime_type": "image/jpeg"},
            "photo": [{"file_id": "small"}, {"file_id": "big"}],
        }
    )

    media = extract_webhook_media(req)

    assert media == {
        "chat_id": "7",
        "user_id": "9",
        "file_id": "doc-1",
        "caption": "2026-08-14 Titular",
        "kind": "document",
    }


def test_extract_webhook_media_takes_the_largest_photo():
    req = _media_request(
        {
            "chat": {"id": 7},
            "photo": [{"file_id": "s"}, {"file_id": "m"}, {"file_id": "l"}],
        }
    )

    media = extract_webhook_media(req)

    assert media["file_id"] == "l"
    assert media["kind"] == "photo"
    assert media["caption"] == ""


def test_extract_webhook_media_ignores_non_image_documents():
    """A PDF or a CSV dropped in the chat must fall through to the text path."""
    req = _media_request(
        {"chat": {"id": 7}, "document": {"file_id": "d", "mime_type": "text/csv"}}
    )

    assert extract_webhook_media(req) is None


def test_extract_webhook_media_ignores_text_updates():
    req = _media_request({"chat": {"id": 7}, "text": "/mercado"})

    assert extract_webhook_media(req) is None


# --- download_telegram_file ---


def test_download_telegram_file_resolves_path_then_fetches():
    with requests_mock.Mocker() as m:
        m.get(
            TELEGRAM_GET_FILE_URL.format(token=TEST_BOT_TOKEN),
            json={"ok": True, "result": {"file_path": "photos/f.jpg"}},
        )
        m.get(
            TELEGRAM_FILE_DOWNLOAD_URL.format(
                token=TEST_BOT_TOKEN, path="photos/f.jpg"
            ),
            content=b"\xff\xd8\xffbytes",
        )

        assert download_telegram_file(TEST_BOT_TOKEN, "file-1") == b"\xff\xd8\xffbytes"


def test_download_telegram_file_raises_when_getfile_refuses():
    """getFile 400s on anything over 20 MB — the bytes are simply unreachable,
    so the caller has to tell the operator rather than retry."""
    with requests_mock.Mocker() as m:
        m.get(
            TELEGRAM_GET_FILE_URL.format(token=TEST_BOT_TOKEN),
            json={"ok": False, "description": "file is too big"},
            status_code=400,
        )

        with pytest.raises(requests.RequestException) as raised:
            download_telegram_file(TEST_BOT_TOKEN, "huge")
    assert TEST_BOT_TOKEN not in str(raised.value)


def test_a_rich_message_goes_out_as_html_content():
    with requests_mock.Mocker() as m:
        rich = m.post(
            TELEGRAM_SEND_RICH_URL.format(token=TEST_BOT_TOKEN), json={"ok": True}
        )
        text = m.post(
            TELEGRAM_SEND_MESSAGE_URL.format(token=TEST_BOT_TOKEN), json={"ok": True}
        )
        assert send_rich_message(TEST_BOT_TOKEN, TEST_CHAT_ID, "<p>x</p>", "x") is True
    assert rich.last_request.json() == {
        "chat_id": TEST_CHAT_ID,
        "rich_message": {"html": "<p>x</p>"},
    }
    assert not text.called


def test_a_refused_rich_message_is_sent_as_its_text_fallback():
    with requests_mock.Mocker() as m:
        m.post(
            TELEGRAM_SEND_RICH_URL.format(token=TEST_BOT_TOKEN),
            status_code=400,
            json={"ok": False, "description": "Bad Request: unsupported tag"},
        )
        text = m.post(
            TELEGRAM_SEND_MESSAGE_URL.format(token=TEST_BOT_TOKEN), json={"ok": True}
        )
        assert send_rich_message(TEST_BOT_TOKEN, TEST_CHAT_ID, "<p>x</p>", "<b>x</b>")
    assert text.last_request.json()["text"] == "<b>x</b>"


def test_a_rich_message_over_the_limit_goes_straight_to_text():
    with requests_mock.Mocker() as m:
        rich = m.post(
            TELEGRAM_SEND_RICH_URL.format(token=TEST_BOT_TOKEN), json={"ok": True}
        )
        m.post(
            TELEGRAM_SEND_MESSAGE_URL.format(token=TEST_BOT_TOKEN), json={"ok": True}
        )
        too_long = "x" * (TELEGRAM_MAX_RICH_LENGTH + 1)
        assert send_rich_message(TEST_BOT_TOKEN, TEST_CHAT_ID, too_long, "short")
    assert not rich.called


def test_rich_paragraphs_turn_blank_lines_into_paragraphs_and_breaks_into_br():
    assert rich_paragraphs("<b>A</b>\n  b\n\nc") == "<p><b>A</b><br>b</p><p>c</p>"


def test_a_rich_table_aligns_numbers_right_and_spans_the_total_label():
    table = rich_table([["A", "1"]], header=["N", "V"], right=(1,), total=("T", "1"))
    assert table == (
        "<table striped compact>"
        '<tr><th>N</th><th align="right">V</th></tr>'
        '<tr><td>A</td><td align="right">1</td></tr>'
        '<tr><td colspan="1"><b>T</b></td><td align="right"><b>1</b></td></tr>'
        "</table>"
    )


def test_a_stray_lt_keeps_the_text_after_it_in_the_plain_resend():
    refused = {
        "status_code": 400,
        "json": {"ok": False, "description": "Bad Request: can't parse entities"},
    }
    with requests_mock.Mocker() as m:
        m.post(
            TELEGRAM_SEND_MESSAGE_URL.format(token=TEST_BOT_TOKEN),
            [refused, {"json": {"ok": True}}],
        )
        send_telegram_message(TEST_BOT_TOKEN, TEST_CHAT_ID, "<b>a</b> <3 b > c")
        retry = m.request_history[-1].json()
    assert retry["text"] == "a <3 b > c"


def test_a_non_ascii_secret_header_is_refused_not_an_error():
    request = MagicMock()
    request.headers = {"X-Telegram-Bot-Api-Secret-Token": "sécret"}
    assert validate_webhook_secret(request, "secret") is False


def test_edit_and_answer_helpers_say_whether_telegram_took_them():
    from core.sdk.telegram import (
        TELEGRAM_ANSWER_CALLBACK_URL,
        TELEGRAM_EDIT_MESSAGE_URL,
        answer_callback_query,
        edit_message_text,
    )

    with requests_mock.Mocker() as m:
        m.post(
            TELEGRAM_EDIT_MESSAGE_URL.format(token=TEST_BOT_TOKEN), json={"ok": True}
        )
        m.post(
            TELEGRAM_ANSWER_CALLBACK_URL.format(token=TEST_BOT_TOKEN),
            status_code=400,
            json={"ok": False, "description": "query is too old"},
        )
        assert edit_message_text(TEST_BOT_TOKEN, TEST_CHAT_ID, 1, "x") is True
        assert answer_callback_query(TEST_BOT_TOKEN, "q") is False


def test_edit_rich_message_sends_the_rich_html():
    with requests_mock.Mocker() as m:
        m.post(
            TELEGRAM_EDIT_MESSAGE_URL.format(token=TEST_BOT_TOKEN), json={"ok": True}
        )
        assert edit_rich_message(TEST_BOT_TOKEN, TEST_CHAT_ID, 5, "<p>x</p>")
        body = m.last_request.json()
    assert body["rich_message"] == {"html": "<p>x</p>"} and body["message_id"] == 5


def test_an_edit_that_changes_nothing_counts_as_done():
    with requests_mock.Mocker() as m:
        m.post(
            TELEGRAM_EDIT_MESSAGE_URL.format(token=TEST_BOT_TOKEN),
            status_code=400,
            json={
                "ok": False,
                "description": "Bad Request: message is not modified",
            },
        )
        assert edit_rich_message(TEST_BOT_TOKEN, TEST_CHAT_ID, 5, "<p>x</p>")
