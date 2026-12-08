"""Who is allowed to pick: the `/soy` roll-call and its Telegram bindings."""

from html import escape
from typing import Optional

from core.utils import get_logger
from packages.biwenger_tools.api import config
from packages.biwenger_tools.api.logic import draft
from packages.biwenger_tools.api.logic.player_matching import normalize_name
from packages.biwenger_tools.constants import LEAGUE_MEMBERS

from . import state, store
from .store import _managers_path

logger = get_logger(__name__)


def _resolve_manager_name(name: str) -> Optional[int]:
    """Resolve free-text `name` to a manager id among `draft.DEFAULT_ORDER`.

    Exact match or unambiguous prefix, accent/case-insensitive. A name that
    only matches a `LEAGUE_MEMBERS` spectator (not in the draft order) never
    resolves.
    """
    norm = normalize_name(name)
    if not norm:
        return None
    matches = [
        manager_id
        for manager_id in draft.DEFAULT_ORDER
        if normalize_name(LEAGUE_MEMBERS.get(manager_id, "")).startswith(norm)
    ]
    return matches[0] if len(matches) == 1 else None


def names_by_telegram_id() -> dict[int, str]:
    """`{telegram_user_id: manager_name}` from this season's `/soy` registry."""
    out = {}
    for doc_id, data in store.fs.list_documents(_managers_path(config.DRAFT_SEASON)):
        try:
            out[int(data.get("telegram_user_id") or doc_id)] = data["manager_name"]
        except (KeyError, TypeError, ValueError):
            continue
    return out


def list_draft_managers() -> dict:
    """Every manager in the draft order, with who has claimed each one.

    Backs the `/soy` picker: typing the name by hand is the error-prone path
    when seven people register at once.
    """
    claimed = {
        int(data["manager_id"]): data.get("telegram_user_id", "")
        for _, data in store.fs.list_documents(_managers_path(config.DRAFT_SEASON))
        if data.get("manager_id") is not None
    }
    managers = [
        {
            "manager_id": mid,
            "name": LEAGUE_MEMBERS.get(mid, str(mid)),
            "claimed_by": claimed.get(mid, ""),
        }
        for mid in state.load_state().order
    ]
    free = [m["name"] for m in managers if not m["claimed_by"]]
    message = (
        "👤 <b>¿Quién eres?</b> Pulsa tu nombre."
        if free
        else "👥 Todos los managers están ya registrados."
    )
    return {"managers": managers, "message": message}


def register_manager(
    telegram_user_id: str, name: str = "", manager_id: Optional[int] = None
) -> dict:
    """Bind a Telegram user id to a draft manager, by id or by name.

    A manager another account already holds is refused: only the admin frees
    it, with `release_manager`, and then its owner claims it. Typed
    `/soy <nombre>` may move your own binding to a free manager (a manager
    correcting a mistake shouldn't need an admin); a picker tap may not, since
    its buttons are bound to nobody. Re-claiming your own manager from the
    picker answers with nothing, so a repeated tap adds no message.
    """
    via_picker = manager_id is not None
    if manager_id is not None:
        manager_id = (
            int(manager_id) if int(manager_id) in state.load_state().order else None
        )
    else:
        manager_id = _resolve_manager_name(name)

    if manager_id is None:
        return {
            "ok": False,
            "manager_id": None,
            "manager_name": "",
            "message": (
                f"No encuentro a «{escape(name)}» entre los managers del draft. "
                "Escribe <code>/soy</code> a secas y elige de la lista."
            ),
        }
    manager_name = LEAGUE_MEMBERS[manager_id]
    mine = _get_registered_manager(telegram_user_id)
    if mine and int(mine.get("manager_id") or 0) == manager_id:
        return {
            "ok": True,
            "manager_id": manager_id,
            "manager_name": manager_name,
            "message": "" if via_picker else f"Ya eres <b>{manager_name}</b>.",
        }
    if via_picker and mine:
        current = mine.get("manager_name", "?")
        return {
            "ok": False,
            "manager_id": int(mine["manager_id"]),
            "manager_name": current,
            "message": (
                f"Ya estás registrado como <b>{current}</b>. Para cambiar, "
                f"escribe <code>/soy {manager_name}</code>."
            ),
        }
    if _holders(manager_id, exclude=telegram_user_id):
        return {
            "ok": False,
            "manager_id": manager_id,
            "manager_name": manager_name,
            "message": (
                f"⛔ <b>{manager_name}</b> ya lo tiene otra cuenta. Si es un error, "
                "el admin puede liberarlo con "
                f"<code>/liberar {manager_name}</code>."
            ),
        }
    store.fs.set_document(
        _managers_path(config.DRAFT_SEASON),
        str(telegram_user_id),
        {
            "telegram_user_id": str(telegram_user_id),
            "manager_id": manager_id,
            "manager_name": manager_name,
        },
    )
    return {
        "ok": True,
        "manager_id": manager_id,
        "manager_name": manager_name,
        "message": f"✅ Registrado como <b>{manager_name}</b>.",
    }


def _holders(manager_id: int, exclude: str = "") -> list[str]:
    """Telegram ids bound to `manager_id`, other than `exclude`."""
    return [
        str(data.get("telegram_user_id") or doc_id)
        for doc_id, data in store.fs.list_documents(_managers_path(config.DRAFT_SEASON))
        if int(data.get("manager_id") or 0) == manager_id
        and str(data.get("telegram_user_id") or doc_id) != str(exclude)
    ]


def release_manager(telegram_user_id: str, name: str) -> dict:
    """Admin only: unbind every account from the manager named `name`, so its
    real owner can claim it with `/soy`."""
    admin_id = config.DRAFT_ADMIN_TELEGRAM_ID
    if not admin_id or str(telegram_user_id) != str(admin_id):
        return {"ok": False, "message": "Solo el admin del draft puede liberar."}
    manager_id = _resolve_manager_name(name)
    if manager_id is None:
        return {
            "ok": False,
            "message": f"No encuentro a «{escape(name)}» entre los managers.",
        }
    holders = _holders(manager_id)
    for holder in holders:
        store.fs.delete_document(_managers_path(config.DRAFT_SEASON), holder)
    manager_name = LEAGUE_MEMBERS[manager_id]
    return {
        "ok": True,
        "released": len(holders),
        "message": (
            f"🔓 <b>{manager_name}</b> liberado. Su dueño ya puede escribir "
            f"<code>/soy {manager_name}</code>."
            if holders
            else f"<b>{manager_name}</b> no estaba vinculado a nadie."
        ),
    }


def telegram_id_of(manager_id: int) -> Optional[str]:
    """The Telegram user bound to `manager_id` by `/soy`, if any."""
    for _, data in store.fs.list_documents(_managers_path(config.DRAFT_SEASON)):
        if int(data.get("manager_id") or 0) == manager_id:
            return str(data.get("telegram_user_id") or "") or None
    return None


def _get_registered_manager(telegram_user_id: str) -> Optional[dict]:
    return store.fs.get_document(
        _managers_path(config.DRAFT_SEASON), str(telegram_user_id)
    )
