"""Tests for the Chuck Norris bot webhook."""

from unittest.mock import patch

import pytest

import packages.chucknorris_bot.bot.config as cfg
from core.sdk.telegram import parse_command
from packages.chucknorris_bot.bot.app import _fetch_joke, app

_VALID_SECRET = "test-secret"


@pytest.fixture(autouse=True)
def patch_config():
    cfg.TELEGRAM_BOT_TOKEN = "test-token"
    cfg.TELEGRAM_WEBHOOK_SECRET = _VALID_SECRET
    yield


@pytest.fixture
def client():
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


def _update(chat_id, text):
    return {"update_id": 1, "message": {"chat": {"id": chat_id}, "text": text}}


def _post(client, body, secret=_VALID_SECRET):
    return client.post(
        "/telegram/webhook",
        json=body,
        headers={"X-Telegram-Bot-Api-Secret-Token": secret},
    )


# --- Auth ---


def test_wrong_secret_returns_401(client):
    resp = _post(client, _update("123", "/help"), secret="wrong")
    assert resp.status_code == 401


def test_correct_secret_returns_200(client):
    with patch("packages.chucknorris_bot.bot.app.send_telegram_message"):
        resp = _post(client, _update("123", "/help"))
    assert resp.status_code == 200


# --- Commands ---


def test_help_attaches_persistent_reply_keyboard(client):
    """`/help` (and `/start` via the alias) sends the welcome text +
    the persistent reply keyboard so the fact-category buttons appear
    natively below the input field."""
    with patch("packages.chucknorris_bot.bot.app.send_telegram_message") as mock_send:
        resp = _post(client, _update("123", "/help"))
    assert resp.status_code == 200
    mock_send.assert_called_once()
    markup = mock_send.call_args.kwargs.get("reply_markup")
    assert markup is not None
    assert markup.get("is_persistent") is True
    flattened = [b["text"] for row in markup["keyboard"] for b in row]
    assert "🎲 Random" in flattened
    assert "💻 Dev" in flattened
    assert markup["keyboard"][0] == [{"text": "🎲 Random", "style": "primary"}]
    assert markup.get("input_field_placeholder")


@pytest.mark.parametrize("command", ["/start", "/menu"])
def test_start_attaches_persistent_reply_keyboard(client, command):
    with patch("packages.chucknorris_bot.bot.app.send_telegram_message") as mock_send:
        resp = _post(client, _update("123", command))
    assert resp.status_code == 200
    markup = mock_send.call_args.kwargs.get("reply_markup")
    assert markup is not None
    assert markup.get("is_persistent") is True


# --- Reply-keyboard label routing ---


@pytest.mark.parametrize(
    "label,expected_category",
    [
        ("🎲 Random", None),  # random → no category arg to _fetch_joke
        ("🧪 Science", "science"),
        ("🍔 Food", "food"),
        ("🐶 Animal", "animal"),
        ("🐾 Animal", "animal"),
        ("💻 Dev", "dev"),
    ],
)
def test_reply_keyboard_label_dispatches_joke(client, label, expected_category):
    """Tapping a keyboard button sends the label as plain text; the bot
    routes it to `_fetch_joke(category)` and replies with the result."""
    with (
        patch(
            "packages.chucknorris_bot.bot.app._fetch_joke", return_value="A joke."
        ) as mock_fetch,
        patch("packages.chucknorris_bot.bot.app.send_telegram_message") as mock_send,
    ):
        resp = _post(client, _update("123", label))
    assert resp.status_code == 200
    mock_fetch.assert_called_once_with(expected_category)
    mock_send.assert_called_once()
    assert mock_send.call_args.kwargs["text"] == "A joke."


def test_version_returns_commit_and_deploy_time(client):
    """`/version` returns the bot SHA + deploy timestamp injected by CI."""
    cfg.GIT_COMMIT = "abc1234"
    cfg.DEPLOY_TIME = "17/05/2026 14:00"
    with patch("packages.chucknorris_bot.bot.app.send_telegram_message") as mock_send:
        resp = _post(client, _update("123", "/version"))
    assert resp.status_code == 200
    text = mock_send.call_args.kwargs.get("text", "")
    assert "abc1234" in text
    assert "17/05/2026 14:00" in text


def test_random_fetches_and_sends(client):
    with (
        patch(
            "packages.chucknorris_bot.bot.app._fetch_joke", return_value="A joke."
        ) as mock_fetch,
        patch("packages.chucknorris_bot.bot.app.send_telegram_message") as mock_send,
    ):
        resp = _post(client, _update("123", "/random"))
    assert resp.status_code == 200
    # Goes through `_send_joke(chat_id, None)` → fetches with no category.
    mock_fetch.assert_called_once_with(None)
    mock_send.assert_called_once()
    assert mock_send.call_args.kwargs["text"] == "A joke."


@pytest.mark.parametrize("category", ["science", "food", "animal", "dev"])
def test_category_command_fetches_with_category(client, category):
    with (
        patch(
            "packages.chucknorris_bot.bot.app._fetch_joke", return_value="A joke."
        ) as mock_fetch,
        patch("packages.chucknorris_bot.bot.app.send_telegram_message"),
    ):
        resp = _post(client, _update("123", f"/{category}"))
    assert resp.status_code == 200
    mock_fetch.assert_called_once_with(category)


def test_unknown_command_is_ignored(client):
    with patch("packages.chucknorris_bot.bot.app.send_telegram_message") as mock_send:
        resp = _post(client, _update("123", "/unknown"))
    assert resp.status_code == 200
    mock_send.assert_not_called()


def test_command_with_botname_suffix_is_parsed(client):
    with patch("packages.chucknorris_bot.bot.app.send_telegram_message") as mock_send:
        resp = _post(client, _update("123", "/help@chucknorris_bot"))
    assert resp.status_code == 200
    mock_send.assert_called_once()


def test_empty_body_does_not_crash(client):
    resp = client.post(
        "/telegram/webhook",
        data="",
        content_type="application/json",
        headers={"X-Telegram-Bot-Api-Secret-Token": _VALID_SECRET},
    )
    assert resp.status_code == 200


def test_message_without_text_is_ignored(client):
    body = {"update_id": 1, "message": {"chat": {"id": "123"}}}
    with patch("packages.chucknorris_bot.bot.app.send_telegram_message") as mock_send:
        resp = _post(client, body)
    assert resp.status_code == 200
    mock_send.assert_not_called()


# --- parse_command (from core) ---


def test_parse_command_strips_botname():
    assert parse_command("/random@mybot") == "/random"


def test_parse_command_lowercase():
    assert parse_command("/HELP") == "/help"


def test_parse_command_empty():
    assert parse_command("") == ""


# --- _fetch_joke ---


def test_fetch_joke_returns_joke():
    with patch("packages.chucknorris_bot.bot.app.requests.get") as mock_get:
        mock_get.return_value.status_code = 200
        mock_get.return_value.raise_for_status = lambda: None
        mock_get.return_value.json.return_value = {
            "value": "Chuck Norris can divide by zero."
        }
        result = _fetch_joke()
    assert result == "Chuck Norris can divide by zero."


def test_fetch_joke_with_category_appends_param():
    with patch("packages.chucknorris_bot.bot.app.requests.get") as mock_get:
        mock_get.return_value.raise_for_status = lambda: None
        mock_get.return_value.json.return_value = {"value": "Science joke."}
        _fetch_joke("science")
    call_url = mock_get.call_args[0][0]
    assert "category=science" in call_url


def test_fetch_joke_handles_error():
    with patch(
        "packages.chucknorris_bot.bot.app.requests.get",
        side_effect=RuntimeError("timeout"),
    ):
        result = _fetch_joke()
    assert "Chuck Norris" in result


# --- Home-screen icon ---


def test_the_landing_page_names_and_icons_itself_for_the_home_screen(client):
    """Without these, iOS draws the first letter of the <title> and offers the
    whole title as the name."""
    body = client.get("/").get_data(as_text=True)

    assert '<meta name="apple-mobile-web-app-title" content="ChuckBot">' in body
    assert 'rel="apple-touch-icon"' in body
    assert '<link rel="manifest" href="/manifest.webmanifest">' in body
    assert client.get("/static/apple-touch-icon.png").status_code == 200


def test_the_manifest_names_the_bot_and_serves_every_icon(client):
    response = client.get("/manifest.webmanifest")

    assert response.status_code == 200
    assert response.mimetype == "application/manifest+json"
    manifest = response.get_json(force=True)
    assert manifest["short_name"] == "ChuckBot"
    assert manifest["start_url"] == "/"
    sizes = {icon["sizes"] for icon in manifest["icons"]}
    assert {"192x192", "512x512"} <= sizes
    assert any(icon.get("purpose") == "maskable" for icon in manifest["icons"])
    for icon in manifest["icons"]:
        assert client.get(icon["src"]).status_code == 200, icon["src"]


# --- Landing page: headers and structure ---


def test_the_landing_sends_the_security_headers_and_a_strict_csp(client):
    response = client.get("/")

    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert "Strict-Transport-Security" in response.headers
    csp = response.headers["Content-Security-Policy"]
    assert "script-src 'none'" in csp
    assert "frame-ancestors 'none'" in csp
    nonce = csp.split("'nonce-")[1].split("'")[0]
    assert f'<style nonce="{nonce}">' in response.get_data(as_text=True)


def test_the_landing_has_landmarks_real_headings_and_share_metadata(client):
    body = client.get("/").get_data(as_text=True)

    assert '<header class="hero">' in body and '<main class="wrap">' in body
    assert body.count("<h2 ") == 2
    assert body.count('<li class="command">') == 5
    assert 'name="description"' in body
    assert 'property="og:image"' in body
    assert 'style="' not in body


def test_the_landing_serves_its_own_fonts_and_loads_nothing_from_google(client):
    """The faces are self-hosted, so the CSP allows fonts from the site only."""
    response = client.get("/")
    body = response.get_data(as_text=True)
    csp = response.headers["Content-Security-Policy"]

    assert "font-src 'self'" in csp
    assert "googleapis" not in csp and "gstatic" not in csp
    assert "fonts.googleapis.com" not in body
    for face in ("bevan-latin.woff2", "archivo-latin.woff2"):
        assert f"fonts/{face}" in body
        assert client.get(f"/static/fonts/{face}").status_code == 200


# --- Post-deploy setup ---


def test_setup_registers_the_webhook_for_messages_only(monkeypatch):
    """A rotated secret is picked up at the next deploy: the setup step
    re-registers the webhook, `message` updates only."""
    from packages.chucknorris_bot.bot import setup_commands

    monkeypatch.setenv("CHUCKNORRIS_BOT_URL", "https://chuck.example/telegram/webhook")
    with (
        patch.object(setup_commands, "configure_bot_commands", return_value=True),
        patch.object(setup_commands, "set_webhook", return_value=True) as hook,
    ):
        setup_commands.main()
    hook.assert_called_once_with(
        "test-token",
        "https://chuck.example/telegram/webhook",
        _VALID_SECRET,
        allowed_updates=["message"],
    )


def test_setup_fails_the_deploy_when_telegram_refuses_the_webhook(monkeypatch):
    from packages.chucknorris_bot.bot import setup_commands

    monkeypatch.setenv("CHUCKNORRIS_BOT_URL", "https://chuck.example/telegram/webhook")
    with (
        patch.object(setup_commands, "configure_bot_commands", return_value=True),
        patch.object(setup_commands, "set_webhook", return_value=False),
        pytest.raises(SystemExit),
    ):
        setup_commands.main()
