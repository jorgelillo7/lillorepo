"""Chuck Norris Jokes Telegram bot — webhook handler."""

import json
import os

import requests
from flask import Flask, Response, render_template, request, url_for

from core.sdk.telegram import (
    extract_webhook_update,
    parse_command,
    send_telegram_message,
    validate_webhook_secret,
)
from core.utils import get_logger
from core.web.compress import compress_responses
from core.web.headers import add_security_headers
from core.web.logs import use_json_logging
from core.web.proxy import trust_proxy
from core.web.static import version_static_urls
from packages.chucknorris_bot.bot import config, menu

logger = get_logger(__name__)

# The landing runs no script; its one <style> carries the request's nonce.
CSP = {
    "default-src": ["'self'"],
    "script-src": ["'none'"],
    "style-src": ["'nonce-{nonce}'"],
    "font-src": ["'self'"],
    "img-src": ["'self'"],
    "manifest-src": ["'self'"],
    "object-src": ["'none'"],
    "base-uri": ["'none'"],
    "form-action": ["'none'"],
    "frame-ancestors": ["'none'"],
}

app = Flask(__name__)
compress_responses(app)  # first registered, so it runs last
use_json_logging(app)
add_security_headers(app, csp=CSP)
version_static_urls(app)
trust_proxy(app)

_CHUCK_API = "https://api.chucknorris.io/jokes/random"

_CATEGORIES = {"science", "food", "animal", "dev"}

_HELP_TEXT = (
    "🤜 <b>Chuck Norris Bot</b>\n\n"
    "Tap a button, or send:\n\n"
    "🎲 /random — any fact\n"
    "🔬 /science — science\n"
    "🍔 /food — food\n"
    "🐕 /animal — animals\n"
    "💻 /dev — developers\n\n"
    "<i>/menu brings the buttons back · /version the deployed version · "
    "/help this message</i>"
)


def _send_joke(chat_id: str, category: str | None = None) -> None:
    """Fetch + post one Chuck Norris fact."""
    joke = _fetch_joke(category)
    send_telegram_message(
        bot_token=config.TELEGRAM_BOT_TOKEN,
        chat_id=chat_id,
        text=joke,
        # Outside text, sent plain: a `<` or `&` in it cannot sink the message.
        parse_mode=None,
    )


def _send_welcome_with_keyboard(chat_id: str) -> None:
    """Post the help text and pin the persistent reply keyboard.

    Telegram keeps the keyboard visible across subsequent messages
    (`is_persistent: true`); the bot doesn't need to re-attach it.
    """
    send_telegram_message(
        bot_token=config.TELEGRAM_BOT_TOKEN,
        chat_id=chat_id,
        text=_HELP_TEXT,
        reply_markup=menu.main_menu_reply_keyboard(),
    )


def _build_version_text() -> str:
    """Render the /version response."""
    commit = config.GIT_COMMIT or "unknown"
    deploy_time = config.DEPLOY_TIME or "—"
    return (
        "<b>📦 Bot version</b>\n\n"
        f"🤜 chucknorris-bot:\n  <code>{commit}</code> · {deploy_time}"
    )


def _fetch_joke(category: str | None = None) -> str:
    url = _CHUCK_API
    if category:
        url += f"?category={category}"
    try:
        resp = requests.get(url, timeout=10)
        resp.raise_for_status()
        return resp.json().get("value", "Chuck Norris is speechless.")
    except Exception as exc:
        logger.error("Failed to fetch joke.", extra={"error": str(exc)})
        return "Chuck Norris broke the internet. Try again."


@app.route("/")
def index():
    return render_template("index.html")


def _icon(name: str, size: str, purpose: str = "any") -> dict:
    return {
        "src": url_for("static", filename=name),
        "sizes": size,
        "type": "image/png",
        "purpose": purpose,
    }


@app.route("/manifest.webmanifest")
def manifest() -> Response:
    """Name and icons for a landing page added to a phone's home screen."""
    body = {
        "name": "ChuckBot",
        "short_name": "ChuckBot",
        "description": "Chuck Norris facts for Telegram",
        "lang": "en",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "background_color": "#8f231b",
        "theme_color": "#8f231b",
        "icons": [
            _icon("icon-192.png", "192x192"),
            _icon("icon-512.png", "512x512"),
            _icon("icon-maskable-512.png", "512x512", "maskable"),
        ],
    }
    return Response(json.dumps(body), mimetype="application/manifest+json")


@app.route("/telegram/webhook", methods=["POST"])
def webhook():
    if not validate_webhook_secret(request, config.TELEGRAM_WEBHOOK_SECRET):
        logger.warning(
            "Webhook: invalid secret token",
            extra={
                "remote_addr": request.remote_addr,
                "user_agent": request.headers.get("User-Agent", ""),
            },
        )
        return "", 401

    chat_id, text, _user_id = extract_webhook_update(request)
    if not chat_id or not text:
        return "", 200

    # Reply-keyboard taps arrive as plain text matching a button label.
    # Route those before slash commands so the buttons feel native.
    category = menu.LABEL_TO_CATEGORY.get(text)
    if category is not None:
        _send_joke(chat_id, None if category == "random" else category)
        return "", 200

    cmd = parse_command(text)

    if cmd in ("/start", "/help", "/menu"):
        _send_welcome_with_keyboard(chat_id)
    elif cmd == "/version":
        send_telegram_message(
            bot_token=config.TELEGRAM_BOT_TOKEN,
            chat_id=chat_id,
            text=_build_version_text(),
        )
    elif cmd == "/random":
        _send_joke(chat_id)
    elif cmd in {f"/{cat}" for cat in _CATEGORIES}:
        _send_joke(chat_id, cmd[1:])
    else:
        logger.info("Unknown command, ignoring.", extra={"text": text[:50]})

    return "", 200


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    # Loopback only: the Werkzeug debugger executes code for whoever reaches it.
    app.run(debug=True, host="127.0.0.1", port=port)
