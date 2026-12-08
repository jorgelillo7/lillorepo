"""Biwenger API service — HTTP entry points for Telegram bot + Cloud Scheduler.

Each route is a thin shell that delegates to `logic/`. Most routes have a
side effect (PNG/message to Telegram); we still call them GET when the
endpoint only *reads* from Biwenger/JP, and POST when it mutates external
state (Biwenger lineup PUT, daily cron tick).
"""

import os

from flask import Flask, jsonify, request

from core.sdk.telegram import send_telegram_message
from core.utils import get_logger
from core.web.logs import use_json_logging
from packages.biwenger_tools.api import config
from packages.biwenger_tools.api.logic import (
    actions,
    auto_bid,
    digests,
    draft_service,
    emergency,
    offers,
    periodico,
    recommendations,
    scraper,
)

logger = get_logger(__name__)

app = Flask(__name__)
use_json_logging(app)


def _run_action(name: str, fn):
    try:
        result = fn()
        return jsonify({"status": "ok", **result}), 200
    except Exception as exc:
        logger.exception("%s failed.", name)
        return jsonify({"status": "error", "error": str(exc)}), 500


# --- Liveness / metadata ---------------------------------------------------


@app.route("/health", methods=["GET"])
def health():
    # Do NOT use "/healthz" — Google Frontend reserves that path on *.run.app
    # and returns its own 404 before the request reaches the container.
    return jsonify({"status": "ok"}), 200


@app.route("/version", methods=["GET"])
def version():
    return (
        jsonify(
            {
                "service": "biwenger-api",
                "commit": config.GIT_COMMIT or "unknown",
                "deploy_time": config.DEPLOY_TIME or "",
            }
        ),
        200,
    )


# --- Bot-triggered endpoints ----------------------------------------------


@app.route("/teams", methods=["GET"])
def teams():
    """Squad images to Telegram.

    Query params:
      - `manager=<int>` — only that manager's squad (no market block).
      - omitted (or `manager=all`) — every manager + market (the
        original `/analizar` flow).
    """
    manager_arg = request.args.get("manager")
    manager_id: int | None
    if manager_arg in (None, "", "all"):
        manager_id = None
    else:
        try:
            manager_id = int(manager_arg)
        except (TypeError, ValueError):
            return (
                jsonify({"status": "error", "error": "manager must be an integer"}),
                400,
            )
    return _run_action("teams", lambda: actions.run_teams(manager_id))


@app.route("/managers", methods=["GET"])
def managers():
    """League managers — used by the bot's `/analizar` picker."""
    return _run_action("managers", actions.list_managers)


@app.route("/pact", methods=["GET"])
def pact():
    """Managers + who the non-aggression pact protects — the `/pacto` picker."""
    return _run_action("pact", actions.list_pact_managers)


@app.route("/pact/toggle", methods=["POST"])
def pact_toggle():
    """Flip one manager in or out of the pact."""
    payload = request.get_json(silent=True) or {}
    manager_id = payload.get("manager_id")
    if manager_id is None:
        return jsonify({"status": "error", "error": "manager_id is required"}), 400
    try:
        manager_id = int(manager_id)
    except (TypeError, ValueError):
        return jsonify({"status": "error", "error": "manager_id must be an int"}), 400
    return _run_action("pact.toggle", lambda: actions.toggle_pact(manager_id))


@app.route("/market", methods=["GET"])
def market():
    """Transfer market only — was /mercado."""
    return _run_action("market", actions.run_market)


@app.route("/lineups/auto-pick", methods=["POST"])
def lineups_auto_pick():
    """Pick best lineup, apply on Biwenger, confirm via Telegram — was /alinear.

    Query param `dry_run=1` previews the lineup without doing the
    Biwenger PUT — sends the same Telegram message but tagged "Preview".
    """
    dry_run_raw = (request.args.get("dry_run") or "").strip().lower()
    dry_run = dry_run_raw in ("1", "true", "yes")
    return _run_action(
        "lineups.auto-pick", lambda: actions.run_auto_pick_lineup(dry_run=dry_run)
    )


@app.route("/lineups/kickoff", methods=["POST"])
def lineups_kickoff():
    """Cron-triggered every quarter hour: set the lineup half an hour before
    the round's first kick-off, and do nothing at every other tick."""
    return _run_action("lineups.kickoff", actions.run_kickoff_lineup)


@app.route("/budget/recommendations", methods=["GET"])
def budget_recommendations():
    """Top-N affordable clausulazo targets per position.

    Query params:
      - `top=N`     — players per position, 1–10, default 3.
      - `margin=N`  — fixed extra euros over current cash to count as
                       "affordable", 0–50M. **If omitted, a dynamic margin
                       is computed from cash** (see compute_dynamic_margin).
    """
    try:
        top = int(request.args.get("top", recommendations.DEFAULT_TOP_N))
    except (TypeError, ValueError):
        top = recommendations.DEFAULT_TOP_N
    top = max(1, min(10, top))

    margin_arg = request.args.get("margin")
    if margin_arg is None:
        margin = None  # dynamic
    else:
        try:
            margin = max(0, min(50_000_000, int(margin_arg)))
        except (TypeError, ValueError):
            margin = None  # fall back to dynamic on garbage

    return _run_action(
        "budget.recommendations",
        lambda: recommendations.run_recommendations(top=top, margin=margin),
    )


@app.route("/scraper/trigger", methods=["POST"])
def scraper_trigger():
    """Queue an execution of the scraper Cloud Run Job — bot's /scrapper."""
    return _run_action("scraper.trigger", scraper.run_trigger_scraper)


@app.route("/emergency/clausulazo/preview", methods=["POST"])
def emergency_clausulazo_preview():
    """Compute the emergency target + post confirmation message — bot's /emergencia.

    Query params (set by the bot when the user taps a selector button
    after a multi-clausulazo run):
      - `force_position=<2|3|4>` — skip detection, lock target to that
        outfield position. Anything outside that range (including the
        goalkeeper line) is a 400.
      - `force_weakest=1` — skip detection, target the weakest line.

    Side effect: one Telegram message (selector OR confirmation). The
    bot does not read the JSON response — the flow rides on the
    inline-keyboard callbacks the user taps.
    """
    force_position_raw = (request.args.get("force_position") or "").strip()
    force_weakest_raw = (request.args.get("force_weakest") or "").strip().lower()
    force_weakest = force_weakest_raw in ("1", "true", "yes")
    force_position: int | None = None
    if force_position_raw:
        try:
            force_position = int(force_position_raw)
        except ValueError:
            force_position = None
        if force_position not in emergency.OUTFIELD_POSITION_IDS:
            return (
                jsonify({"status": "error", "error": "force_position must be 2-4"}),
                400,
            )
    return _run_action(
        "emergency.preview",
        lambda: emergency.preview_clausulazo(
            force_position=force_position, force_weakest=force_weakest
        ),
    )


@app.route("/emergency/clausulazo/execute", methods=["POST"])
def emergency_clausulazo_execute():
    """Fire the approved clausulazo.

    Query params (passed by the bot from the inline-keyboard payload):
      - `player_id` — Biwenger player id to clause.
      - `owner_id` — current owner's user id (becomes `to` in the POST).
      - `amount` — euros (must be ≥ clause_value or Biwenger 4xxes).
      - `issued` — Unix seconds the button was built; absent on a button
        older than the field, which the execute refuses as stale.
    """
    try:
        player_id = int(request.args["player_id"])
        owner_id = int(request.args["owner_id"])
        amount = int(request.args["amount"])
        issued = int(request.args["issued"]) if "issued" in request.args else None
    except (KeyError, TypeError, ValueError):
        return (
            jsonify(
                {
                    "status": "error",
                    "error": "player_id, owner_id, amount required (int)",
                }
            ),
            400,
        )
    return _run_action(
        "emergency.execute",
        lambda: emergency.execute_clausulazo(
            player_id=player_id, owner_user_id=owner_id, amount=amount, issued=issued
        ),
    )


@app.route("/emergency/rebuild/execute", methods=["POST"])
def emergency_rebuild_execute():
    """Fire the approved rebuild plan — bot's `e:r:<plan_id>` callback.

    Query params:
      - `plan_id` — id of the plan stored by `_preview_rebuild`
        (`emergencia/{season}/planes/{plan_id}`).
    """
    plan_id = (request.args.get("plan_id") or "").strip()
    if not plan_id:
        return jsonify({"status": "error", "error": "plan_id required"}), 400
    return _run_action("emergency.rebuild", lambda: emergency.execute_rebuild(plan_id))


@app.route("/offers/inbox", methods=["POST"])
def offers_inbox():
    """List + score received offers, post one Telegram message per offer.

    `notify_empty=True` so an on-demand `/ofertas` always lands a reply in
    the chat — without it the user is stuck staring at the bot's
    "procesando…" line when the inbox happens to be empty. The digest
    path (`digests.run_daily`) calls the function directly with the
    default `notify_empty=False` so the morning briefing stays silent
    on no-offers days.
    """
    return _run_action(
        "offers.inbox",
        lambda: offers.run_offers_inbox(notify_empty=True),
    )


@app.route("/offers/decide", methods=["POST"])
def offers_decide():
    """Accept or reject a received offer.

    Query params:
      - `offer_id` (int, required)
      - `decision` (string, required; must be `accepted` or `rejected`)
    """
    try:
        offer_id = int(request.args["offer_id"])
    except (KeyError, TypeError, ValueError):
        return (
            jsonify({"status": "error", "error": "offer_id required (int)"}),
            400,
        )
    decision = (request.args.get("decision") or "").strip().lower()
    if decision not in offers.VALID_DECISIONS:
        return (
            jsonify(
                {
                    "status": "error",
                    "error": (
                        f"decision must be one of {list(offers.VALID_DECISIONS)}"
                    ),
                }
            ),
            400,
        )
    return _run_action(
        "offers.decide",
        lambda: offers.run_offer_decision(offer_id=offer_id, decision=decision),
    )


# --- Draft endpoints ---------------------------------------------------

# These do not use `_run_action` — the response shapes are the bot's
# contract (every reply carries `message`, a ready-to-send Spanish
# string) and differ per route, unlike the uniform `{"status": "ok", ...}`
# envelope the rest of the API uses. A 500 never carries the exception: the
# body goes to the group as it is.

_DRAFT_INTERNAL_ERROR = (
    "❌ El servidor del draft ha fallado. Prueba otra vez en un momento; "
    "si se repite, avisa al admin."
)


def _announce_draft(result: dict) -> dict:
    """Post a final pick, confirmation or undo outcome to the draft group from
    here and mark the body `sent`, so the bot, which Cloud Run may throttle
    once it has answered Telegram, cannot lose it. An `ambiguous` pick is left
    to the bot, which draws the candidate buttons; a failed send leaves the
    body unmarked for the bot to relay."""
    # An ambiguous pick and an undo awaiting its confirmation carry a button
    # only the bot can attach: the bot posts those.
    if result.get("status") in ("ambiguous", "confirm") or not (
        config.TELEGRAM_DRAFT_CHAT_ID
    ):
        return result
    texts = [t for t in [result.get("message"), *(result.get("messages") or [])] if t]
    if not texts:
        return result
    delivered = all(
        [
            send_telegram_message(
                bot_token=config.TELEGRAM_BOT_TOKEN,
                chat_id=config.TELEGRAM_DRAFT_CHAT_ID,
                text=text,
                reply_markup=result.get("reply_markup") if n == 0 else None,
            )
            for n, text in enumerate(texts)
        ]
    )
    _send_situation(result.get("situation"))
    return {**result, "sent": delivered} if delivered else result


def _send_situation(tips: dict | None) -> None:
    """The next manager's situation (money, ceiling, needs), seen only by
    them. Best effort and outside `sent`: delivery is not guaranteed, and
    the 💡 button under the turn message asks again."""
    if not tips:
        return
    receiver = str(tips.get("telegram_user_id") or "")
    if not (receiver.isascii() and receiver.isdigit()):
        return
    if not send_telegram_message(
        bot_token=config.TELEGRAM_BOT_TOKEN,
        chat_id=config.TELEGRAM_DRAFT_CHAT_ID,
        text=tips.get("message", ""),
        reply_markup=tips.get("reply_markup"),
        ephemeral={"receiver_user_id": int(receiver)},
    ):
        logger.warning("Draft situation was not delivered.")


@app.route("/draft/managers", methods=["GET"])
def draft_managers():
    """List the draft managers and who has claimed each — backs the `/soy` picker."""
    try:
        return jsonify(draft_service.list_draft_managers()), 200
    except Exception:
        logger.exception("draft.managers failed.")
        return jsonify({"managers": [], "message": "❌ Error al listar managers."}), 500


@app.route("/draft/register", methods=["POST"])
def draft_register():
    """Bind a Telegram user to a draft manager — bot's registration step."""
    body = request.get_json(silent=True) or {}
    telegram_user_id = str(body.get("telegram_user_id") or "").strip()
    name = str(body.get("name") or "").strip()
    manager_id = body.get("manager_id")
    if not telegram_user_id or (not name and manager_id is None):
        return (
            jsonify(
                {
                    "ok": False,
                    "manager_id": None,
                    "manager_name": "",
                    "message": "Faltan telegram_user_id y un nombre o manager_id.",
                }
            ),
            400,
        )
    try:
        return (
            jsonify(draft_service.register_manager(telegram_user_id, name, manager_id)),
            200,
        )
    except Exception:
        logger.exception("draft.register failed.")
        return (
            jsonify(
                {
                    "ok": False,
                    "manager_id": None,
                    "manager_name": "",
                    "message": _DRAFT_INTERNAL_ERROR,
                }
            ),
            500,
        )


@app.route("/draft/release", methods=["POST"])
def draft_release():
    """Admin only: unbind every account from a draft manager."""
    body = request.get_json(silent=True) or {}
    telegram_user_id = str(body.get("telegram_user_id") or "").strip()
    name = str(body.get("name") or "").strip()
    if not telegram_user_id or not name:
        return (
            jsonify(
                {
                    "ok": False,
                    "message": "Escribe a quién liberar: <code>/liberar Javi</code>.",
                }
            ),
            400,
        )
    try:
        return jsonify(draft_service.release_manager(telegram_user_id, name)), 200
    except Exception:
        logger.exception("draft.release failed.")
        return (
            jsonify({"ok": False, "message": "❌ No se pudo liberar al manager."}),
            500,
        )


@app.route("/draft/situation", methods=["POST"])
def draft_situation():
    """The 💡 button: the tapper's situation, if it is their turn. The bot
    shows them to the tapper only."""
    body = request.get_json(silent=True) or {}
    telegram_user_id = str(body.get("telegram_user_id") or "").strip()
    if not telegram_user_id:
        return jsonify(
            {"status": "rejected", "message": "Falta telegram_user_id."}
        ), 400
    try:
        return jsonify(draft_service.situation_for(telegram_user_id)), 200
    except Exception:
        logger.exception("draft.situation failed.")
        return (
            jsonify({"status": "rejected", "message": _DRAFT_INTERNAL_ERROR}),
            500,
        )


@app.route("/draft/state", methods=["GET"])
def draft_state():
    """Whose turn it is, plus budgets/spend/squad size per manager."""
    try:
        return jsonify(draft_service.get_state()), 200
    except Exception:
        logger.exception("draft.state failed.")
        return (
            jsonify(
                {
                    "completed": False,
                    "pick_number": 0,
                    "round": 0,
                    "position": 0,
                    "manager_id": None,
                    "manager_name": "",
                    "budgets": {},
                    "spent": {},
                    "squad_counts": {},
                    "message": _DRAFT_INTERNAL_ERROR,
                }
            ),
            500,
        )


@app.route("/draft/pick", methods=["POST"])
def draft_pick():
    """Resolve free-text `query` against the frozen market and apply the pick."""
    body = request.get_json(silent=True) or {}
    telegram_user_id = str(body.get("telegram_user_id") or "").strip()
    query = str(body.get("query") or "").strip()
    if not telegram_user_id or not query:
        return (
            jsonify(
                {
                    "status": "rejected",
                    "error": "BAD_REQUEST",
                    "message": "Faltan telegram_user_id o query.",
                }
            ),
            400,
        )
    try:
        result = draft_service.submit_pick(telegram_user_id, query)
    except Exception:
        logger.exception("draft.pick failed.")
        failed = {
            "status": "rejected",
            "error": "INTERNAL_ERROR",
            "message": _DRAFT_INTERNAL_ERROR,
        }
        return jsonify(_announce_draft(failed)), 500
    return jsonify(_announce_draft(result)), 200


@app.route("/draft/pick/confirm", methods=["POST"])
def draft_pick_confirm():
    """Apply a pick the user already disambiguated (tapped a candidate)."""
    body = request.get_json(silent=True) or {}
    telegram_user_id = str(body.get("telegram_user_id") or "").strip()
    player_id_raw = body.get("player_id")
    if not telegram_user_id or player_id_raw is None:
        return (
            jsonify(
                {
                    "status": "rejected",
                    "error": "BAD_REQUEST",
                    "message": "Faltan telegram_user_id o player_id.",
                }
            ),
            400,
        )
    try:
        player_id = int(player_id_raw)
    except (TypeError, ValueError):
        return (
            jsonify(
                {
                    "status": "rejected",
                    "error": "BAD_REQUEST",
                    "message": "player_id debe ser un entero.",
                }
            ),
            400,
        )
    expected = body.get("pick")
    try:
        expected = int(expected) if expected is not None else None
    except (TypeError, ValueError):
        return (
            jsonify(
                {
                    "status": "rejected",
                    "error": "BAD_REQUEST",
                    "message": "pick debe ser un entero.",
                }
            ),
            400,
        )
    try:
        result = draft_service.confirm_pick(telegram_user_id, player_id, expected)
    except Exception:
        logger.exception("draft.pick.confirm failed.")
        failed = {
            "status": "rejected",
            "error": "INTERNAL_ERROR",
            "message": _DRAFT_INTERNAL_ERROR,
        }
        return jsonify(_announce_draft(failed)), 500
    return jsonify(_announce_draft(result)), 200


@app.route("/draft/undo", methods=["POST"])
def draft_undo():
    """Revert the most recent pick — restricted to the draft admin. Without
    `pick` it only answers a `confirm` naming the pick to undo."""
    body = request.get_json(silent=True) or {}
    telegram_user_id = str(body.get("telegram_user_id") or "").strip()
    if not telegram_user_id:
        return (
            jsonify({"status": "rejected", "message": "Falta telegram_user_id."}),
            400,
        )
    expected = body.get("pick")
    try:
        expected = int(expected) if expected is not None else None
    except (TypeError, ValueError):
        return (
            jsonify({"status": "rejected", "message": "pick debe ser un entero."}),
            400,
        )
    try:
        result = draft_service.undo_last_pick(telegram_user_id, expected)
    except Exception:
        logger.exception("draft.undo failed.")
        failed = {"status": "rejected", "message": _DRAFT_INTERNAL_ERROR}
        return jsonify(_announce_draft(failed)), 500
    return jsonify(_announce_draft(result)), 200


@app.route("/draft/export", methods=["GET"])
def draft_export():
    """Every applied pick, in draft order — the season's audit trail."""
    try:
        return jsonify(draft_service.export_picks()), 200
    except Exception:
        logger.exception("draft.export failed.")
        return (
            jsonify(
                {
                    "message": _DRAFT_INTERNAL_ERROR,
                    "picks": [],
                }
            ),
            500,
        )


# --- Scheduler-triggered endpoints -----------------------------------------


@app.route("/periodico/portada", methods=["POST"])
def periodico_portada():
    """Publish a league front page sent to the bot as an image.

    JSON body: `file_id` (Telegram), `caption` (`[YYYY-MM-DD ]Titular`) and
    `kind` (`document`/`photo`).

    Answers 200 with a ready-to-send `message` even when the front page is
    rejected — a missing headline or a PNG is the operator's to fix, and the
    bot relays the instructions verbatim rather than an error trace.
    """
    body = request.get_json(silent=True) or {}
    file_id = (body.get("file_id") or "").strip()
    if not file_id:
        return jsonify({"status": "error", "error": "file_id required"}), 400
    return _run_action(
        "periodico.portada",
        lambda: periodico.publish_portada(
            file_id=file_id,
            caption=body.get("caption") or "",
            kind=body.get("kind") or "photo",
        ),
    )


@app.route("/digests/daily", methods=["POST"])
def digests_daily():
    """Cron-triggered: send "my team + market" PNGs to Telegram."""
    return _run_action("digests.daily", digests.run_daily)


@app.route("/league/compare", methods=["POST"])
def league_compare_route():
    """Every squad in the league ranked by value and by projection.

    On demand rather than chained into the digest: the value is in reading it
    *while deciding whether to buy*, and a fifth message every morning is
    noise. Answers are cached for a few minutes so a repeated tap costs no
    second round-trip.
    """
    return _run_action("league.compare", actions.run_league_compare)


@app.route("/league/cash", methods=["POST"])
def league_cash_route():
    """Every manager's cash and max bid, rebuilt from the board — `/saldos`."""
    return _run_action("league.cash", actions.run_league_cash)


def _chat_id_from_body():
    chat_id = str((request.get_json(silent=True) or {}).get("chat_id") or "").strip()
    return chat_id or None


@app.route("/public/league/cash", methods=["POST"])
def public_league_cash_route():
    """`/saldos` for an allowlisted league member, answered to his chat."""
    chat_id = _chat_id_from_body()
    if chat_id is None:
        return jsonify({"status": "error", "error": "chat_id is required"}), 400
    return _run_action(
        "public.league.cash", lambda: actions.run_public_league_cash(chat_id)
    )


@app.route("/public/movements", methods=["POST"])
def public_movements_route():
    """`/movimientos` for an allowlisted league member."""
    chat_id = _chat_id_from_body()
    if chat_id is None:
        return jsonify({"status": "error", "error": "chat_id is required"}), 400
    return _run_action(
        "public.movements", lambda: actions.run_public_movements(chat_id)
    )


@app.route("/public/check", methods=["POST"])
def public_check_route():
    """Whether a chat may use the public commands; remembers it when not."""
    chat_id = _chat_id_from_body()
    if chat_id is None:
        return jsonify({"status": "error", "error": "chat_id is required"}), 400
    title = str((request.get_json(silent=True) or {}).get("title") or "")[:60]
    return _run_action(
        "public.check", lambda: actions.check_public_chat(chat_id, title)
    )


@app.route("/public/managers", methods=["POST"])
def public_managers_route():
    """The rivals a public chat may analyse (never the owner)."""
    chat_id = _chat_id_from_body()
    if chat_id is None:
        return jsonify({"status": "error", "error": "chat_id is required"}), 400
    return _run_action("public.managers", lambda: actions.list_public_managers(chat_id))


@app.route("/public/teams", methods=["POST"])
def public_teams_route():
    """One rival's squad image for a public chat: `{chat_id, manager_id}`."""
    chat_id = _chat_id_from_body()
    try:
        manager_id = int((request.get_json(silent=True) or {}).get("manager_id"))
    except (TypeError, ValueError):
        manager_id = None
    if chat_id is None or manager_id is None:
        return (
            jsonify({"status": "error", "error": "chat_id and manager_id required"}),
            400,
        )
    return _run_action(
        "public.teams", lambda: actions.run_public_team(chat_id, manager_id)
    )


@app.route("/league/top", methods=["POST"])
def league_top_route():
    """The five best players of every squad — `/top` in the owner's chat."""
    return _run_action("league.top", actions.run_league_top)


@app.route("/public/top", methods=["POST"])
def public_top_route():
    """`/top` for an allowlisted chat."""
    chat_id = _chat_id_from_body()
    if chat_id is None:
        return jsonify({"status": "error", "error": "chat_id is required"}), 400
    return _run_action("public.top", lambda: actions.run_public_top(chat_id))


@app.route("/public/members", methods=["GET"])
def public_members_route():
    """The public allowlist — the bot's gate and the `/publico` list."""
    return _run_action("public.members", actions.list_public_members)


@app.route("/public/members", methods=["POST"])
def public_members_edit_route():
    """Add or remove one member: `{"user_id": int, "action": "add"|"remove",
    "name"?: str}`."""
    payload = request.get_json(silent=True) or {}
    action = payload.get("action")
    if action not in ("add", "remove"):
        return jsonify({"status": "error", "error": "action must be add|remove"}), 400
    try:
        user_id = int(payload.get("user_id"))
    except (TypeError, ValueError):
        return jsonify({"status": "error", "error": "user_id must be an int"}), 400
    name = str(payload.get("name") or "").strip()[:30] or None
    return _run_action(
        "public.members.edit",
        lambda: actions.edit_public_members(user_id, action, name),
    )


@app.route("/public/members/migrate", methods=["POST"])
def public_members_migrate_route():
    """`{"from": int, "to": int}`: a group Telegram turned into a supergroup."""
    payload = request.get_json(silent=True) or {}
    try:
        old_id, new_id = int(payload.get("from")), int(payload.get("to"))
    except (TypeError, ValueError):
        return jsonify({"status": "error", "error": "from and to must be ints"}), 400
    return _run_action(
        "public.members.migrate",
        lambda: actions.migrate_public_member(old_id, new_id),
    )


@app.route("/market/auto-bid", methods=["POST"])
def market_auto_bid():
    """Cron-triggered (07:15 Madrid): tiered auto-bid on the daily market.

    Idempotent across same-day retries — bids are logged to Firestore
    under `auto_bid_log/{date}/bids` and skipped on replay.
    """
    return _run_action("market.auto-bid", auto_bid.run_auto_bid)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    # Loopback only: the Werkzeug debugger executes code for whoever reaches it.
    app.run(debug=True, host="127.0.0.1", port=port)
