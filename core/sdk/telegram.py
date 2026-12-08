import hmac
import html
import re
import time
from typing import Any, Optional

import requests

from core.utils import get_logger

logger = get_logger(__name__)

TELEGRAM_SEND_MESSAGE_URL = "https://api.telegram.org/bot{token}/sendMessage"
TELEGRAM_SEND_RICH_URL = "https://api.telegram.org/bot{token}/sendRichMessage"
TELEGRAM_SET_COMMANDS_URL = "https://api.telegram.org/bot{token}/setMyCommands"
TELEGRAM_DELETE_COMMANDS_URL = "https://api.telegram.org/bot{token}/deleteMyCommands"
TELEGRAM_SET_MENU_BUTTON_URL = "https://api.telegram.org/bot{token}/setChatMenuButton"
TELEGRAM_ANSWER_CALLBACK_URL = "https://api.telegram.org/bot{token}/answerCallbackQuery"
TELEGRAM_EDIT_MESSAGE_URL = "https://api.telegram.org/bot{token}/editMessageText"
TELEGRAM_EDIT_REPLY_MARKUP_URL = (
    "https://api.telegram.org/bot{token}/editMessageReplyMarkup"
)
TELEGRAM_GET_FILE_URL = "https://api.telegram.org/bot{token}/getFile"
TELEGRAM_FILE_DOWNLOAD_URL = "https://api.telegram.org/file/bot{token}/{path}"

# getFile refuses anything above this; the bytes are simply not reachable
# through the Bot API, however the file got into the chat.
TELEGRAM_MAX_DOWNLOAD_BYTES = 20 * 1024 * 1024

# Bot API sendMessage takes 1-4096 characters; a longer text is refused, so
# `send_telegram_message` splits it on line breaks.
TELEGRAM_MAX_MESSAGE_LENGTH = 4096

# sendRichMessage takes up to 32768 characters of content.
TELEGRAM_MAX_RICH_LENGTH = 32768

# Between a value and its unit or mark, so "4,08 M" or "⭐ cap" never breaks
# across lines in a table cell.
NBSP = "\u00a0"

# The longest a 429's `retry_after` is waited before the one resend: a request
# handler cannot sit out a long flood wait.
_MAX_RETRY_AFTER_S = 10
_sleep = time.sleep


def _call(
    method: str,
    url: str,
    *,
    timeout: int,
    json: Optional[dict] = None,
    data: Optional[dict] = None,
    files: Optional[dict] = None,
) -> tuple[bool, str]:
    """POST one Bot API call; `(ok, description)`.

    Never logs the URL or the exception text, both of which hold the bot
    token: only the method, the HTTP status and Telegram's own `error_code`
    and `description`. A 429 is waited out (`retry_after`, capped) and sent
    once more, which cannot duplicate a message Telegram refused. A timeout
    or a broken connection is not retried: the call may have gone through.
    """
    for attempt in range(2):
        try:
            response = requests.post(
                url, json=json, data=data, files=files, timeout=timeout
            )
        except requests.RequestException as exc:
            logger.error(
                "Telegram call failed before an answer.",
                extra={"method": method, "error_type": type(exc).__name__},
            )
            return False, ""
        try:
            body = response.json()
        except ValueError:
            body = {}
        if response.ok and body.get("ok", True):
            return True, ""
        description = str(body.get("description") or "")
        retry_after = (body.get("parameters") or {}).get("retry_after")
        logger.error(
            "Telegram refused the call.",
            extra={
                "method": method,
                "status": response.status_code,
                "error_code": body.get("error_code"),
                "description": description,
                "retry_after": retry_after,
            },
        )
        if response.status_code == 429 and attempt == 0:
            _sleep(min(int(retry_after or 1), _MAX_RETRY_AFTER_S))
            continue
        return False, description
    return False, ""


def split_message(text: str, limit: int = TELEGRAM_MAX_MESSAGE_LENGTH) -> list[str]:
    """`text` in parts of at most `limit` characters, cut on line breaks so an
    HTML tag that opens and closes on one line is never split. A single line
    longer than `limit` is cut hard."""
    parts: list[str] = []
    current = ""
    for line in text.split("\n"):
        while len(line) > limit:
            if current:
                parts.append(current)
                current = ""
            parts.append(line[:limit])
            line = line[limit:]
        candidate = f"{current}\n{line}" if current else line
        if len(candidate) > limit:
            parts.append(current)
            current = line
        else:
            current = candidate
    if current or not parts:
        parts.append(current)
    return parts


# The tags Telegram's HTML parse mode knows. Only these are dropped, so a
# stray "<" in outside text keeps what follows it.
_TELEGRAM_TAG = re.compile(
    r"</?(?:b|strong|i|em|u|ins|s|strike|del|span|tg-spoiler|tg-emoji|a|code"
    r"|pre|blockquote)(?:\s[^<>]*)?>",
    re.IGNORECASE,
)


def _plain(text: str) -> str:
    """HTML message text as plain text: Telegram's tags dropped, entities
    decoded, anything else kept as written."""
    return html.unescape(_TELEGRAM_TAG.sub("", text))


def send_telegram_message(
    bot_token: str,
    chat_id: str,
    text: str,
    parse_mode: Optional[str] = "HTML",
    disable_web_page_preview: bool = True,
    reply_markup: Optional[dict] = None,
    ephemeral: Optional[dict] = None,
) -> bool:
    """Send a text message; `True` once every part is delivered. `ephemeral`
    is the Bot API's `ephemeral_message_parameters` (`receiver_user_id` or
    `callback_query_id`): only that user sees the message in a group.

    `False` on any failure, logged without the token, so a fire-and-forget
    caller can ignore it and one that must surface it (`_or_raise`) can.
    A text over TELEGRAM_MAX_MESSAGE_LENGTH goes out in parts split on line
    breaks, the keyboard on the last. A part Telegram cannot parse as HTML is
    sent once more as plain text, so it arrives without its bold rather than
    not at all. `reply_markup` is any markup shape the Bot API documents.
    """
    parts = split_message(text)
    if len(parts) > 1:
        logger.warning(
            "Telegram message over the limit — sent in parts.",
            extra={"length": len(text), "parts": len(parts)},
        )
    url = TELEGRAM_SEND_MESSAGE_URL.format(token=bot_token)
    for i, part in enumerate(parts):
        payload: dict[str, Any] = {
            "chat_id": chat_id,
            "text": part,
            "link_preview_options": {"is_disabled": disable_web_page_preview},
        }
        if parse_mode:
            payload["parse_mode"] = parse_mode
        if ephemeral:
            payload["ephemeral_message_parameters"] = ephemeral
        if reply_markup is not None and i == len(parts) - 1:
            payload["reply_markup"] = reply_markup
        ok, description = _call("sendMessage", url, json=payload, timeout=15)
        if not ok and parse_mode and "can't parse entities" in description.lower():
            payload.pop("parse_mode")
            payload["text"] = _plain(part)
            ok, _ = _call("sendMessage", url, json=payload, timeout=15)
        if not ok:
            logger.error("Failed to send Telegram message.", extra={"part": i})
            return False
    logger.info("Telegram message sent.", extra={"chars": len(text)})
    return True


def rich_paragraphs(text: str) -> str:
    """Message text in Telegram's HTML dialect as rich-message HTML: each
    block between blank lines a `<p>`, each line break a `<br>`. The inline
    tags (`<b>`, `<i>`, `<code>`, `<a>`) mean the same in both."""
    blocks = [b.strip("\n") for b in re.split(r"\n\s*\n", text) if b.strip()]
    return "".join(
        "<p>" + "<br>".join(line.strip() for line in b.split("\n")) + "</p>"
        for b in blocks
    )


def rich_table(
    rows: list[list[str]],
    header: Optional[list[str]] = None,
    right: tuple[int, ...] = (),
    total: Optional[tuple[str, str]] = None,
) -> str:
    """A compact striped rich-message table. Cells are HTML already escaped;
    the columns in `right` are right-aligned (numbers); `total` is a bold
    last row, its label spanning every column but the last."""

    def cell(tag: str, i: int, value: str) -> str:
        align = ' align="right"' if i in right else ""
        return f"<{tag}{align}>{value}</{tag}>"

    out = ["<table striped compact>"]
    if header:
        out.append(
            "<tr>" + "".join(cell("th", i, h) for i, h in enumerate(header)) + "</tr>"
        )
    for row in rows:
        out.append(
            "<tr>" + "".join(cell("td", i, v) for i, v in enumerate(row)) + "</tr>"
        )
    if total:
        width = len(header or (rows[0] if rows else [None, None]))
        out.append(
            f'<tr><td colspan="{width - 1}"><b>{total[0]}</b></td>'
            f'<td align="right"><b>{total[1]}</b></td></tr>'
        )
    out.append("</table>")
    return "".join(out)


def send_rich_message(
    bot_token: str,
    chat_id: str,
    rich_html: str,
    fallback_text: str,
    reply_markup: Optional[dict] = None,
) -> bool:
    """Send `rich_html` with sendRichMessage; if Telegram refuses it, or it is
    over TELEGRAM_MAX_RICH_LENGTH, send `fallback_text` as an ordinary HTML
    message instead. `True` once one of the two is delivered."""
    if len(rich_html) <= TELEGRAM_MAX_RICH_LENGTH:
        payload: dict[str, Any] = {
            "chat_id": chat_id,
            "rich_message": {"html": rich_html},
        }
        if reply_markup is not None:
            payload["reply_markup"] = reply_markup
        url = TELEGRAM_SEND_RICH_URL.format(token=bot_token)
        ok, _ = _call("sendRichMessage", url, json=payload, timeout=15)
        if ok:
            logger.info("Telegram rich message sent.", extra={"chars": len(rich_html)})
            return True
    logger.warning("Rich message not sent — falling back to text.")
    return send_telegram_message(
        bot_token=bot_token,
        chat_id=chat_id,
        text=fallback_text,
        reply_markup=reply_markup,
    )


def answer_callback_query(
    bot_token: str, callback_query_id: str, text: str = ""
) -> bool:
    """Acknowledge an inline-keyboard tap.

    Telegram shows the loading spinner on the tapped button until this is
    called (or 30s pass). `text` (≤200 chars) flashes as a toast — keep it
    short or omit it; the real response should come via a regular message.
    """
    url = TELEGRAM_ANSWER_CALLBACK_URL.format(token=bot_token)
    payload = {"callback_query_id": callback_query_id}
    if text:
        payload["text"] = text[:200]
    ok, _ = _call("answerCallbackQuery", url, json=payload, timeout=10)
    return ok


def edit_message_text(
    bot_token: str,
    chat_id: str,
    message_id: int,
    text: str,
    parse_mode: str = "HTML",
    reply_markup: Optional[dict] = None,
) -> bool:
    """Replace an existing message's text (and optionally its keyboard).

    Used after a callback_query tap to swap the picker for a "processing…"
    status without leaving a stale menu hanging on the chat. Link previews
    stay off, as on a sent message.
    """
    url = TELEGRAM_EDIT_MESSAGE_URL.format(token=bot_token)
    payload: dict[str, Any] = {
        "chat_id": chat_id,
        "message_id": message_id,
        "text": text,
        "parse_mode": parse_mode,
        "link_preview_options": {"is_disabled": True},
    }
    if reply_markup is not None:
        payload["reply_markup"] = reply_markup
    ok, _ = _call("editMessageText", url, json=payload, timeout=10)
    return ok


def edit_rich_message(
    bot_token: str,
    chat_id: str,
    message_id: int,
    rich_html: str,
    reply_markup: Optional[dict] = None,
) -> bool:
    """Replace a message's content with `rich_html` (editMessageText with
    `rich_message`). An edit that changes nothing counts as done."""
    url = TELEGRAM_EDIT_MESSAGE_URL.format(token=bot_token)
    payload: dict[str, Any] = {
        "chat_id": chat_id,
        "message_id": message_id,
        "rich_message": {"html": rich_html},
    }
    if reply_markup is not None:
        payload["reply_markup"] = reply_markup
    ok, description = _call("editMessageText", url, json=payload, timeout=10)
    return ok or "message is not modified" in description.lower()


def edit_message_reply_markup(
    bot_token: str,
    chat_id: str,
    message_id: int,
    reply_markup: Optional[dict] = None,
) -> bool:
    """Replace ONLY the inline keyboard on an existing message.

    Pass `reply_markup={"inline_keyboard": []}` (or `None`) to strip the
    buttons while leaving the text untouched. Used after a confirmation
    tap when we want the preview text to stay readable but the buttons
    to no longer be clickable (preventing accidental re-confirms).
    """
    url = TELEGRAM_EDIT_REPLY_MARKUP_URL.format(token=bot_token)
    payload: dict[str, Any] = {"chat_id": chat_id, "message_id": message_id}
    if reply_markup is not None:
        payload["reply_markup"] = reply_markup
    ok, _ = _call("editMessageReplyMarkup", url, json=payload, timeout=10)
    return ok


def send_telegram_photo(
    bot_token: str,
    chat_id: str,
    image_bytes: bytes,
    caption: str = "",
    parse_mode: Optional[str] = None,
) -> bool:
    """Send a PNG via sendPhoto; `True`, or `False` and logged.

    The caption is plain text unless `parse_mode` is given, so a manager's
    name with `&` or `<` cannot make Telegram refuse the photo.
    """
    url = f"https://api.telegram.org/bot{bot_token}/sendPhoto"
    data = {"chat_id": chat_id, "caption": caption}
    if parse_mode:
        data["parse_mode"] = parse_mode
    ok, _ = _call(
        "sendPhoto",
        url,
        data=data,
        files={"photo": ("image.png", image_bytes, "image/png")},
        timeout=30,
    )
    if ok:
        logger.info("Telegram photo sent.", extra={"caption": caption[:40]})
    return ok


def send_telegram_animation(
    bot_token: str,
    chat_id: str,
    animation_url: str,
    caption: str = "",
) -> bool:
    """Send a GIF to a Telegram chat via sendAnimation, by URL.

    Telegram fetches the URL itself, so nothing is uploaded from here — which
    also means a URL Telegram cannot reach fails as a 4xx rather than a
    timeout. The caption is plain text. `True`, or `False` and logged.
    """
    url = f"https://api.telegram.org/bot{bot_token}/sendAnimation"
    ok, _ = _call(
        "sendAnimation",
        url,
        data={"chat_id": chat_id, "animation": animation_url, "caption": caption},
        timeout=30,
    )
    if ok:
        logger.info("Telegram animation sent.", extra={"url": animation_url[:60]})
    return ok


def download_telegram_file(bot_token: str, file_id: str, timeout: int = 60) -> bytes:
    """Download a file the user sent to the bot, by `file_id`.

    Two calls: `getFile` resolves the id to a storage path, then the path is
    fetched from Telegram's file host. Raises `requests.RequestException` on
    either — including the 400 `getFile` returns for anything over
    `TELEGRAM_MAX_DOWNLOAD_BYTES`, which is a hard Bot API limit and not a
    transient failure. The raised error never carries the URL, which holds
    the token, so a caller may log it.
    """
    try:
        meta = requests.get(
            TELEGRAM_GET_FILE_URL.format(token=bot_token),
            params={"file_id": file_id},
            timeout=timeout,
        )
        meta.raise_for_status()
        file_path = (meta.json().get("result") or {}).get("file_path", "")
        if not file_path:
            raise requests.RequestException("getFile returned no file_path")
        content = requests.get(
            TELEGRAM_FILE_DOWNLOAD_URL.format(token=bot_token, path=file_path),
            timeout=timeout,
        )
        content.raise_for_status()
    except requests.RequestException as exc:
        status = getattr(getattr(exc, "response", None), "status_code", None)
        raise requests.RequestException(
            f"Telegram file download failed ({type(exc).__name__}, status {status})"
        ) from None
    logger.info(
        "Telegram file downloaded.",
        extra={"file_path": file_path, "bytes": len(content.content)},
    )
    return content.content


class TelegramDeliveryError(RuntimeError):
    """Raised by the `_or_raise` helpers when Telegram refuses delivery."""


def send_telegram_message_or_raise(
    bot_token: str,
    chat_id: str,
    text: str,
    parse_mode: str = "HTML",
    disable_web_page_preview: bool = True,
    reply_markup: Optional[dict] = None,
) -> None:
    """`send_telegram_message` that raises `TelegramDeliveryError` on failure."""
    if not send_telegram_message(
        bot_token=bot_token,
        chat_id=chat_id,
        text=text,
        parse_mode=parse_mode,
        disable_web_page_preview=disable_web_page_preview,
        reply_markup=reply_markup,
    ):
        raise TelegramDeliveryError("Telegram message delivery failed")


def send_rich_message_or_raise(
    bot_token: str,
    chat_id: str,
    rich_html: str,
    fallback_text: str,
    reply_markup: Optional[dict] = None,
) -> None:
    """`send_rich_message` that raises `TelegramDeliveryError` when neither
    the rich message nor its text fallback is delivered."""
    if not send_rich_message(
        bot_token=bot_token,
        chat_id=chat_id,
        rich_html=rich_html,
        fallback_text=fallback_text,
        reply_markup=reply_markup,
    ):
        raise TelegramDeliveryError("Telegram message delivery failed")


def send_telegram_photo_or_raise(
    bot_token: str,
    chat_id: str,
    image_bytes: bytes,
    caption: str = "",
) -> None:
    """`send_telegram_photo` that raises `TelegramDeliveryError` on failure."""
    if not send_telegram_photo(bot_token, chat_id, image_bytes, caption):
        raise TelegramDeliveryError("Telegram photo delivery failed")


# `KeyboardButton.style` / `InlineKeyboardButton.style` (Bot API 9.4).
BUTTON_STYLES = ("primary", "success", "danger")


def build_reply_keyboard(
    rows: list[list[str]],
    styles: Optional[dict[str, str]] = None,
    placeholder: str = "",
) -> dict:
    """`ReplyKeyboardMarkup` with these rows of labels, pinned via
    `is_persistent: true`. Tapping a button posts its label as plain text —
    webhook callers route by exact match.

    `styles` colours a label's button: `primary` (blue), `success` (green)
    or `danger` (red); others keep the app's look. `placeholder` (1-64
    characters) is shown in the empty input field.
    """
    styles = styles or {}
    for label, style in styles.items():
        if style not in BUTTON_STYLES:
            raise ValueError(f"unknown button style {style!r} for {label!r}")
    markup: dict[str, Any] = {
        "keyboard": [
            [
                {"text": label, **({"style": styles[label]} if label in styles else {})}
                for label in row
            ]
            for row in rows
        ],
        "is_persistent": True,
        "resize_keyboard": True,
    }
    if placeholder:
        markup["input_field_placeholder"] = placeholder[:64]
    return markup


def register_bot_commands(
    bot_token: str, commands: list[dict], scope: Optional[dict] = None
) -> bool:
    """Registers bot commands so they appear in the Telegram '/' menu;
    `True` once Telegram accepts them.

    Each entry in `commands` must have 'command' (lowercase, no slash)
    and 'description' keys. `scope` is a Telegram `BotCommandScope` dict
    (e.g. `{"type": "chat", "chat_id": "<id>"}`) to limit the menu to one
    chat; `None` registers globally.
    """
    url = TELEGRAM_SET_COMMANDS_URL.format(token=bot_token)
    payload: dict[str, Any] = {"commands": commands}
    if scope is not None:
        payload["scope"] = scope
    ok, _ = _call("setMyCommands", url, json=payload, timeout=15)
    if ok:
        extra: dict[str, Any] = {"count": len(commands)}
        if scope is not None:
            extra["scope"] = scope
        logger.info("Bot commands registered.", extra=extra)
    return ok


def delete_bot_commands(bot_token: str, scope: Optional[dict] = None) -> bool:
    """Clear the command list of `scope` (the default scope when `None`),
    the documented way to leave a scope with no commands; `True` once done."""
    url = TELEGRAM_DELETE_COMMANDS_URL.format(token=bot_token)
    payload: dict[str, Any] = {} if scope is None else {"scope": scope}
    ok, _ = _call("deleteMyCommands", url, json=payload, timeout=15)
    if ok:
        logger.info("Bot commands cleared.", extra={"scope": scope})
    return ok


def set_commands_menu_button(bot_token: str) -> bool:
    """Sets the bot's menu button to show the registered command list.

    Renders as a blue "Menú" pill on the left of the input. Mostly
    superseded by `reset_menu_button_to_default` + a persistent reply
    keyboard for a cleaner look (see `configure_bot_commands`).
    """
    url = TELEGRAM_SET_MENU_BUTTON_URL.format(token=bot_token)
    menu = {"menu_button": {"type": "commands"}}
    ok, _ = _call("setChatMenuButton", url, json=menu, timeout=15)
    if ok:
        logger.info("Menu button set to 'commands'.")
    return ok


def reset_menu_button_to_default(bot_token: str) -> bool:
    """Resets the bot's default menu button to Telegram's `default`.

    Removes the blue "Menú" pill on the left of the input. The slash
    autocomplete that pops up when the user types `/` is unaffected
    — that comes from `register_bot_commands` (setMyCommands), not
    from the menu button. Idempotent.
    """
    url = TELEGRAM_SET_MENU_BUTTON_URL.format(token=bot_token)
    menu = {"menu_button": {"type": "default"}}
    ok, _ = _call("setChatMenuButton", url, json=menu, timeout=15)
    if ok:
        logger.info("Menu button reset to 'default'.")
    return ok


def configure_bot_commands(
    bot_token: str, commands: list[dict], scope: Optional[dict] = None
) -> bool:
    """Idiomatic post-deploy setup shared by every bot in this repo; `True`
    when every call was accepted.

    Registers `commands` for the slash autocomplete that Telegram pops
    up when the user types `/` (an empty list clears the scope), and
    resets the left "Menú" pill to the default — bots in this repo
    expose their main actions via a persistent reply keyboard
    (`build_reply_keyboard`), so a redundant pill on the left
    adds clutter without adding value.

    A scoped call leaves the menu button alone: this helper resets only the
    bot's default button, which every chat without its own falls back to.
    """
    if commands:
        ok = register_bot_commands(bot_token, commands, scope=scope)
    else:
        ok = delete_bot_commands(bot_token, scope=scope)
    if scope is None:
        ok = reset_menu_button_to_default(bot_token) and ok
    return ok


def set_webhook(
    bot_token: str,
    url: str,
    secret_token: str,
    allowed_updates: Optional[list[str]] = None,
) -> bool:
    """Register a webhook with Telegram; `True` once Telegram accepts it.

    `allowed_updates` defaults to `["message", "callback_query"]`, sent on
    every call: left out, Telegram keeps whatever list an earlier call set,
    so a bot could stay deaf to inline-keyboard taps without anyone noticing.
    """
    if allowed_updates is None:
        allowed_updates = ["message", "callback_query"]
    api_url = f"https://api.telegram.org/bot{bot_token}/setWebhook"
    ok, _ = _call(
        "setWebhook",
        api_url,
        json={
            "url": url,
            "secret_token": secret_token,
            "allowed_updates": allowed_updates,
        },
        timeout=15,
    )
    if ok:
        logger.info(
            "Webhook set.", extra={"url": url, "allowed_updates": allowed_updates}
        )
    return ok


def parse_command(text: str) -> str:
    """Extract the bare command from a Telegram message text.

    '/analizar@bot arg' → '/analizar'
    '/HELP' → '/help'
    '' → ''
    """
    return text.lower().split()[0].split("@")[0] if text.strip() else ""


def extract_webhook_update(request: Any) -> tuple[str, str, str]:
    """Extract (chat_id, text, user_id) from a Flask webhook POST request body.

    Only handles plain text messages — callback_query updates go through
    `extract_webhook_callback`. `user_id` is the sender's Telegram user id
    (needed in group chats, where `chat_id` alone doesn't identify who sent
    a message), `''` when absent. `text` is `''` for empty/malformed bodies,
    non-text updates, and Telegram service messages (e.g. a user added to
    the group), which carry no `text` field.
    """
    body = request.get_json(silent=True) or {}
    message = body.get("message", {})
    chat_id = str(message.get("chat", {}).get("id", ""))
    text = (message.get("text") or "").strip()
    user_id = str(message.get("from", {}).get("id") or "")
    return chat_id, text, user_id


def extract_webhook_media(request: Any) -> Optional[dict]:
    """Extract an image attachment from a Flask webhook POST, or None.

    Returns `{chat_id, user_id, file_id, caption, kind}` where `kind` is
    `"document"` or `"photo"`. Documents come first and keep their original
    bytes; `photo` is Telegram's recompressed copy (~1280 px on the long
    side), of which the last entry is the largest. Anything else — text,
    stickers, non-image documents, callbacks — is None, so callers can fall
    through to the text path.
    """
    body = request.get_json(silent=True) or {}
    message = body.get("message", {})
    document = message.get("document") or {}
    photos = message.get("photo") or []

    if document and str(document.get("mime_type", "")).startswith("image/"):
        file_id, kind = document.get("file_id", ""), "document"
    elif photos:
        file_id, kind = photos[-1].get("file_id", ""), "photo"
    else:
        return None
    if not file_id:
        return None

    return {
        "chat_id": str(message.get("chat", {}).get("id", "")),
        "user_id": str(message.get("from", {}).get("id") or ""),
        "file_id": file_id,
        "caption": (message.get("caption") or "").strip(),
        "kind": kind,
    }


def extract_webhook_callback(request: Any) -> Optional[dict]:
    """Pull the callback_query out of a Flask webhook POST.

    Returns a dict with `id`, `chat_id`, `message_id`, `data` and `text` when
    the update is an inline-keyboard tap, or None for any other update kind.
    `data` is the `callback_data` string the button was created with —
    typically `"prefix:value"`.

    `text` is the tapped message's body, which Telegram sends **without
    markup** — the formatting arrives separately in `entities` and is not
    reassembled here. A caller echoing it back into an HTML message must
    escape it, and should expect the bold to be gone.
    """
    body = request.get_json(silent=True) or {}
    cq = body.get("callback_query")
    if not cq:
        return None
    message = cq.get("message") or {}
    return {
        "id": cq.get("id", ""),
        "chat_id": str(message.get("chat", {}).get("id", "")),
        "message_id": message.get("message_id"),
        "data": cq.get("data", ""),
        "text": message.get("text", ""),
        "user_id": str((cq.get("from") or {}).get("id") or ""),
    }


def validate_webhook_secret(request: Any, expected: str) -> bool:
    """Return True if the X-Telegram-Bot-Api-Secret-Token header matches.

    Uses constant-time comparison to avoid leaking the expected token via
    response-time side channels. An unconfigured (empty) secret rejects
    every request instead of matching an empty header.
    """
    if not expected:
        return False
    received = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
    # Bytes, not str: `compare_digest` raises on a non-ASCII str.
    return hmac.compare_digest(received.encode(), expected.encode())
