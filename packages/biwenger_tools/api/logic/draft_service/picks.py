"""Reserving, applying and undoing a pick — everything that can move a
player in Biwenger, and the public entry points the bot calls."""

import time
from html import escape
from typing import Optional

from core.utils import get_logger
from packages.biwenger_tools.api import config
from packages.biwenger_tools.api.logic import draft
from packages.biwenger_tools.constants import LEAGUE_MEMBERS

from . import store
from .managers import _get_registered_manager, telegram_id_of
from .market import _load_market, _transfer_landed, _with_session
from .state import _reject_if_closed, close_draft, load_state, mention
from .store import (
    ERROR_BIWENGER_TRANSFER_FAILED,
    ERROR_NOT_REGISTERED,
    ERROR_PICK_IN_PROGRESS,
    ERROR_STALE_PICK,
    PICK_STATUS_APPLIED,
    PICK_STATUS_RESERVED,
    PICK_STATUS_REVERTED,
    STATE_DOC_ID,
    _eur,
    _format_wait,
    _pick_doc_id,
    _picks_path,
    _rejected,
    _state_path,
)

logger = get_logger(__name__)

# How long a pick in flight, or an undo in flight, holds off the other. A
# Biwenger transfer or a release plus refund takes seconds; past this a
# claim is a crash's leftover, not work under way.
IN_FLIGHT_S = 300


def _recent(stamp, now: float) -> bool:
    return bool(stamp) and now - float(stamp) < IN_FLIGHT_S


def _reserve_pick(
    manager_id: int,
    player_id: int,
    players_by_id: dict,
    expected_pick: Optional[int] = None,
) -> dict:
    """Validate the pick and, if legal, atomically reserve its slot. With
    `expected_pick` (a button's pick number), refuse unless it is still the
    current pick: a button outlives its turn.

    Returns one of:
      `{"outcome": "invalid", "error": ..., "message": ...}`
      `{"outcome": "duplicate", "pick": <existing pick doc>}`
      `{"outcome": "reserved", "pick": <new pick doc>}`

    The deterministic `R{round}P{position}` doc id is derived from the
    persisted state's current pick number, read inside the same
    transaction — so two concurrent requests for the same slot can only
    ever have one of them win the `create`, and the loser comes back as
    "duplicate" rather than racing a second Biwenger call.
    """
    season = config.DRAFT_SEASON

    def txn(transaction):
        client = store.fs.get_client()
        state_ref = client.collection(_state_path(season)).document(STATE_DOC_ID)
        state_snapshot = state_ref.get(transaction=transaction)
        state = (
            draft.state_from_dict(state_snapshot.to_dict())
            if state_snapshot.exists
            else draft.new_draft_state()
        )

        if state.picks:
            last = state.picks[-1]
            last_ref = client.collection(_picks_path(season)).document(
                _pick_doc_id(last.round, last.position)
            )
            last_doc = last_ref.get(transaction=transaction).to_dict() or {}
            if _recent(last_doc.get("undoing_at"), time.time()):
                return {
                    "outcome": "invalid",
                    "error": ERROR_PICK_IN_PROGRESS,
                    "message": (
                        "⏳ El admin está deshaciendo el último fichaje. "
                        "Espera a que termine y repite el /pick."
                    ),
                }

        if (
            expected_pick is not None
            and draft.current_pick_number(state) != expected_pick
        ):
            return {
                "outcome": "invalid",
                "error": ERROR_STALE_PICK,
                "message": (
                    "⌛ Ese botón era de un turno anterior. Pide <code>/pick</code> "
                    "otra vez."
                ),
            }

        result = draft.validate_pick(state, manager_id, player_id, players_by_id)
        if not result.ok:
            return {
                "outcome": "invalid",
                "error": result.error.name,
                "message": result.message,
            }

        pick_num = draft.current_pick_number(state)
        round_num, position, _ = draft.pick_number_to_slot(pick_num, state.order)
        doc_id = _pick_doc_id(round_num, position)
        pick_ref = client.collection(_picks_path(season)).document(doc_id)
        existing = pick_ref.get(transaction=transaction)
        # A reverted slot is free again: undo rewinds the turn to the same
        # manager, who then re-picks into this very doc id. Only `reserved` and
        # `applied` mean "already in flight" and must block a second call.
        if (
            existing.exists
            and (existing.to_dict() or {}).get("status") != PICK_STATUS_REVERTED
        ):
            return {"outcome": "duplicate", "pick": existing.to_dict()}

        row = players_by_id[player_id]
        pick_doc = {
            "round": round_num,
            "position": position,
            "global_pick": pick_num,
            "manager_id": manager_id,
            "manager_name": LEAGUE_MEMBERS.get(manager_id, str(manager_id)),
            "player_id": player_id,
            "player_name": row.get("name"),
            "player_team": row.get("team"),
            "price": int(row.get("price") or 0),
            "status": PICK_STATUS_RESERVED,
            "applied_to_biwenger": False,
            "reserved_at": time.time(),
        }
        transaction.set(pick_ref, pick_doc)
        return {"outcome": "reserved", "pick": pick_doc}

    return store.fs.run_transaction(txn)


def _finalize_pick(manager_id: int, player_id: int, players_by_id: dict) -> tuple:
    """Apply the (already-reserved, already-validated) pick to `DraftState`.

    Returns `(new_state, waited_seconds)`. `waited_seconds` is how long this
    manager sat on the clock, and is `None` for the opening pick, which has no
    preceding turn to measure from.

    `turn_started_at` rides on the state document but deliberately not on
    `DraftState`: the pure engine has no business knowing about clocks. It has
    to be written in the same `set` as the state — that call replaces the whole
    document, so a separate write would be wiped by the next pick.
    """

    def txn(transaction):
        client = store.fs.get_client()
        state_ref = client.collection(_state_path(config.DRAFT_SEASON)).document(
            STATE_DOC_ID
        )
        state_snapshot = state_ref.get(transaction=transaction)
        stored = state_snapshot.to_dict() if state_snapshot.exists else None
        state = draft.state_from_dict(stored) if stored else draft.new_draft_state()
        started_at = (stored or {}).get("turn_started_at")
        new_state, result = draft.apply_pick(
            state, manager_id, player_id, players_by_id
        )
        if not result.ok:
            # Reservation already validated this exact pick moments ago with
            # nothing else able to advance `state` in between — this branch
            # is unreachable in practice, kept as a defensive backstop.
            logger.error(
                "Pick failed to apply after a successful reservation.",
                extra={"manager_id": manager_id, "player_id": player_id},
            )
            return state, None
        now = time.time()
        transaction.set(
            state_ref, {**draft.state_to_dict(new_state), "turn_started_at": now}
        )
        waited = round(now - started_at) if started_at else None
        return new_state, waited

    return store.fs.run_transaction(txn)


def _duplicate_pick_response(pick_doc: dict) -> dict:
    manager_name = pick_doc.get("manager_name") or str(pick_doc.get("manager_id"))
    player_name = pick_doc.get("player_name") or pick_doc.get("player_id")

    if pick_doc.get("status") == PICK_STATUS_APPLIED:
        state = load_state()
        manager_id = pick_doc.get("manager_id")
        remaining = state.budgets.get(manager_id, 0) - state.spent.get(manager_id, 0)
        next_manager_id = draft.whose_turn(state)
        next_manager = (
            LEAGUE_MEMBERS.get(next_manager_id, "")
            if next_manager_id is not None
            else ""
        )
        return {
            "status": "applied",
            "message": (
                f"Ese fichaje ya se aplicó antes: {manager_name} fichó a "
                f"{player_name}. No repito la llamada a Biwenger."
            ),
            "player": {
                "player_id": pick_doc.get("player_id"),
                "name": pick_doc.get("player_name"),
                "team": pick_doc.get("player_team"),
                "price": pick_doc.get("price"),
            },
            "remaining": remaining,
            "next_manager": next_manager,
        }

    # status == "reserved": a previous attempt crashed between reserving the
    # slot and confirming it with Biwenger. Retrying blindly risks charging
    # twice, so this needs a human to check Biwenger directly.
    return {
        "status": "rejected",
        "error": ERROR_PICK_IN_PROGRESS,
        "message": (
            f"El fichaje de {manager_name} ({player_name}) quedó a medias — "
            "reservado pero sin confirmar en Biwenger. No reintento en automático "
            "para no cobrar dos veces; comprueba Biwenger y avisa al admin."
        ),
    }


def _applied_response(
    new_state: draft.DraftState,
    manager_id: int,
    player_id: int,
    players_by_id: dict,
    price: int,
    applied_to_biwenger: bool,
    waited_seconds: Optional[float] = None,
) -> dict:
    manager_name = LEAGUE_MEMBERS.get(manager_id, str(manager_id))
    remaining = new_state.budgets.get(manager_id, 0) - new_state.spent.get(
        manager_id, 0
    )
    next_manager_id = draft.whose_turn(new_state)
    next_manager = (
        LEAGUE_MEMBERS.get(next_manager_id, "") if next_manager_id is not None else ""
    )
    row = players_by_id[player_id]

    sim_note = (
        "" if applied_to_biwenger else " (modo simulación: Biwenger no se ha tocado)"
    )
    if next_manager_id is None:
        # Nobody left to pick: shut the door behind the last one so a stray
        # `/deshacer` in October cannot sell a player mid-season.
        close_draft()
        turn_note = (
            "🏁 ¡Draft completado! Fichajes y deshacer quedan bloqueados: "
            "a partir de ahora se opera desde la app."
        )
    else:
        turn_note = f"🎯 Turno de {mention(next_manager_id)}."
    wait_note = (
        f"\n⏱️ Ha tardado {_format_wait(waited_seconds)}."
        if waited_seconds is not None
        else ""
    )
    message = (
        f"✅ <b>{manager_name}</b> ficha a <b>{row['name']}</b> ({row['team']}) "
        f"por {_eur(price)}{sim_note}.{wait_note}\n"
        f"Le quedan {_eur(remaining)}. {turn_note}"
    )

    response = {
        "status": "applied",
        "message": message,
        "player": {
            "player_id": player_id,
            "name": row["name"],
            "team": row["team"],
            "price": price,
        },
        "remaining": remaining,
        "next_manager": next_manager,
    }
    # The pick is bought and recorded by now: advice that fails must not
    # turn a done pick into a reported failure.
    if next_manager_id is None:
        # The last pick takes the draft group's reply keyboard away with it.
        response["reply_markup"] = {"remove_keyboard": True}
    try:
        if next_manager_id is not None:
            response["reply_markup"] = turn_keyboard(
                draft.current_pick_number(new_state)
            )
        receiver = (
            telegram_id_of(next_manager_id) if next_manager_id is not None else None
        )
        if receiver and next_manager_id is not None:
            response["suggestions"] = {
                "telegram_user_id": receiver,
                **_suggestions(new_state, next_manager_id, players_by_id, receiver),
            }
    except Exception:
        logger.exception("Draft advice failed after an applied pick.")
        if next_manager_id is not None:
            response.pop("reply_markup", None)
        response.pop("suggestions", None)
    return response


def _apply_confirmed_pick(
    manager_id: int,
    player_id: int,
    players_by_id: dict,
    expected_pick: Optional[int] = None,
) -> dict:
    if player_id not in players_by_id:
        return _rejected(
            draft.DraftError.PLAYER_UNKNOWN.name,
            "No encuentro a ese jugador en el mercado del draft.",
        )

    reservation = _reserve_pick(manager_id, player_id, players_by_id, expected_pick)
    outcome = reservation["outcome"]

    if outcome == "invalid":
        message = reservation["message"]
        # The pure engine names the manager on turn but knows nothing about
        # Telegram; the whole point of this rejection is to wake that person
        # up, so upgrade the name to a mention here.
        if reservation["error"] == draft.DraftError.NOT_YOUR_TURN.name:
            turn = draft.whose_turn(load_state())
            if turn is not None:
                message = f"⛔ No es tu turno — le toca a {mention(turn)}."
        return _rejected(reservation["error"], message)
    if outcome == "duplicate":
        return _duplicate_pick_response(reservation["pick"])

    pick_doc = reservation["pick"]
    doc_id = _pick_doc_id(pick_doc["round"], pick_doc["position"])
    price = pick_doc["price"]

    applied_to_biwenger = False
    if config.DRAFT_APPLY_TO_BIWENGER:
        try:
            # Touch the session only now: the slot is reserved and the transfer
            # is certain, so a rejected or duplicate pick never authenticates.
            _with_session(
                lambda client: client.transfer_player(
                    player_id=player_id,
                    manager_id=manager_id,
                    amount=price,
                )
            )
            applied_to_biwenger = True
        except Exception:
            logger.exception(
                "Biwenger transfer failed for a draft pick.", extra={"pick": doc_id}
            )
            landed = _transfer_landed(manager_id, player_id)
            if landed is True:
                # The transfer went through and only the response was lost.
                # Finalising is the honest record; retrying would buy twice.
                logger.info(
                    "Lost response, but Biwenger has the player — finalising.",
                    extra={"pick": doc_id},
                )
                applied_to_biwenger = True
            else:
                store.fs.set_document(
                    _picks_path(config.DRAFT_SEASON),
                    doc_id,
                    {
                        "status": (
                            PICK_STATUS_REVERTED
                            if landed is False
                            else PICK_STATUS_RESERVED
                        )
                    },
                    merge=True,
                )
                return _rejected(
                    ERROR_BIWENGER_TRANSFER_FAILED,
                    (
                        "❌ Biwenger no aceptó el fichaje y no se ha aplicado nada. "
                        "Vuelve a intentarlo en un minuto."
                        if landed is False
                        else "⚠️ Se perdió la conexión con Biwenger y no he podido "
                        "comprobar si el fichaje entró. La plaza queda bloqueada "
                        "a propósito: avisa al admin, reintentar podría ficharlo "
                        "dos veces."
                    ),
                )

    new_state, waited = _finalize_pick(manager_id, player_id, players_by_id)
    if player_id not in new_state.squads.get(manager_id, []):
        # The state did not advance (an undo landed between the reservation
        # and here): the slot stays reserved for the admin, never announced.
        logger.error("Reserved pick could not be finalised.", extra={"pick": doc_id})
        return _rejected(
            ERROR_PICK_IN_PROGRESS,
            "⚠️ El fichaje quedó reservado pero no se pudo cerrar. Avisa al admin.",
        )
    store.fs.set_document(
        _picks_path(config.DRAFT_SEASON),
        doc_id,
        {
            "status": PICK_STATUS_APPLIED,
            "applied_to_biwenger": applied_to_biwenger,
            "applied_at": time.time(),
            "waited_seconds": waited,
        },
        merge=True,
    )

    return _applied_response(
        new_state,
        manager_id,
        player_id,
        players_by_id,
        price,
        applied_to_biwenger,
        waited,
    )


# ---------------------------------------------------------------------------
# Public entry points
# ---------------------------------------------------------------------------


def turn_keyboard(pick_number: int) -> dict:
    """The 💡 button under a turn message: whoever is on turn taps it for
    suggestions only they see."""
    return {
        "inline_keyboard": [
            [
                {
                    "text": "💡 Sugerencias para quien tiene el turno",
                    "callback_data": f"g:{pick_number}",
                    "style": "primary",
                }
            ]
        ]
    }


def _option(state: draft.DraftState, manager_id: int, row: dict, players: dict) -> dict:
    """One player as a button offers it: who, what, and what the pick leaves."""
    money, needs = draft.after_pick(state, manager_id, row["player_id"], players)
    return {
        "player_id": row["player_id"],
        "name": row["name"],
        "team": row["team"],
        "price": row["price"],
        "money_left": money,
        "needs": draft.describe_needs(needs),
    }


def _candidates_text(header: str, options: list) -> str:
    """A header, then one line per option with what picking it leaves."""
    lines = [header, ""]
    for n, o in enumerate(options, start=1):
        lines.append(
            f"{n}. <b>{escape(o['name'])}</b> ({escape(o['team'])}) · "
            f"{_eur(o['price'])} → te quedan {_eur(o['money_left'])} · "
            f"faltan {o['needs']}"
        )
    return "\n".join(lines)


def _suggestions(
    state: draft.DraftState, manager_id: int, players: dict, telegram_user_id: str
) -> dict:
    """The manager on turn's suggestions: the pick they are for, the options,
    the text, and one button per option. A button carries the tapper it is
    for and the pick number, so it buys nothing for anyone else or later."""
    pick_number = draft.current_pick_number(state)
    options = [
        _option(state, manager_id, players[pid], players)
        for pid in draft.suggest_picks(state, manager_id, players)
    ]
    money = state.budgets.get(manager_id, 0) - state.spent.get(manager_id, 0)
    squad = state.squads.get(manager_id, [])
    needs = draft.describe_needs(
        draft.lines_still_needed(draft.squad_lines(squad, players))
    )
    header = (
        f"💡 <b>Sugerencias para tu pick {pick_number}</b> (las más caras que "
        f"puedes fichar)\n💰 Tienes {_eur(money)} · te falta como mínimo: {needs}"
    )
    footer = (
        "Toca uno para ficharlo, o escribe <code>/pick nombre</code>."
        if options
        else "No encuentro ningún fichaje que te deje completar la plantilla."
    )
    lines = [_candidates_text(header, options), "", footer]
    buttons = [
        [
            {
                "text": f"{n}. {o['name']} · {_eur(o['price'])}",
                "callback_data": (
                    f"d:{telegram_user_id}:{o['player_id']}:{pick_number}"
                ),
                "style": "success",
            }
        ]
        for n, o in enumerate(options, start=1)
    ]
    return {
        "pick_number": pick_number,
        "players": options,
        "message": "\n".join(lines),
        "reply_markup": {"inline_keyboard": buttons},
    }


def suggestions_for(telegram_user_id: str) -> dict:
    """The 💡 button: suggestions for whoever tapped it, if it is their turn."""
    closed = _reject_if_closed()
    if closed is not None:
        return closed
    manager = _get_registered_manager(telegram_user_id)
    if manager is None:
        return _rejected(ERROR_NOT_REGISTERED, "Primero dime quién eres con /soy.")
    state = load_state()
    if draft.whose_turn(state) != manager["manager_id"]:
        return _rejected(
            draft.DraftError.NOT_YOUR_TURN.name,
            "Las sugerencias son para quien tiene el turno.",
        )
    return {
        "status": "ok",
        **_suggestions(
            state, manager["manager_id"], _load_market(), str(telegram_user_id)
        ),
    }


def _taken_player_ids() -> set[int]:
    """Every player already in a drafted squad."""
    return draft._drafted_player_ids(load_state())


def submit_pick(telegram_user_id: str, query: str) -> dict:
    """Resolve free-text `query` against the free players and apply the pick
    when the match is certain (`NameMatch.certain`); otherwise answer with
    the candidates for the bot to offer as buttons, one when it is a guess."""
    closed = _reject_if_closed()
    if closed is not None:
        return closed
    manager = _get_registered_manager(telegram_user_id)
    if manager is None:
        return _rejected(
            ERROR_NOT_REGISTERED,
            "No estás registrado en el draft. Regístrate primero con tu nombre.",
        )

    players_by_id = _load_market()
    taken = _taken_player_ids()
    free = [row for row in players_by_id.values() if row["player_id"] not in taken]

    match = draft.resolve_player_name(query, free)
    if match.certain:
        assert match.row is not None  # `certain` implies exactly one row
        return _apply_confirmed_pick(
            manager["manager_id"], match.row["player_id"], players_by_id
        )
    if not match.candidates:
        taken_match = draft.resolve_player_name(
            query, [players_by_id[p] for p in taken if p in players_by_id]
        )
        if taken_match.ok and taken_match.row is not None:
            return _rejected(
                draft.DraftError.PLAYER_ALREADY_TAKEN.name,
                f"⛔ {escape(taken_match.row['name'])} ya está fichado.",
            )
        return _rejected(
            draft.DraftError.PLAYER_UNKNOWN.name,
            "No encuentro a ese jugador libre en el mercado del draft.",
        )
    state = load_state()
    return {
        "status": "ambiguous",
        "pick_number": draft.current_pick_number(state),
        "candidates": [
            _option(state, manager["manager_id"], row, players_by_id)
            for row in match.candidates
        ],
        "message": _candidates_text(
            "¿Es este? Pulsa para confirmar el fichaje:"
            if match.ok
            else "Hay varios jugadores libres que encajan con eso, elige uno:",
            [
                _option(state, manager["manager_id"], row, players_by_id)
                for row in match.candidates
            ],
        ),
    }


def confirm_pick(
    telegram_user_id: str, player_id: int, expected_pick: Optional[int] = None
) -> dict:
    """Apply a pick the user tapped (a candidate or a suggestion); with
    `expected_pick`, only while that is still the current pick."""
    closed = _reject_if_closed()
    if closed is not None:
        return closed
    manager = _get_registered_manager(telegram_user_id)
    if manager is None:
        return _rejected(
            ERROR_NOT_REGISTERED,
            "No estás registrado en el draft. Regístrate primero con tu nombre.",
        )

    players_by_id = _load_market()
    return _apply_confirmed_pick(
        manager["manager_id"], player_id, players_by_id, expected_pick
    )


def _claim_undo(expected_count: int, doc_id: str) -> Optional[str]:
    """Atomically take the undo of pick `expected_count` (doc `doc_id`), or say
    why not: it is no longer the last pick, it is already undone, another undo
    of it is under way, or the next pick is in flight. The reservation of a
    new pick checks the same claim, so the two never overlap."""
    season = config.DRAFT_SEASON

    def txn(transaction):
        client = store.fs.get_client()
        now = time.time()
        state_ref = client.collection(_state_path(season)).document(STATE_DOC_ID)
        snapshot = state_ref.get(transaction=transaction)
        stored = snapshot.to_dict() if snapshot.exists else None
        state = draft.state_from_dict(stored) if stored else draft.new_draft_state()
        if len(state.picks) != expected_count:
            return "El draft ha cambiado; pide <code>/deshacer</code> otra vez."
        pick_ref = client.collection(_picks_path(season)).document(doc_id)
        pick = pick_ref.get(transaction=transaction).to_dict() or {}
        if pick.get("status") == PICK_STATUS_REVERTED:
            return "Ese fichaje ya está deshecho."
        if _recent(pick.get("undoing_at"), now):
            return "⏳ Ya se está deshaciendo ese fichaje."
        if draft.whose_turn(state) is not None:
            next_round, next_position, _ = draft.pick_number_to_slot(
                draft.current_pick_number(state), state.order
            )
            next_doc = (
                client.collection(_picks_path(season))
                .document(_pick_doc_id(next_round, next_position))
                .get(transaction=transaction)
                .to_dict()
                or {}
            )
            if next_doc.get("status") == PICK_STATUS_RESERVED and _recent(
                next_doc.get("reserved_at"), now
            ):
                return (
                    "⏳ Hay un fichaje entrando ahora mismo. Espera a que termine "
                    "y pide <code>/deshacer</code> otra vez."
                )
        transaction.update(pick_ref, {"undoing_at": now})
        return None

    return store.fs.run_transaction(txn)


def _rewind_state(expected_count: int, player_id: int, doc_id: str) -> bool:
    """Drop the last pick from the state and mark its doc reverted, in one
    transaction, only if it is still pick `expected_count` of `player_id`;
    False when the state moved."""

    def txn(transaction):
        client = store.fs.get_client()
        ref = client.collection(_state_path(config.DRAFT_SEASON)).document(STATE_DOC_ID)
        snapshot = ref.get(transaction=transaction)
        stored = snapshot.to_dict() if snapshot.exists else None
        state = draft.state_from_dict(stored) if stored else draft.new_draft_state()
        if len(state.picks) != expected_count or (
            state.picks and state.picks[-1].player_id != player_id
        ):
            return False
        last = state.picks[-1]
        squads = {m: list(v) for m, v in state.squads.items()}
        squads[last.manager_id] = squads[last.manager_id][:-1]
        spent = dict(state.spent)
        spent[last.manager_id] = spent.get(last.manager_id, 0) - last.price
        rewound = draft.DraftState(
            order=list(state.order),
            budgets=dict(state.budgets),
            picks=list(state.picks[:-1]),
            squads=squads,
            spent=spent,
        )
        # The clock restarts: an undo is an admin action, and the manager
        # should not be charged for however long it took someone to notice.
        transaction.set(
            ref, {**draft.state_to_dict(rewound), "turn_started_at": time.time()}
        )
        pick_ref = client.collection(_picks_path(config.DRAFT_SEASON)).document(doc_id)
        transaction.update(
            pick_ref, {"status": PICK_STATUS_REVERTED, "undoing_at": None}
        )
        return True

    return store.fs.run_transaction(txn)


def undo_last_pick(telegram_user_id: str, expected_pick: Optional[int] = None) -> dict:
    """Revert the most recent pick. Restricted to `config.DRAFT_ADMIN_TELEGRAM_ID`.

    Without `expected_pick` nothing moves: the answer is a `confirm` naming
    the last pick and its number, for the bot to offer as a button. With it,
    only that pick is undone, so a repeated tap or a redelivered update can
    never undo the one before. Each Biwenger step is recorded on the pick doc
    (`released`, `refunded`) as it lands, so a retry after a half-failed undo
    finishes it instead of releasing twice.
    """
    closed = _reject_if_closed()
    if closed is not None:
        return closed
    admin_id = config.DRAFT_ADMIN_TELEGRAM_ID
    if not admin_id or str(telegram_user_id) != str(admin_id):
        return {
            "status": "rejected",
            "message": "Solo el admin del draft puede deshacer un fichaje.",
        }

    state = load_state()
    if not state.picks:
        return {"status": "rejected", "message": "No hay ningún fichaje que deshacer."}

    count = len(state.picks)
    last_pick = state.picks[-1]
    doc_id = _pick_doc_id(last_pick.round, last_pick.position)
    pick_doc = store.fs.get_document(_picks_path(config.DRAFT_SEASON), doc_id) or {}
    manager_name = escape(
        LEAGUE_MEMBERS.get(last_pick.manager_id, str(last_pick.manager_id))
    )
    player_name = escape(str(pick_doc.get("player_name") or last_pick.player_id))

    if expected_pick is None:
        return {
            "status": "confirm",
            "pick_number": count,
            "message": (
                f"↩️ ¿Deshacer el fichaje {count}: <b>{manager_name}</b> → "
                f"{player_name} ({_eur(last_pick.price)})?"
            ),
        }
    if int(expected_pick) != count:
        return {
            "status": "rejected",
            "message": (
                f"Ese botón era para el fichaje {expected_pick} y el último es el "
                f"{count}. No deshago nada; pide <code>/deshacer</code> otra vez."
            ),
        }

    refusal = _claim_undo(count, doc_id)
    if refusal is not None:
        return {"status": "rejected", "message": refusal}
    pick_doc = store.fs.get_document(_picks_path(config.DRAFT_SEASON), doc_id) or {}

    if pick_doc.get("applied_to_biwenger"):
        # Two calls instead of `revertOffer`: Biwenger hands out no id for an
        # admin transfer, so the release and the refund are driven separately.
        # The release goes first — a player left unowned is obvious on the
        # board, whereas a refund without a release would silently pay twice.
        path = _picks_path(config.DRAFT_SEASON)
        try:
            if not pick_doc.get("released"):
                _with_session(
                    lambda client: client.release_player(player_id=last_pick.player_id)
                )
                store.fs.set_document(path, doc_id, {"released": True}, merge=True)
            if not pick_doc.get("refunded"):
                _with_session(
                    lambda client: client.apply_bonus(
                        amounts={
                            m: (last_pick.price if m == last_pick.manager_id else 0)
                            for m in LEAGUE_MEMBERS
                        },
                        reason=f"Draft: deshecho el fichaje de {player_name}",
                    )
                )
                store.fs.set_document(path, doc_id, {"refunded": True}, merge=True)
        except Exception:
            logger.exception(
                "Failed to revert the Biwenger transfer for a draft undo.",
                extra={"pick": doc_id},
            )
            store.fs.set_document(path, doc_id, {"undoing_at": None}, merge=True)
            return {
                "status": "rejected",
                "message": (
                    f"Biwenger no terminó de deshacer el fichaje de {manager_name}. "
                    "Pide <code>/deshacer</code> otra vez: sigue donde se quedó, "
                    "sin repetir lo que ya entró."
                ),
            }

    if not _rewind_state(count, last_pick.player_id, doc_id):
        # Unreachable while the claim holds new reservations off; kept so a
        # moved state is never rewound blind.
        logger.error(
            "Undo found the state moved under its claim.", extra={"pick": doc_id}
        )
        return {
            "status": "rejected",
            "message": "El draft ha cambiado mientras tanto; avisa al admin.",
        }

    return {
        "status": "reverted",
        "message": (
            f"↩️ Fichaje de <b>{manager_name}</b> ({player_name}) deshecho. "
            f"Le toca de nuevo a {mention(last_pick.manager_id)}."
        ),
    }


def export_picks() -> dict:
    """Every applied pick, in draft order — for the season's audit trail."""
    docs = store.fs.query(_picks_path(config.DRAFT_SEASON), order_by="global_pick")
    picks = [
        {
            "round": d.get("round"),
            "position": d.get("position"),
            "global_pick": d.get("global_pick"),
            "manager_id": d.get("manager_id"),
            "manager_name": d.get("manager_name"),
            "player_id": d.get("player_id"),
            "player_name": d.get("player_name"),
            "player_team": d.get("player_team"),
            "price": d.get("price"),
            "status": d.get("status"),
            "waited_seconds": d.get("waited_seconds"),
        }
        for d in docs
        if d.get("status") == PICK_STATUS_APPLIED
    ]
    if not picks:
        return {
            "message": "Todavía no hay fichajes confirmados en el draft.",
            "messages": [],
            "picks": [],
        }

    state = load_state()
    by_manager: dict = {}
    for p in picks:
        by_manager.setdefault(p["manager_id"], []).append(p)

    # One message per manager: 15 picks x 7 managers overflows Telegram's
    # 4096-char limit as a single block, and a squad is what the reader wants
    # to see whole anyway.
    messages = []
    for manager_id in state.order:
        squad = by_manager.get(manager_id)
        if not squad:
            continue
        spent = sum(p["price"] or 0 for p in squad)
        left = state.budgets.get(manager_id, 0) - spent
        waits = [p["waited_seconds"] for p in squad if p.get("waited_seconds")]
        # Median, not mean: a draft spans nights, and one turn that landed at
        # 3am would otherwise decide the whole ranking.
        pace = (
            f" · ⏱️ {_format_wait(sorted(waits)[len(waits) // 2])} de mediana"
            if waits
            else ""
        )
        lines = [
            f"<b>{squad[0]['manager_name']}</b> — {len(squad)} jugadores · "
            f"{_eur(spent)} gastados · {_eur(left)} libres{pace}"
        ]
        lines += [
            f"{p['global_pick']:>3}. {p['player_name']} "
            f"({p['player_team']}) {_eur(p['price'] or 0)}"
            for p in squad
        ]
        messages.append("\n".join(lines))

    return {
        "message": f"🏁 <b>Draft {config.DRAFT_SEASON}</b> — {len(picks)} fichajes",
        "messages": messages,
        "picks": picks,
    }
