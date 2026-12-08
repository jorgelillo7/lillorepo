"""Biwenger bot service — handles Telegram webhook and calls biwenger-api.

Two chats are routed, each with its own command set:

1. **Owner private chat** (`config.TELEGRAM_CHAT_ID`) — the full admin
   surface: text commands (`/menu`, `/analizar`, etc.) and the matching
   inline-keyboard / reply-keyboard flows.
2. **Draft supergroup** (`config.TELEGRAM_DRAFT_CHAT_ID`) — only the
   draft commands (`/soy`, `/pick`, `/estado`, `/deshacer`, `/exportar`)
   and the `d:` disambiguation callback. The reply-keyboard label router
   and every admin command/callback prefix are unreachable from this
   chat. Any other chat is dropped silently (200, no reply).

The bot acknowledges every tap, edits the picker into a "procesando…"
message, then runs the api call in a thread and waits for it up to
`BACKGROUND_WAIT_S` before answering Telegram. Fast calls finish while the
request still holds CPU; a slow one (e.g. /alinear on a 20+ player squad)
goes on after the 200, so the webhook never runs into a redelivery. Cloud
Run may throttle the bot once it has answered, so anything that must not be
lost is sent by biwenger-api itself: the admin actions and every final draft
outcome.
"""

import html
import os
import re
import threading

import requests as http_requests
from flask import Flask, request

from core.sdk.telegram import (
    answer_callback_query,
    delete_bot_commands,
    edit_message_reply_markup,
    edit_message_text,
    edit_rich_message,
    extract_webhook_callback,
    extract_webhook_media,
    extract_webhook_update,
    parse_command,
    register_bot_commands,
    send_rich_message,
    send_telegram_message,
    validate_webhook_secret,
)
from core.utils import get_logger
from core.web.logs import use_json_logging
from packages.biwenger_tools.bot import api_client, config, menu
from packages.biwenger_tools.bot.setup_commands import PUBLIC_COMMANDS

logger = get_logger(__name__)

app = Flask(__name__)
use_json_logging(app)

_HELP_TEXT = (
    "🤖 <b>Biwenger Bot</b> · ¿qué miramos?\n\n"
    "📊 <b>Cada día</b>\n"
    "/analizar — tu equipo o un rival (te pregunta a quién)\n"
    "/mercado — solo el mercado\n"
    "/alinear — aplica la mejor alineación · /preview la enseña sin aplicarla\n"
    "/ofertas — ofertas entrantes, con recomendación y botones\n"
    "/saldos — saldo y puja máxima de cada manager\n"
    "/pujar — auto-bid del mercado diario por tiers\n\n"
    "🔎 <b>De vez en cuando</b>\n"
    "/comparar — valor y proyección de todas las plantillas\n"
    "/recomendar — qué fichar si me clausulan (top 3 por posición)\n"
    "/top — los 5 mejores de cada manager, con su cláusula\n\n"
    "🚨 <b>Irreversible</b>\n"
    "/emergencia — clausulazo de emergencia, con confirmación\n\n"
    # Collapsed: what is set once and rarely read again, so the daily
    # commands fit on one screen.
    "<blockquote expandable>⚙️ <b>Ajustes</b>\n"
    "/pacto — a quién no clausular\n"
    "/publico [id] [nombre] — quién puede ver la info pública\n"
    "/scrapper — lanza el scraper (te avisa al acabar)\n"
    "/version — versión del bot y de la API\n"
    "/menu — el teclado de botones · /mas las acciones de vez en cuando\n\n"
    "📰 <b>Portadas</b>: mándame la portada con un pie de foto "
    "(<code>Titular</code> o <code>2026-08-14 Titular</code>) y sale en "
    "<b>Prensa</b> en la web. Mándala <b>como archivo</b> para que no se "
    "recomprima.\n\n"
    "<i>En el ordenador, si no ves los botones, pulsa el icono de teclado "
    "junto al campo de texto.</i></blockquote>"
)

_DRAFT_HELP_TEXT = (
    "🏟️ <b>Draft Lloros League</b>\n\n"
    "🙋 /soy &lt;nombre&gt; — vincula tu Telegram con tu equipo\n"
    "⚽ /pick &lt;jugador&gt; — ficha a un jugador en tu turno\n"
    "📊 /estado — turno, presupuestos y plantillas\n"
    "📤 /exportar — todos los fichajes del draft\n"
    "⌨️ /menu — botones fijos bajo el campo de texto\n\n"
    "🔒 <b>Admin</b>\n"
    "↩️ /deshacer — revierte el último fichaje, con confirmación\n"
    "🔓 /liberar &lt;nombre&gt; — desvincula a un manager mal cogido"
)

_PUBLIC_HELP_TEXT = (
    "⚽ <b>Lloros League</b> · ¿qué miramos?\n\n"
    "💰 <b>Saldos</b> — saldo, cláusulas y puja máxima de cada uno\n"
    "📋 <b>Movimientos</b> — fichajes, clausulazos y blindajes de 24 h\n"
    "👤 <b>Analizar</b> — la plantilla de un rival, con su cláusula\n"
    "🏆 <b>Top 5</b> — los cinco mejores de cada manager\n"
    "🔗 <b>Mercado</b> — clausulazos y tabla de justicia en la web\n\n"
    "<i>Toca un botón, o escribe /saldos, /movimientos, /analizar, /top "
    "o /mercado. /menu deja los botones fijos bajo el campo de texto.</i>"
)
_PUBLIC_UNAVAILABLE = "⚠️ No disponible ahora. Prueba en unos minutos."

# Map main-menu action key → (api path, http method, query params).
# `analizar` is special because it opens the manager picker before
# hitting any endpoint. `alinear_dry` mirrors `alinear` but with
# `?dry_run=1` so the api previews the lineup without doing the PUT.
_ACTION_ROUTES: dict[str, tuple[str, str, dict | None]] = {
    "mercado": ("/market", "GET", None),
    "alinear": ("/lineups/auto-pick", "POST", None),
    "alinear_dry": ("/lineups/auto-pick", "POST", {"dry_run": "1"}),
    "recomendar": ("/budget/recommendations", "GET", None),
    "pujar": ("/market/auto-bid", "POST", None),
    "comparar": ("/league/compare", "POST", None),
    "saldos": ("/league/cash", "POST", None),
    "top": ("/league/top", "POST", None),
    "scrapper": ("/scraper/trigger", "POST", None),
    "emergencia": ("/emergency/clausulazo/preview", "POST", None),
    "ofertas": ("/offers/inbox", "POST", None),
}


def _build_version_text() -> str:
    """Render /version showing bot + biwenger-api state."""
    bot_commit = config.GIT_COMMIT or "unknown"
    bot_time = config.DEPLOY_TIME or "—"
    api_meta = (
        api_client.get_api_version(config.BIWENGER_API_URL)
        if config.BIWENGER_API_URL
        else None
    )
    if api_meta:
        api_line = (
            f"  <code>{api_meta.get('commit', '?')}</code> · "
            f"{api_meta.get('deploy_time', '—')}"
        )
    else:
        api_line = "  (unreachable)"
    return (
        "<b>📦 Versiones desplegadas</b>\n\n"
        f"🤖 Bot service:\n  <code>{bot_commit}</code> · {bot_time}\n\n"
        f"⚙️ Biwenger API:\n{api_line}"
    )


def _send_menu() -> None:
    """Attach the persistent reply keyboard to the chat.

    Once Telegram receives this it pins the keyboard below the input
    field (`is_persistent: true`); subsequent bot messages don't need
    to re-attach it. Re-sending on demand (via `/menu` or `/start`) is
    how the user re-pins it if it ever got dismissed.
    """
    send_telegram_message(
        bot_token=config.TELEGRAM_BOT_TOKEN,
        chat_id=config.TELEGRAM_CHAT_ID,
        text="<b>¿Qué hacemos?</b>",
        reply_markup=menu.main_menu_reply_keyboard(),
    )


def _send_manager_picker() -> None:
    """Ask biwenger-api for the manager list and post the picker keyboard.

    Hitting `/managers` on every tap is fine — it's a single Biwenger
    league call (well under a second). No caching keeps the flow stateless.
    """
    managers = (
        api_client.list_managers(config.BIWENGER_API_URL)
        if config.BIWENGER_API_URL
        else None
    )
    if not managers:
        send_telegram_message(
            bot_token=config.TELEGRAM_BOT_TOKEN,
            chat_id=config.TELEGRAM_CHAT_ID,
            text="❌ No pude cargar la lista de managers. Vuelve a intentarlo.",
        )
        return
    send_telegram_message(
        bot_token=config.TELEGRAM_BOT_TOKEN,
        chat_id=config.TELEGRAM_CHAT_ID,
        text="<b>📊 Analizar — ¿a quién?</b>",
        reply_markup=menu.managers_keyboard(managers),
    )


def _send_pact_picker(
    edit_into: tuple[str, int] | None = None,
    managers: list[dict] | None = None,
) -> None:
    """Post (or redraw) the pact editor: one toggle per rival manager.

    `managers` short-circuits the fetch. A toggle already gets the refreshed
    list back in its own response, and re-reading `/pact` to redraw paid for a
    second Biwenger league round trip on every tap.
    """
    if managers is None:
        managers = (
            api_client.list_pact_managers(config.BIWENGER_API_URL)
            if config.BIWENGER_API_URL
            else None
        )
    if managers is None:
        send_telegram_message(
            bot_token=config.TELEGRAM_BOT_TOKEN,
            chat_id=config.TELEGRAM_CHAT_ID,
            text="❌ No pude cargar el pacto. Vuelve a intentarlo.",
        )
        return
    text = (
        "<b>🤝 Pacto de no agresión</b>\n\n"
        "🤝 = no se le ataca · ⚔️ = objetivo válido\n"
        "<i>/emergencia nunca propone a los protegidos. "
        "/recomendar los sigue mostrando, marcados.</i>"
    )
    markup = menu.pact_keyboard(managers)
    if edit_into:
        chat_id, message_id = edit_into
        edit_message_text(
            bot_token=config.TELEGRAM_BOT_TOKEN,
            chat_id=chat_id,
            message_id=message_id,
            text=text,
            reply_markup=markup,
        )
        return
    send_telegram_message(
        bot_token=config.TELEGRAM_BOT_TOKEN,
        chat_id=config.TELEGRAM_CHAT_ID,
        text=text,
        reply_markup=markup,
    )


def _run_pact_toggle(value: str, edit_into: tuple[str, int] | None) -> None:
    """Flip one manager, then redraw the picker in place."""
    try:
        manager_id = int(value)
    except ValueError:
        logger.info("Webhook: malformed pact payload", extra={"value": value})
        return
    try:
        result = api_client.call_api_json(
            config.BIWENGER_API_URL,
            "/pact/toggle",
            payload={"manager_id": manager_id},
        )
    except Exception as exc:
        logger.warning("Pact toggle failed.", extra={"error": str(exc)})
        send_telegram_message(
            bot_token=config.TELEGRAM_BOT_TOKEN,
            chat_id=config.TELEGRAM_CHAT_ID,
            text=_error_text("Pacto", exc),
        )
        return
    _send_pact_picker(edit_into, managers=(result or {}).get("managers"))


# Long enough for a warm api call and most cold ones, short enough that the
# single-worker bot never nears Telegram's patience or gunicorn's 180 s.
BACKGROUND_WAIT_S = 25.0


def _run_in_background(fn, *args, **kwargs) -> None:
    """Run `fn` in a daemon thread, waiting up to `BACKGROUND_WAIT_S` for it.

    Within the wait the work runs while the webhook request still holds CPU;
    past it the webhook answers and the thread goes on, best-effort, since
    Cloud Run may throttle an instance that has no request in flight.
    Tests patch this helper to run sync so assertions stay deterministic.
    """
    worker = threading.Thread(target=fn, args=args, kwargs=kwargs, daemon=True)
    worker.start()
    worker.join(BACKGROUND_WAIT_S)


def _error_text(label: str, exc: Exception) -> str:
    """The Spanish line a failed api call shows: the api's own reason when it
    gave one, a "still running" note on a timeout, never a URL or traceback."""
    if isinstance(exc, api_client.ApiError) and exc.user_message:
        return f"❌ <b>{html.escape(label)}</b>: {html.escape(exc.user_message)}"
    if isinstance(exc, http_requests.Timeout):
        return (
            f"⏳ <b>{html.escape(label)}</b> está tardando más de lo normal. "
            "Si termina, el resultado saldrá aquí; no lo repitas todavía."
        )
    return (
        f"❌ <b>{html.escape(label)}</b> no se pudo completar. "
        "Vuelve a intentarlo en un rato."
    )


def _report_api_error(
    label: str,
    exc: Exception,
    *,
    log: str,
    chat_id: str | None = None,
    **log_extra,
) -> None:
    """Log an api failure and post an HTML-escaped error to the chat.

    The chat sees `_error_text`; the full exception goes to the log only.
    """
    logger.error(log, extra={**log_extra, "error": str(exc)})
    send_telegram_message(
        bot_token=config.TELEGRAM_BOT_TOKEN,
        chat_id=chat_id or config.TELEGRAM_CHAT_ID,
        text=_error_text(label, exc),
    )


def _call_api_and_report(
    action_key: str,
    label: str,
    path: str,
    method: str,
    params: dict | None,
) -> None:
    """Call biwenger-api and post an error to the owner chat on failure."""
    try:
        api_client.call_api(config.BIWENGER_API_URL, path, method=method, params=params)
    except Exception as exc:
        _report_api_error(label, exc, log="Webhook: api call failed", action=action_key)


def _dispatch_action(
    action_key: str, label: str, edit_into: tuple[str, int] | None = None
) -> None:
    """Say "procesando…" and fire the matching api endpoint in the background.

    `edit_into` (`(chat_id, message_id)`) turns the menu that was tapped into
    the status line instead of adding a message to the chat."""
    path, method, params = _ACTION_ROUTES[action_key]
    status = f"⏳ <b>{label}</b> — procesando…"
    if edit_into is not None:
        edit_message_text(
            bot_token=config.TELEGRAM_BOT_TOKEN,
            chat_id=edit_into[0],
            message_id=edit_into[1],
            text=status,
        )
    else:
        send_telegram_message(
            bot_token=config.TELEGRAM_BOT_TOKEN,
            chat_id=config.TELEGRAM_CHAT_ID,
            text=status,
        )
    _run_in_background(_call_api_and_report, action_key, label, path, method, params)


def _run_analizar(manager_value: str, edit_into: tuple[str, int] | None) -> None:
    """Call `/teams` with the selected manager filter.

    `edit_into` is a `(chat_id, message_id)` of the picker that triggered
    this — when present, the picker is replaced with a "procesando…" line
    so the chat history stays clean. `manager_value` is the raw callback
    payload: either a digit string (manager id) or `"all"`.
    """
    if manager_value == "all":
        params = None
        label = "Analizar — TODOS"
    else:
        params = {"manager": manager_value}
        label = f"Analizar — manager {manager_value}"

    status_text = f"⏳ <b>{label}</b> — procesando…"
    if edit_into is not None:
        chat_id, message_id = edit_into
        edit_message_text(
            bot_token=config.TELEGRAM_BOT_TOKEN,
            chat_id=chat_id,
            message_id=message_id,
            text=status_text,
        )
    else:
        send_telegram_message(
            bot_token=config.TELEGRAM_BOT_TOKEN,
            chat_id=config.TELEGRAM_CHAT_ID,
            text=status_text,
        )

    def _call_teams() -> None:
        try:
            api_client.call_api(
                config.BIWENGER_API_URL, "/teams", method="GET", params=params
            )
        except Exception as exc:
            _report_api_error(
                label, exc, log="Webhook: /teams call failed", manager=manager_value
            )

    _run_in_background(_call_teams)


def _run_emergencia_confirm(payload: str, edit_into: tuple[str, int] | None) -> None:
    """Tap on the "✅ Sí, clausular" button — fire `/emergency/execute`.

    `payload` is `c:<player_id>:<owner_id>:<amount>[:<issued>]` (the `e:`
    prefix was already stripped). Validates the numbers parse to ints before
    calling the api so a malformed callback can't trigger a 400-loop. A
    button from before `issued` existed is passed on without it, and the api
    refuses it as stale.
    """
    parts = payload.split(":")
    if len(parts) not in (4, 5) or parts[0] != "c":
        logger.info("Webhook: malformed emergencia payload", extra={"payload": payload})
        return
    try:
        player_id, owner_id, amount = int(parts[1]), int(parts[2]), int(parts[3])
        issued = int(parts[4]) if len(parts) == 5 else None
    except ValueError:
        logger.info(
            "Webhook: non-int in emergencia payload", extra={"payload": payload}
        )
        return

    # Strip the buttons off the preview so it can't be re-confirmed,
    # but keep the preview text intact for the chat history. The
    # "ejecutando…" / success messages arrive as fresh sends so the
    # original preview stays visible above them.
    if edit_into is not None:
        chat_id, message_id = edit_into
        edit_message_reply_markup(
            bot_token=config.TELEGRAM_BOT_TOKEN,
            chat_id=chat_id,
            message_id=message_id,
            reply_markup={"inline_keyboard": []},
        )
    send_telegram_message(
        bot_token=config.TELEGRAM_BOT_TOKEN,
        chat_id=config.TELEGRAM_CHAT_ID,
        text="⏳ <b>Emergencia</b> — ejecutando clausulazo…",
    )

    def _call_execute() -> None:
        try:
            api_client.call_api(
                config.BIWENGER_API_URL,
                "/emergency/clausulazo/execute",
                method="POST",
                params={
                    "player_id": str(player_id),
                    "owner_id": str(owner_id),
                    "amount": str(amount),
                    **({"issued": str(issued)} if issued is not None else {}),
                },
            )
        except Exception as exc:
            _report_api_error(
                "Emergencia",
                exc,
                log="Webhook: emergency execute failed",
                player_id=player_id,
            )

    _run_in_background(_call_execute)


def _run_rebuild_confirm(plan_id: str, edit_into: tuple[str, int] | None) -> None:
    """Tap on the "✅ Sí, reconstruir" button — fire `/emergency/rebuild/execute`.

    `plan_id` is the `e:r:<plan_id>` payload (the `e:` prefix already
    stripped). The api owns per-signing reporting; this only kicks it off.
    """
    if edit_into is not None:
        chat_id, message_id = edit_into
        edit_message_reply_markup(
            bot_token=config.TELEGRAM_BOT_TOKEN,
            chat_id=chat_id,
            message_id=message_id,
            reply_markup={"inline_keyboard": []},
        )
    send_telegram_message(
        bot_token=config.TELEGRAM_BOT_TOKEN,
        chat_id=config.TELEGRAM_CHAT_ID,
        text="⏳ <b>Emergencia</b> — reconstruyendo…",
    )

    def _call_execute() -> None:
        try:
            api_client.call_api(
                config.BIWENGER_API_URL,
                "/emergency/rebuild/execute",
                method="POST",
                params={"plan_id": plan_id},
            )
        except Exception as exc:
            _report_api_error(
                "Emergencia",
                exc,
                log="Webhook: rebuild execute failed",
                plan_id=plan_id,
            )

    _run_in_background(_call_execute)


def _run_emergencia_cancel(edit_into: tuple[str, int] | None) -> None:
    """Tap on the "❌ No, cancelar" button — edit the preview to cancelled."""
    if edit_into is None:
        return
    chat_id, message_id = edit_into
    edit_message_text(
        bot_token=config.TELEGRAM_BOT_TOKEN,
        chat_id=chat_id,
        message_id=message_id,
        text="🚫 <b>Emergencia cancelada.</b>",
    )


def _run_emergencia_refine(params: dict, edit_into: tuple[str, int] | None) -> None:
    """Re-trigger /emergencia preview with a forced position/weakest flag.

    Fired by the selector buttons in the multi-clausulazo case
    (`e:p:<position>` and `e:m`). Strips the selector keyboard so it
    can't be re-tapped, then calls the preview endpoint with the user's
    choice — the api posts a fresh confirmation preview with Sí/No.
    """
    if edit_into is not None:
        chat_id, message_id = edit_into
        edit_message_reply_markup(
            bot_token=config.TELEGRAM_BOT_TOKEN,
            chat_id=chat_id,
            message_id=message_id,
            reply_markup={"inline_keyboard": []},
        )
    send_telegram_message(
        bot_token=config.TELEGRAM_BOT_TOKEN,
        chat_id=config.TELEGRAM_CHAT_ID,
        text="⏳ <b>Emergencia</b> — buscando objetivo…",
    )

    def _call_refine() -> None:
        try:
            api_client.call_api(
                config.BIWENGER_API_URL,
                "/emergency/clausulazo/preview",
                method="POST",
                params=params,
            )
        except Exception as exc:
            _report_api_error(
                "Emergencia", exc, log="Webhook: emergency refine failed", params=params
            )

    _run_in_background(_call_refine)


def _verdict_over(original: str, banner: str) -> str:
    """The offer message with its outcome written across the top.

    The record of a decision has to say *which* offer it settled, and the
    message under the buttons is the only place that already knows: player,
    price, what you paid, what the algorithm advised. A separate line saying
    "Oferta Aceptada · id 1657307609" left the reader correlating ids.

    `original` arrives from Telegram **without markup** — the formatting comes
    separately as entities and is not reassembled — so it is escaped and sent
    back as plain body text. The bold in it is lost; the banner keeps its own.
    """
    body = html.escape(original) if original else ""
    return f"{banner}\n{'─' * 24}\n{body}" if body else banner


def _run_offer_decision(
    decision_char: str, offer_id_str: str, edit_into, original_text: str = ""
) -> None:
    """Handle a tap on the ✅/❌/⏰ buttons under an `/ofertas` message.

    `decision_char` is the single-letter callback marker:
    - `a` → accept (PUT to api with decision="accepted")
    - `r` → reject (PUT with decision="rejected")
    - `i` → ignore (bot-side only: strip buttons, edit message text)

    `edit_into` is `(chat_id, message_id)` of the offer message so we
    can drop the keyboard once tapped — no double-confirm possible, and so
    the outcome can be written onto the offer itself rather than into a
    second message that only carries an id.
    """
    try:
        offer_id = int(offer_id_str)
    except ValueError:
        logger.info("Webhook: bad offer_id in callback", extra={"raw": offer_id_str})
        return

    if edit_into is not None:
        chat_id, message_id = edit_into
        edit_message_reply_markup(
            bot_token=config.TELEGRAM_BOT_TOKEN,
            chat_id=chat_id,
            message_id=message_id,
            reply_markup={"inline_keyboard": []},
        )

    if decision_char == "i":
        if edit_into is not None:
            chat_id, message_id = edit_into
            edit_message_text(
                bot_token=config.TELEGRAM_BOT_TOKEN,
                chat_id=chat_id,
                message_id=message_id,
                text=_verdict_over(original_text, "⏰ <b>OFERTA IGNORADA</b>"),
            )
        return

    decision = "accepted" if decision_char == "a" else "rejected"
    label = "Aceptar" if decision_char == "a" else "Rechazar"

    def _call_decide() -> None:
        try:
            api_client.call_api(
                config.BIWENGER_API_URL,
                "/offers/decide",
                method="POST",
                params={"offer_id": str(offer_id), "decision": decision},
            )
            # Only now: the outcome is Biwenger's to confirm, and until the
            # call returns we would be stamping a verdict on a transfer that
            # might still be refused.
            if edit_into is not None:
                banner = (
                    "✅ <b>OFERTA ACEPTADA</b>"
                    if decision_char == "a"
                    else "❌ <b>OFERTA RECHAZADA</b>"
                )
                chat_id, message_id = edit_into
                edit_message_text(
                    bot_token=config.TELEGRAM_BOT_TOKEN,
                    chat_id=chat_id,
                    message_id=message_id,
                    text=_verdict_over(original_text, banner),
                )
        except Exception as exc:
            logger.error(
                "Webhook: offer decision failed",
                extra={"offer_id": offer_id, "decision": decision, "error": str(exc)},
            )
            send_telegram_message(
                bot_token=config.TELEGRAM_BOT_TOKEN,
                chat_id=config.TELEGRAM_CHAT_ID,
                text=_error_text(f"{label} oferta {offer_id}", exc),
            )

    _run_in_background(_call_decide)


def _handle_callback(cb: dict) -> None:
    """Dispatch on the callback_data prefix.

    Inline-keyboard taps in scope:
    - `analizar:<id|all>` — manager picker for /analizar.
    - `e:c:<player_id>:<owner_id>:<amount>[:<issued>]` — confirm /emergencia.
    - `e:r:<plan_id>` — confirm a rebuild plan (composition-broken squad).
    - `e:p:<position_id>` — selector "reinforce this position".
    - `e:m` — selector "weakest line" fallback.
    - `e:n` — cancel /emergencia.
    - `pact:<manager_id>` — toggle a manager in the non-aggression pact.
    - `o:a:<offer_id>` / `o:r:<offer_id>` / `o:i:<offer_id>` — accept /
      reject / ignore a received offer (the inbox flow).
    - `m:<key>` — an action from the "⚙️ Más" submenu.
    """
    data = cb.get("data", "")
    if ":" not in data:
        answer_callback_query(config.TELEGRAM_BOT_TOKEN, cb["id"])
        logger.info("Webhook: unknown callback_data", extra={"data": data})
        return
    prefix, value = data.split(":", 1)
    edit_into = (cb["chat_id"], cb["message_id"]) if cb.get("message_id") else None

    # Ack with a per-action toast where it adds UX value, otherwise plain.
    # The toast is the only feedback the user has between the tap and the
    # final confirmation message (which sits behind a cold-start of the
    # api + a Biwenger round-trip, ~8 s in the worst case).
    cb_id = cb["id"]
    if prefix == "o" and ":" in value and value.split(":", 1)[0] in ("a", "r"):
        marker = value.split(":", 1)[0]
        toast = "⏳ Aceptando…" if marker == "a" else "⏳ Rechazando…"
        answer_callback_query(config.TELEGRAM_BOT_TOKEN, cb_id, text=toast)
    elif prefix == "pact":
        answer_callback_query(
            config.TELEGRAM_BOT_TOKEN, cb_id, text="⏳ Actualizando el pacto…"
        )
    else:
        answer_callback_query(config.TELEGRAM_BOT_TOKEN, cb_id)

    if prefix == "analizar":
        _run_analizar(value, edit_into)
        return

    if prefix == "m":
        _run_more_action(value, edit_into)
        return

    if prefix == "pact":
        _run_in_background(_run_pact_toggle, value, edit_into)
        return

    if prefix == "e":
        if value == "n":
            _run_emergencia_cancel(edit_into)
        elif value == "m":
            _run_emergencia_refine({"force_weakest": "1"}, edit_into)
        elif value.startswith("p:"):
            _run_emergencia_refine(
                {"force_position": value.split(":", 1)[1]}, edit_into
            )
        elif value.startswith("r:"):
            _run_rebuild_confirm(value.split(":", 1)[1], edit_into)
        else:
            _run_emergencia_confirm(value, edit_into)
        return

    if prefix == "pub":
        parts = value.split(":", 1)
        chat = _chat_number(parts[1]) if len(parts) == 2 else None
        if parts[0] not in ("add", "rm") or chat is None:
            logger.info("Webhook: malformed public callback", extra={"value": value})
            return
        action = "add" if parts[0] == "add" else "remove"
        _run_in_background(_edit_public_member, chat, action, edit_into)
        return

    if prefix == "o":
        # Expected shape: `o:a:<id>` / `o:r:<id>` / `o:i:<id>`.
        parts = value.split(":", 1)
        if len(parts) != 2 or parts[0] not in ("a", "r", "i"):
            logger.info("Webhook: malformed offer callback", extra={"value": value})
            return
        _run_offer_decision(parts[0], parts[1], edit_into, cb.get("text", ""))
        return

    logger.info("Webhook: unhandled callback prefix", extra={"prefix": prefix})


def _send_public_members_list(edit_into=None, listing: dict | None = None) -> None:
    """Post (or redraw) the allowlist: one line and one remove button each.
    `listing` is the api's `{members, names}`; absent, it is fetched."""
    if listing is None:
        try:
            listing = api_client.call_api_json(
                config.BIWENGER_API_URL, "/public/members", method="GET", timeout=30
            )
        except Exception as exc:
            _report_api_error("👥 Público", exc, log="Public members list failed")
            return
    members = (listing or {}).get("members") or []
    names = (listing or {}).get("names") or {}
    pending = (listing or {}).get("pending") or {}

    def line(m) -> str:
        name = names.get(str(m))
        label = f"{html.escape(name)} · " if name else ""
        return f"• {label}<code>{m}</code>"

    text = (
        "<b>👥 Info pública</b>\n\n"
        + ("\n".join(line(m) for m in members) or "Nadie autorizado.")
        + "\n\n<i>Añade con /publico &lt;id&gt; [nombre] "
        "(el id lo da @userinfobot).</i>"
    )
    if pending:
        text += "\n\n<b>Han escrito sin acceso</b> (no les he contestado):\n" + (
            "\n".join(
                f"• {html.escape(t)} · <code>{c}</code>" for c, t in pending.items()
            )
        )
    markup = menu.public_members_keyboard(members, names, pending)
    if edit_into:
        chat_id, message_id = edit_into
        edit_message_text(
            bot_token=config.TELEGRAM_BOT_TOKEN,
            chat_id=chat_id,
            message_id=message_id,
            text=text,
            reply_markup=markup,
        )
        return
    send_telegram_message(
        bot_token=config.TELEGRAM_BOT_TOKEN,
        chat_id=config.TELEGRAM_CHAT_ID,
        text=text,
        reply_markup=markup,
    )


def _edit_public_member(
    user_id: int, action: str, edit_into=None, name: str | None = None
) -> None:
    payload: dict = {"user_id": user_id, "action": action}
    if name:
        payload["name"] = name
    try:
        result = api_client.call_api_json(
            config.BIWENGER_API_URL, "/public/members", payload=payload, timeout=30
        )
    except Exception as exc:
        _report_api_error("👥 Público", exc, log="Public members edit failed")
        return
    if user_id < 0:
        # A group has no `all_private_chats` menu to fall back on: give it the
        # public block on the way in, and take it away on the way out.
        scope = {"type": "chat", "chat_id": user_id}
        if action == "add":
            register_bot_commands(
                config.TELEGRAM_BOT_TOKEN, PUBLIC_COMMANDS, scope=scope
            )
        else:
            delete_bot_commands(config.TELEGRAM_BOT_TOKEN, scope=scope)
    _send_public_members_list(edit_into, listing=result or {})


def _run_publico(arg: str) -> None:
    """`/publico` lists; `/publico <id> [nombre]` adds a numeric Telegram id."""
    if not arg:
        _send_public_members_list()
        return
    raw_id, _, name = arg.partition(" ")
    user_id = _chat_number(raw_id)
    if user_id is None:
        send_telegram_message(
            bot_token=config.TELEGRAM_BOT_TOKEN,
            chat_id=config.TELEGRAM_CHAT_ID,
            text="❌ El id tiene que ser un número (te lo da @userinfobot).",
        )
        return
    _edit_public_member(user_id, "add", name=name.strip() or None)


def _chat_number(raw: str) -> int | None:
    """A Telegram chat id: digits, with a leading minus for a group."""
    digits = raw[1:] if raw.startswith("-") else raw
    # ASCII only: "²".isdigit() is True and int("²") raises.
    return int(raw) if digits.isascii() and digits.isdigit() else None


def _open_pact_picker() -> None:
    """Status first, then the pact picker fetched in the background: it costs a
    cold start plus a Biwenger league call, and doing that inline blocks the
    worker past Telegram's timeout — which is how a slow call becomes a retried
    webhook and a second picker."""
    send_telegram_message(
        bot_token=config.TELEGRAM_BOT_TOKEN,
        chat_id=config.TELEGRAM_CHAT_ID,
        text="⏳ <b>🤝 Pacto</b> — procesando…",
    )
    _run_in_background(_send_pact_picker)


def _send_more_menu() -> None:
    """Post the "⚙️ Más" submenu: the occasional actions as inline buttons."""
    send_telegram_message(
        bot_token=config.TELEGRAM_BOT_TOKEN,
        chat_id=config.TELEGRAM_CHAT_ID,
        text="⚙️ <b>Más</b>",
        reply_markup=menu.more_keyboard(),
    )


def _send_version() -> None:
    send_telegram_message(
        bot_token=config.TELEGRAM_BOT_TOKEN,
        chat_id=config.TELEGRAM_CHAT_ID,
        text=_build_version_text(),
    )


# Menu buttons that open a picker or answer locally instead of calling an api
# route. Lambdas so the target is looked up when tapped, not bound at import.
_PICKER_ACTIONS = {
    "analizar": lambda: _send_manager_picker(),
    "pacto": lambda: _open_pact_picker(),
    "mas": lambda: _send_more_menu(),
    "publico": lambda: _run_in_background(_run_publico, ""),
    "version": lambda: _send_version(),
}


def _run_more_action(key: str, edit_into: tuple[str, int] | None) -> None:
    """A tap in the "Más" submenu: an api action turns the submenu into its
    status line; a picker or local answer clears the submenu and opens."""
    label = menu.MORE_LABELS.get(key)
    if label is None:
        logger.info("Webhook: unknown more-menu key", extra={"key": key})
        return
    if key in _ACTION_ROUTES:
        _dispatch_action(key, label, edit_into)
        return
    if edit_into is not None:
        edit_message_text(
            bot_token=config.TELEGRAM_BOT_TOKEN,
            chat_id=edit_into[0],
            message_id=edit_into[1],
            text=f"⚙️ <b>Más</b> → {label}",
        )
    _PICKER_ACTIONS[key]()


def _try_dispatch_label(text: str) -> bool:
    """Reply-keyboard taps arrive as plain text matching a button label.

    Returns True if the text matched a menu label and the action fired,
    False otherwise (so the caller can fall through to slash-command
    handling).
    """
    action_key = menu.LABEL_TO_ACTION.get(text)
    if action_key is None:
        return False
    if action_key in _PICKER_ACTIONS:
        _PICKER_ACTIONS[action_key]()
    else:
        _dispatch_action(action_key, text)
    return True


def _handle_owner_message(text: str) -> None:
    """Full admin command set — owner private chat only, unchanged."""
    if _try_dispatch_label(text):
        return

    cmd = parse_command(text)

    if cmd in ("/menu", "/start"):
        logger.info("Webhook: %s received", cmd)
        _send_menu()
    elif cmd == "/mas":
        _send_more_menu()
    elif cmd == "/analizar":
        logger.info("Webhook: /analizar received — sending picker")
        _send_manager_picker()
    elif cmd == "/mercado":
        _dispatch_action("mercado", "🛒 Mercado")
    elif cmd == "/alinear":
        _dispatch_action("alinear", "📋 Alinear")
    elif cmd == "/preview":
        _dispatch_action("alinear_dry", "👀 Preview alineación")
    elif cmd == "/recomendar":
        _dispatch_action("recomendar", "💡 Recomendar")
    elif cmd == "/pujar":
        _dispatch_action("pujar", "💸 Pujar")
    elif cmd == "/scrapper":
        _dispatch_action("scrapper", "🧹 Scraper")
    elif cmd == "/emergencia":
        _dispatch_action("emergencia", "🚨 Emergencia")
    elif cmd == "/pacto":
        logger.info("Webhook: /pacto received — sending picker")
        _open_pact_picker()
    elif cmd == "/comparar":
        _dispatch_action("comparar", "⚖️ Comparar")
    elif cmd == "/saldos":
        _dispatch_action("saldos", "💰 Saldos")
    elif cmd == "/top":
        _dispatch_action("top", "🏆 Top 5")
    elif cmd == "/ofertas":
        _dispatch_action("ofertas", "📥 Ofertas")
    elif cmd == "/publico":
        _run_in_background(_run_publico, _command_arg(text))
    elif cmd == "/help":
        send_telegram_message(
            bot_token=config.TELEGRAM_BOT_TOKEN,
            chat_id=config.TELEGRAM_CHAT_ID,
            text=_HELP_TEXT,
        )
    elif cmd == "/version":
        _send_version()
    else:
        logger.info("Webhook: unknown command, ignoring", extra={"text": text[:50]})


def _run_portada(media: dict) -> None:
    """Publish the attachment and relay what the api answers.

    Rejections (no headline, wrong format, file too large) come back 200 with
    the instructions already written, so the only thing left here is delivery
    — and reporting a genuine failure, which otherwise dies in this thread and
    leaves the "procesando…" line as the last word.
    """
    try:
        result = api_client.call_api_json(
            config.BIWENGER_API_URL,
            "/periodico/portada",
            payload={
                "file_id": media["file_id"],
                "caption": media["caption"],
                "kind": media["kind"],
            },
            timeout=180,
        )
    except Exception as exc:
        _report_api_error("📰 Portada", exc, log="Webhook: portada upload failed")
        return

    send_telegram_message(
        bot_token=config.TELEGRAM_BOT_TOKEN,
        chat_id=config.TELEGRAM_CHAT_ID,
        text=result.get("message") or "📰 Portada procesada.",
    )


def _handle_portada(media: dict) -> None:
    """Ack the image and publish it in the background."""
    logger.info("Webhook: portada received", extra={"kind": media["kind"]})
    send_telegram_message(
        bot_token=config.TELEGRAM_BOT_TOKEN,
        chat_id=config.TELEGRAM_CHAT_ID,
        text="⏳ <b>📰 Portada</b> — subiendo…",
    )
    _run_in_background(_run_portada, media)


# --- Draft group -------------------------------------------------------------
#
# Reachable only from `config.TELEGRAM_DRAFT_CHAT_ID`. `biwenger-api` owns all
# draft state and player-name matching; every /draft/* response carries a
# ready-to-send Spanish `message`. The api posts the final outcome of a pick,
# a confirmation and an undo to the group itself and marks the body `sent`,
# so a bot throttled after answering Telegram cannot lose it; this layer
# relays only what is not `sent` (an ambiguous pick's buttons, read-only
# answers, older api revisions).

# A pick logs in to Biwenger and transfers on a possibly cold api: give it
# time, and on a timeout say it is still running rather than that it failed.
DRAFT_WRITE_TIMEOUT_S = 150
_DRAFT_WRITES = {"/draft/pick", "/draft/pick/confirm", "/draft/undo"}


def _command_arg(text: str) -> str:
    """Text after the command token, stripped. `''` if there is none."""
    parts = text.strip().split(maxsplit=1)
    return parts[1].strip() if len(parts) > 1 else ""


def _call_draft_api(path: str, method: str, payload: dict | None) -> dict:
    """Call a `/draft/*` endpoint and return its parsed JSON body."""
    timeout = DRAFT_WRITE_TIMEOUT_S if path in _DRAFT_WRITES else 60
    return api_client.call_api_json(
        config.BIWENGER_API_URL, path, method, payload, timeout=timeout
    )


def _relay_draft(data: dict, chat_id: str) -> None:
    """Post a draft body's `message` and `messages` unless the api already did."""
    if data.get("sent"):
        return
    texts = [t for t in [data.get("message"), *(data.get("messages") or [])] if t]
    for n, text in enumerate(texts):
        send_telegram_message(
            bot_token=config.TELEGRAM_BOT_TOKEN,
            chat_id=chat_id,
            text=text,
            reply_markup=data.get("reply_markup") if n == 0 else None,
        )


def _draft_failure(label: str, exc: Exception, chat_id: str, **log_extra) -> None:
    """Tell the group a draft call failed, once: nothing when the api already
    posted it, the api's own text when it sent one, else `_error_text`."""
    if isinstance(exc, api_client.ApiError) and (
        exc.body.get("sent") or exc.body.get("message")
    ):
        logger.error(
            "Webhook: draft api call refused",
            extra={**log_extra, "status": exc.status, "error": str(exc)},
        )
        _relay_draft(exc.body, chat_id)
        return
    _report_api_error(
        label, exc, log="Webhook: draft api call failed", chat_id=chat_id, **log_extra
    )


def _draft_managers_keyboard(managers: list) -> dict:
    """One button per draft manager for a bare `/soy`, two per row.

    Already-claimed managers keep a marker so nobody taps a taken name by
    accident, but stay tappable — a mis-tap has to be fixable without an admin.
    """
    buttons = [
        {
            "text": f"{'✅ ' if m.get('claimed_by') else ''}{m.get('name', '?')}",
            "callback_data": f"s:{m.get('manager_id')}",
        }
        for m in managers
    ]
    rows = [buttons[i : i + 2] for i in range(0, len(buttons), 2)]
    return {"inline_keyboard": rows}


def _run_draft_who_am_i(chat_id: str) -> None:
    """`/soy` with no name — post the manager picker instead of an error."""

    def _call() -> None:
        try:
            data = _call_draft_api("/draft/managers", "GET", None)
        except Exception as exc:
            logger.error("Webhook: draft managers failed", extra={"error": str(exc)})
            send_telegram_message(
                bot_token=config.TELEGRAM_BOT_TOKEN,
                chat_id=chat_id,
                text="❌ No pude cargar la lista de managers.",
            )
            return
        managers = data.get("managers", [])
        send_telegram_message(
            bot_token=config.TELEGRAM_BOT_TOKEN,
            chat_id=chat_id,
            text=data.get("message", "¿Quién eres?"),
            reply_markup=_draft_managers_keyboard(managers) if managers else None,
        )

    _run_in_background(_call)


def _draft_candidates_keyboard(
    requesting_user_id: str, candidates: list, pick_number: int | None = None
) -> dict:
    """Inline keyboard for an ambiguous `/pick` — one button per candidate.

    `callback_data` is `d:<requesting_user_id>:<player_id>[:<pick_number>]`
    so the tap handler can resolve the player, verify the tapper is the user
    who ran `/pick`, and the api can refuse a button from an earlier turn.
    """
    rows = []
    suffix = f":{pick_number}" if pick_number else ""
    for n, c in enumerate(candidates, start=1):
        price = c.get("price", 0)
        label = f"{n}. {c.get('name', '?')} ({c.get('team', '?')}) · {price:,} EUR"
        rows.append(
            [
                {
                    "text": label,
                    "callback_data": (
                        f"d:{requesting_user_id}:{c.get('player_id')}{suffix}"
                    ),
                }
            ]
        )
    return {"inline_keyboard": rows}


def _run_draft_action(
    path: str, method: str, params: dict | None, chat_id: str, label: str
) -> None:
    """Call a `/draft/*` endpoint in the background and relay its `message`."""

    def _call() -> None:
        try:
            data = _call_draft_api(path, method, params)
        except Exception as exc:
            _draft_failure(label, exc, chat_id, path=path)
            return
        if data.get("status") == "confirm" and data.get("pick_number"):
            # An undo is only ever applied from this button, which names the
            # pick it undoes: a repeated tap cannot reach the pick before it.
            send_telegram_message(
                bot_token=config.TELEGRAM_BOT_TOKEN,
                chat_id=chat_id,
                text=data.get("message", ""),
                reply_markup={
                    "inline_keyboard": [
                        [
                            {
                                "text": "↩️ Sí, deshacer",
                                "callback_data": f"u:{data['pick_number']}",
                                "style": "danger",
                            }
                        ]
                    ]
                },
            )
            return
        # Endpoints whose payload cannot fit Telegram's 4096-char limit send a
        # pre-split `messages` list; the api decides where the seams go.
        _relay_draft(data, chat_id)

    _run_in_background(_call)


def _run_draft_estado(chat_id: str, edit_message_id: int | None = None) -> None:
    """`/estado` as a rich table with Actualizar and Exportar under it; with
    `edit_message_id`, the refresh redraws that message in place."""

    def _call() -> None:
        try:
            data = _call_draft_api("/draft/state", "GET", None)
        except Exception as exc:
            _draft_failure("Estado", exc, chat_id, path="/draft/state")
            return
        markup = menu.draft_estado_keyboard()
        rich = data.get("rich") or ""
        if edit_message_id is not None and rich:
            if edit_rich_message(
                bot_token=config.TELEGRAM_BOT_TOKEN,
                chat_id=chat_id,
                message_id=edit_message_id,
                rich_html=rich,
                reply_markup=markup,
            ):
                return
        if rich:
            send_rich_message(
                bot_token=config.TELEGRAM_BOT_TOKEN,
                chat_id=chat_id,
                rich_html=rich,
                fallback_text=data.get("message", ""),
                reply_markup=markup,
            )
        elif data.get("message"):
            send_telegram_message(
                bot_token=config.TELEGRAM_BOT_TOKEN,
                chat_id=chat_id,
                text=data["message"],
                reply_markup=markup,
            )

    _run_in_background(_call)


def _run_draft_pick(user_id: str, query: str, chat_id: str) -> None:
    """`/pick <jugador>` — resolve `query` against the draft pool.

    A clean match sends the api's confirmation message. An ambiguous match
    renders the candidates as an inline keyboard (`d:<user_id>:<player_id>`)
    instead — the user taps the right one to confirm.
    """

    def _call() -> None:
        try:
            data = _call_draft_api(
                "/draft/pick",
                "POST",
                {"telegram_user_id": user_id, "query": query},
            )
        except Exception as exc:
            _draft_failure("Pick", exc, chat_id, user_id=user_id)
            return

        message = data.get("message", "")
        if data.get("sent"):
            return
        if data.get("status") == "ambiguous":
            # Seen only by whoever asked; the group sees the pick once made.
            # Delivery is not guaranteed, so a refused send goes public.
            markup = _draft_candidates_keyboard(
                user_id, data.get("candidates", []), data.get("pick_number")
            )
            if not (
                user_id.isdigit()
                and send_telegram_message(
                    bot_token=config.TELEGRAM_BOT_TOKEN,
                    chat_id=chat_id,
                    text=message,
                    reply_markup=markup,
                    ephemeral={"receiver_user_id": int(user_id)},
                )
            ):
                send_telegram_message(
                    bot_token=config.TELEGRAM_BOT_TOKEN,
                    chat_id=chat_id,
                    text=message,
                    reply_markup=markup,
                )
        else:
            _relay_draft(data, chat_id)

    _run_in_background(_call)


def _handle_draft_message(text: str, user_id: str) -> None:
    """Route a draft-group message straight to `parse_command`.

    Deliberately skips `_try_dispatch_label` — that router fires on plain
    text matching an admin menu label, which ordinary group chatter could
    collide with. Empty `text` (Telegram service messages, e.g. someone
    added to the group) falls through every branch below and is dropped.
    """
    # Exact labels only: ordinary chatter must never trigger a command.
    cmd = menu.DRAFT_LABEL_TO_COMMAND.get(text.strip()) or parse_command(text)
    arg = _command_arg(text) if text.strip().startswith("/") else ""
    chat_id = config.TELEGRAM_DRAFT_CHAT_ID

    if cmd == "/soy":
        if arg:
            _run_draft_action(
                "/draft/register",
                "POST",
                {"telegram_user_id": user_id, "name": arg},
                chat_id,
                "Soy",
            )
        else:
            _run_draft_who_am_i(chat_id)
    elif cmd == "/pick":
        if arg:
            _run_draft_pick(user_id, arg, chat_id)
        else:
            send_telegram_message(
                bot_token=config.TELEGRAM_BOT_TOKEN,
                chat_id=chat_id,
                text="✍️ Dime a quién fichas: <code>/pick Mbappé</code>",
            )
    elif cmd == "/menu":
        send_telegram_message(
            bot_token=config.TELEGRAM_BOT_TOKEN,
            chat_id=chat_id,
            text="⌨️ Botones del draft activados debajo del campo de texto.",
            reply_markup=menu.draft_reply_keyboard(),
        )
    elif cmd == "/estado":
        _run_draft_estado(chat_id)
    elif cmd == "/deshacer":
        _run_draft_action(
            "/draft/undo", "POST", {"telegram_user_id": user_id}, chat_id, "Deshacer"
        )
    elif cmd == "/exportar":
        _run_draft_action("/draft/export", "GET", None, chat_id, "Exportar")
    elif cmd == "/liberar":
        _run_draft_action(
            "/draft/release",
            "POST",
            {"telegram_user_id": user_id, "name": arg},
            chat_id,
            "Liberar",
        )
    elif cmd == "/help":
        send_telegram_message(
            bot_token=config.TELEGRAM_BOT_TOKEN, chat_id=chat_id, text=_DRAFT_HELP_TEXT
        )
    elif cmd:
        logger.info(
            "Webhook: unknown draft command, ignoring", extra={"text": text[:50]}
        )


def _run_draft_suggestions(cb: dict) -> None:
    """The 💡 button: the tapper's suggestions, shown to the tapper only; a
    refusal (not their turn) is a toast."""
    tapper = _callback_from_user_id()

    def _call() -> None:
        try:
            data = _call_draft_api(
                "/draft/suggestions", "POST", {"telegram_user_id": tapper}
            )
        except Exception as exc:
            answer_callback_query(
                config.TELEGRAM_BOT_TOKEN,
                cb["id"],
                text=_plain_toast(_error_text("Sugerencias", exc)),
            )
            return
        if data.get("status") != "ok":
            answer_callback_query(
                config.TELEGRAM_BOT_TOKEN,
                cb["id"],
                text=_plain_toast(data.get("message", "")),
            )
            return
        answer_callback_query(config.TELEGRAM_BOT_TOKEN, cb["id"])
        ephemeral: dict = {"callback_query_id": cb["id"]}
        if tapper.isdigit():
            ephemeral["receiver_user_id"] = int(tapper)
        send_telegram_message(
            bot_token=config.TELEGRAM_BOT_TOKEN,
            chat_id=cb["chat_id"],
            text=data.get("message", ""),
            reply_markup=data.get("reply_markup"),
            ephemeral=ephemeral,
        )

    _run_in_background(_call)


def _plain_toast(text: str) -> str:
    """A callback toast: no HTML, at most 200 characters."""
    return re.sub(r"<[^>]+>", "", text)[:200]


def _callback_from_user_id() -> str:
    """The tapping user's Telegram id, read off the raw update body.

    `extract_webhook_callback` doesn't carry `callback_query.from.id` —
    nothing else in the admin flow needs it. Draft-pick confirmation does,
    to check the tapper is the same user who ran `/pick`.
    """
    body = request.get_json(silent=True) or {}
    cq = body.get("callback_query") or {}
    return str(cq.get("from", {}).get("id") or "")


def _handle_draft_callback(cb: dict) -> None:
    """Dispatch a draft-group callback_query — `d:<user_id>:<player_id>` (pick
    disambiguation), `s:<manager_id>` (the `/soy` picker) and `u:<pick>` (the
    undo confirmation; the api checks the tapper is the admin) are the only
    prefixes allowed here. Any other (`analizar:`, `e:`, `o:`) is refused, even
    though the group is never shown those buttons — defense in depth against a
    forged callback_data."""
    cb_data = cb.get("data", "")
    prefix, _, value = cb_data.partition(":")
    cb_id = cb["id"]

    if prefix == "s":
        # Acknowledge with a toast and drop the keyboard before calling the
        # api: the round-trip takes a few seconds, and a picker that still
        # looks tappable gets tapped again — three registrations for one
        # person, one confirmation message each.
        # The picker stays up for the rest of the league; a repeated tap on
        # your own name is answered with nothing, and a taken name is refused.
        answer_callback_query(config.TELEGRAM_BOT_TOKEN, cb_id, text="⏳ Registrando…")
        _run_draft_action(
            "/draft/register",
            "POST",
            {"telegram_user_id": _callback_from_user_id(), "manager_id": value},
            cb["chat_id"],
            "Soy",
        )
        return

    if prefix == "r":
        answer_callback_query(config.TELEGRAM_BOT_TOKEN, cb_id, text="📊 Actualizando…")
        _run_draft_estado(cb["chat_id"], cb.get("message_id") or None)
        return

    if prefix == "x":
        answer_callback_query(config.TELEGRAM_BOT_TOKEN, cb_id, text="📤 Exportando…")
        _run_draft_action("/draft/export", "GET", None, cb["chat_id"], "Exportar")
        return

    if prefix == "u":
        answer_callback_query(config.TELEGRAM_BOT_TOKEN, cb_id, text="⏳ Deshaciendo…")
        if cb.get("message_id"):
            edit_message_reply_markup(
                bot_token=config.TELEGRAM_BOT_TOKEN,
                chat_id=cb["chat_id"],
                message_id=cb["message_id"],
                reply_markup={"inline_keyboard": []},
            )
        _run_draft_action(
            "/draft/undo",
            "POST",
            {"telegram_user_id": _callback_from_user_id(), "pick": value},
            cb["chat_id"],
            "Deshacer",
        )
        return

    if prefix == "g":
        _run_draft_suggestions(cb)
        return

    if prefix != "d":
        answer_callback_query(config.TELEGRAM_BOT_TOKEN, cb_id)
        logger.info(
            "Webhook: refusing non-draft callback prefix from draft chat",
            extra={"prefix": prefix},
        )
        return

    parts = value.split(":")
    if len(parts) not in (2, 3) or (len(parts) == 3 and not parts[2].isdigit()):
        answer_callback_query(config.TELEGRAM_BOT_TOKEN, cb_id)
        logger.info("Webhook: malformed draft callback", extra={"data": cb_data})
        return
    requesting_user_id, player_id_str = parts[0], parts[1]
    pick = parts[2] if len(parts) == 3 else None

    if _callback_from_user_id() != requesting_user_id:
        answer_callback_query(
            config.TELEGRAM_BOT_TOKEN,
            cb_id,
            text="❌ Solo quien pidió el fichaje puede confirmarlo.",
        )
        return

    try:
        player_id = int(player_id_str)
    except ValueError:
        answer_callback_query(config.TELEGRAM_BOT_TOKEN, cb_id)
        logger.info(
            "Webhook: non-int player_id in draft callback", extra={"data": cb_data}
        )
        return

    answer_callback_query(config.TELEGRAM_BOT_TOKEN, cb_id)
    chat_id = cb["chat_id"]
    edit_into = (chat_id, cb["message_id"]) if cb.get("message_id") else None
    if edit_into is not None:
        edit_message_reply_markup(
            bot_token=config.TELEGRAM_BOT_TOKEN,
            chat_id=chat_id,
            message_id=edit_into[1],
            reply_markup={"inline_keyboard": []},
        )

    def _call() -> None:
        try:
            params: dict = {
                "telegram_user_id": requesting_user_id,
                "player_id": player_id,
            }
            if pick is not None:
                params["pick"] = pick
            data = _call_draft_api("/draft/pick/confirm", "POST", params)
        except Exception as exc:
            _draft_failure("Confirmar fichaje", exc, chat_id, player_id=player_id)
            return
        if data.get("sent"):
            return
        message = data.get("message", "") or "Fichaje confirmado."
        if edit_into is not None:
            edit_message_text(
                bot_token=config.TELEGRAM_BOT_TOKEN,
                chat_id=chat_id,
                message_id=edit_into[1],
                text=message,
            )
        else:
            send_telegram_message(
                bot_token=config.TELEGRAM_BOT_TOKEN, chat_id=chat_id, text=message
            )

    _run_in_background(_call)


def _public_allowed(chat_id: str, title: str) -> bool:
    """Ask the api whether this chat may use the public commands. It notes an
    unknown chat for the owner's `/publico`; it is never answered. An api that
    cannot say counts as no."""
    try:
        result = api_client.call_api_json(
            config.BIWENGER_API_URL,
            "/public/check",
            payload={"chat_id": chat_id, "title": title},
            timeout=30,
        )
    except Exception as exc:
        logger.warning("Public gate unreadable.", extra={"error": str(exc)})
        return False
    return bool((result or {}).get("allowed"))


def _callback_chat_title() -> str:
    """The tapped message's chat title, for the gate's pending list."""
    body = request.get_json(silent=True) or {}
    message = (body.get("callback_query") or {}).get("message") or {}
    chat = message.get("chat") or {}
    return str(chat.get("title") or chat.get("first_name") or "")


def _group_migration() -> tuple[int, int] | None:
    """`(old_id, new_id)` when the update is Telegram's notice that a group
    became a supergroup; it comes once from each side."""
    body = request.get_json(silent=True) or {}
    message = body.get("message") or {}
    chat_id = (message.get("chat") or {}).get("id")
    if chat_id is None:
        return None
    try:
        if message.get("migrate_to_chat_id"):
            return int(chat_id), int(message["migrate_to_chat_id"])
        if message.get("migrate_from_chat_id"):
            return int(message["migrate_from_chat_id"]), int(chat_id)
    except (TypeError, ValueError):
        logger.warning("Webhook: unreadable group migration notice")
    return None


def _handle_group_migration(old_id: int, new_id: int, title: str) -> None:
    """A group's id changed: an allowlisted group keeps its access and its
    command menu. The owner and draft chats are configuration, so a warning
    is all the bot can do for them."""
    if str(old_id) in (config.TELEGRAM_CHAT_ID, config.TELEGRAM_DRAFT_CHAT_ID):
        logger.warning("A configured chat became a supergroup; update its id.")
        return
    try:
        result = api_client.call_api_json(
            config.BIWENGER_API_URL,
            "/public/members/migrate",
            payload={"from": old_id, "to": new_id},
            timeout=30,
        )
    except Exception:
        logger.exception("Public group migration failed.")
        return
    if not (result or {}).get("migrated"):
        return
    register_bot_commands(
        config.TELEGRAM_BOT_TOKEN,
        PUBLIC_COMMANDS,
        scope={"type": "chat", "chat_id": new_id},
    )
    send_telegram_message(
        bot_token=config.TELEGRAM_BOT_TOKEN,
        chat_id=config.TELEGRAM_CHAT_ID,
        text=(
            f"👥 «{html.escape(title or str(new_id))}» se ha convertido en "
            "supergrupo y su id ha cambiado: le he pasado el acceso solo."
        ),
    )


def _chat_title() -> str:
    """The chat's title (a group) or the sender's first name (a private chat),
    read off the raw update so `/publico` can show who asked."""
    body = request.get_json(silent=True) or {}
    chat = (body.get("message") or {}).get("chat") or {}
    return str(chat.get("title") or chat.get("first_name") or "")


def _send_public(chat_id: str, text: str, reply_markup: dict | None = None) -> None:
    send_telegram_message(
        bot_token=config.TELEGRAM_BOT_TOKEN,
        chat_id=chat_id,
        text=text,
        reply_markup=reply_markup,
    )


def _call_public_api(chat_id: str, path: str, label: str) -> None:
    """Public endpoints answer the member themselves; a failure here is the
    api unreachable, and the member reads a short note, never the exception."""
    _call_public_api_with(chat_id, path, {})


_PUBLIC_ROUTES = {
    "/saldos": ("/public/league/cash", "💰 Saldos"),
    "/movimientos": ("/public/movements", "📋 Movimientos"),
    "/top": ("/public/top", "🏆 Top 5"),
}

_PUBLIC_MENU_KEYS = {key for row in menu.PUBLIC_ACTIONS for key, _ in row}


def _send_public_rivals_picker(chat_id: str) -> None:
    """Public `/analizar`: the rivals the api offers, the owner never among
    them."""
    try:
        result = api_client.call_api_json(
            config.BIWENGER_API_URL,
            "/public/managers",
            payload={"chat_id": chat_id},
            timeout=60,
        )
    except Exception as exc:
        logger.error("Public managers failed.", extra={"error": str(exc)})
        _send_public(chat_id, _PUBLIC_UNAVAILABLE)
        return
    managers = (result or {}).get("managers") or []
    if not managers:
        _send_public(chat_id, _PUBLIC_UNAVAILABLE)
        return
    send_telegram_message(
        bot_token=config.TELEGRAM_BOT_TOKEN,
        chat_id=chat_id,
        text="<b>📊 Analizar — ¿a quién?</b>",
        reply_markup=menu.public_managers_keyboard(managers),
    )


def _handle_public_callback(cb: dict, title: str) -> None:
    """A `pa:<manager_id>` tap (one rival's squad) or a `pm:<key>` tap (a
    button under the help) from a public chat. Any other callback from such a
    chat never gets here."""
    chat_id = cb["chat_id"]
    if not _public_allowed(chat_id, title):
        logger.info("Webhook: ignoring callback from unknown chat")
        return
    prefix, _, value = cb.get("data", "").partition(":")
    if prefix == "pm":
        answer_callback_query(config.TELEGRAM_BOT_TOKEN, cb["id"])
        if value in _PUBLIC_MENU_KEYS:
            _run_public_command(chat_id, f"/{value}")
        else:
            logger.info("Webhook: unknown public menu key", extra={"value": value})
        return
    if not value.isdigit():
        logger.info("Webhook: malformed public analizar", extra={"value": value})
        return
    answer_callback_query(config.TELEGRAM_BOT_TOKEN, cb["id"], text="⏳ Analizando…")
    if cb.get("message_id"):
        edit_message_text(
            bot_token=config.TELEGRAM_BOT_TOKEN,
            chat_id=chat_id,
            message_id=cb["message_id"],
            text="⏳ <b>📊 Analizar</b> — procesando…",
        )
    _call_public_api_with(chat_id, "/public/teams", {"manager_id": int(value)})


def _call_public_api_with(chat_id: str, path: str, extra: dict) -> None:
    try:
        api_client.call_api_json(
            config.BIWENGER_API_URL,
            path,
            payload={"chat_id": chat_id, **extra},
            timeout=600,
        )
    except Exception as exc:
        logger.error(
            "Public api call failed.",
            extra={"path": path, "chat_id": chat_id, "error": str(exc)},
        )
        _send_public(chat_id, _PUBLIC_UNAVAILABLE)


def _handle_public_message(chat_id: str, text: str, title: str = "") -> None:
    """A chat that is neither the owner's nor the draft group's: a mate's
    private chat, or a group the owner opened with him. Ignored silently
    unless allowlisted; then only the public set answers."""
    if not _public_allowed(chat_id, title):
        logger.info(
            "Webhook: ignoring message from unknown chat", extra={"chat_id": chat_id}
        )
        return
    cmd = menu.PUBLIC_LABEL_TO_COMMAND.get(text.strip()) or parse_command(text)
    if cmd in ("/menu", "/teclado"):
        _send_public(
            chat_id,
            "⌨️ Botones activados debajo del campo de texto.",
            reply_markup=menu.public_reply_keyboard(),
        )
        if chat_id.startswith("-"):
            # A group's `/` list is its own scope, set when it was added:
            # refreshed here so it follows the public set as it changes.
            register_bot_commands(
                config.TELEGRAM_BOT_TOKEN,
                PUBLIC_COMMANDS,
                scope={"type": "chat", "chat_id": int(chat_id)},
            )
        return
    _run_public_command(chat_id, cmd)


def _run_public_command(chat_id: str, cmd: str | None) -> None:
    """One public command, typed or tapped; anything else gets the help with
    the buttons underneath."""
    if cmd in _PUBLIC_ROUTES:
        path, label = _PUBLIC_ROUTES[cmd]
        _send_public(chat_id, f"⏳ <b>{label}</b> — procesando…")
        _call_public_api(chat_id, path, label)
    elif cmd == "/analizar":
        _send_public_rivals_picker(chat_id)
    elif cmd == "/mercado" and config.BIWENGER_WEB_URL:
        _send_public(
            chat_id,
            f"🔗 Clausulazos y tabla de justicia: {config.BIWENGER_WEB_URL}/mercado",
        )
    else:
        _send_public(
            chat_id,
            _PUBLIC_HELP_TEXT,
            reply_markup=menu.public_menu_keyboard(config.BIWENGER_WEB_URL),
        )


def _is_owner(user_id: str) -> bool:
    """Whether a message or tap in the owner's chat comes from the owner: the
    chat is a group, so anyone added to it would otherwise be the owner."""
    return not config.OWNER_TELEGRAM_ID or user_id == config.OWNER_TELEGRAM_ID


@app.route("/telegram/webhook", methods=["POST"])
def webhook():
    """Every update is answered 200 once the secret holds, even when handling
    it raised: a 500 makes Telegram deliver the same update again and again."""
    try:
        return _webhook()
    except Exception:
        logger.exception("Webhook: handling the update failed.")
        return "", 200


def _webhook():
    if not validate_webhook_secret(request, config.TELEGRAM_WEBHOOK_SECRET):
        logger.warning(
            "Webhook: invalid secret token",
            extra={
                "remote_addr": request.remote_addr,
                "user_agent": request.headers.get("User-Agent", ""),
            },
        )
        return "", 401

    # Inline-keyboard tap first — callback updates carry no `message.text`.
    cb = extract_webhook_callback(request)
    if cb is not None:
        if not cb["chat_id"]:
            # A tap on an inline-mode message carries no chat: never the owner's.
            logger.info("Webhook: ignoring callback with no chat")
        elif cb["chat_id"] == config.TELEGRAM_CHAT_ID:
            if _is_owner(cb.get("user_id", "")):
                _handle_callback(cb)
            else:
                logger.warning("Webhook: owner-chat tap from another user")
        elif (
            config.TELEGRAM_DRAFT_CHAT_ID
            and cb["chat_id"] == config.TELEGRAM_DRAFT_CHAT_ID
        ):
            _handle_draft_callback(cb)
        elif (cb.get("data") or "").startswith(("pa:", "pm:")):
            # Only the public analizar and menu taps are ever looked at
            # outside the owner's and the draft's chats; the gate decides.
            _run_in_background(_handle_public_callback, cb, _callback_chat_title())
        else:
            logger.info(
                "Webhook: ignoring callback from unknown chat",
                extra={"chat_id": cb["chat_id"]},
            )
        return "", 200

    migration = _group_migration()
    if migration is not None:
        _run_in_background(_handle_group_migration, *migration, _chat_title())
        return "", 200

    # Image attachments before the text path: a photo update carries a caption,
    # never a `text`, so `extract_webhook_update` sees an empty message. Owner
    # chat only — the same branch in the draft supergroup would let any league
    # member publish a front page.
    media = extract_webhook_media(request)
    if media is not None:
        if media["chat_id"] == config.TELEGRAM_CHAT_ID and _is_owner(
            media.get("user_id", "")
        ):
            _handle_portada(media)
        else:
            logger.info(
                "Webhook: ignoring media from non-owner chat",
                extra={"chat_id": media["chat_id"]},
            )
        return "", 200

    chat_id, text, user_id = extract_webhook_update(request)

    if not chat_id:
        return "", 200
    if chat_id == config.TELEGRAM_CHAT_ID:
        if _is_owner(user_id):
            _handle_owner_message(text)
        else:
            logger.warning("Webhook: owner-chat message from another user")
    elif config.TELEGRAM_DRAFT_CHAT_ID and chat_id == config.TELEGRAM_DRAFT_CHAT_ID:
        _handle_draft_message(text, user_id)
    elif text.startswith("/") or text.strip() in menu.PUBLIC_LABEL_TO_COMMAND:
        # Maybe an allowlisted chat: a mate's private chat or a group the
        # owner opened with him. The api decides; strangers get no reply.
        # Commands and exact keyboard labels only: chatter in a group, which
        # the bot reads where it is an admin, costs no api call and no reply.
        _run_in_background(_handle_public_message, chat_id, text, _chat_title())
    else:
        logger.info(
            "Webhook: ignoring message from unknown chat",
            extra={"chat_id": chat_id},
        )

    return "", 200


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    # Loopback only: the Werkzeug debugger executes code for whoever reaches it.
    app.run(debug=True, host="127.0.0.1", port=port)
