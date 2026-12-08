"""Keyboard builders for the bot UI.

Two flavours of keyboard are used:

- **Persistent reply keyboard** (`main_menu_reply_keyboard`) — sits
  below the input field, always visible: the daily actions in three rows,
  coloured by kind, and "⚙️ Más". The user taps a button and the label
  text is sent as a regular message; the webhook handler routes it via
  the label → action mapping. This is the primary UX.
- **Inline keyboards** — the "Más" submenu (`more_keyboard`, `m:<key>`),
  the manager picker (`analizar:<id|all>`) and the non-aggression pact
  editor (`pact:<id>`), each dispatched on its callback prefix.
"""

from typing import Iterable

from core.sdk.telegram import build_reply_keyboard

# The daily actions, as the keyboard shows them: one tuple per row.
KEYBOARD_ROWS = [
    [("analizar", "📊 Analizar"), ("mercado", "🛒 Mercado"), ("alinear", "📋 Alinear")],
    [("ofertas", "📥 Ofertas"), ("saldos", "💰 Saldos"), ("pujar", "💸 Pujar")],
    [("mas", "⚙️ Más"), ("emergencia", "🚨 Emergencia")],
]

# Blue for what is read every day, green for the inbox that can bring money,
# red for the one button that spends it irreversibly.
KEYBOARD_STYLES = {
    "analizar": "primary",
    "mercado": "primary",
    "alinear": "primary",
    "ofertas": "success",
    "emergencia": "danger",
}

MAIN_MENU_ACTIONS = [action for row in KEYBOARD_ROWS for action in row]

# Behind "⚙️ Más": what is used now and then. Two per row.
MORE_ACTIONS = [
    ("comparar", "⚖️ Comparar"),
    ("recomendar", "💡 Recomendar"),
    ("top", "🏆 Top 5"),
    ("alinear_dry", "👀 Preview alineación"),
    ("pacto", "🤝 Pacto"),
    ("publico", "👥 Público"),
    ("scrapper", "🧹 Scraper"),
    ("version", "📦 Versión"),
]

MORE_LABELS = dict(MORE_ACTIONS)

# Label → action for typed or tapped labels. The "Más" actions are mapped
# too: a keyboard pinned before they moved still sends their labels.
LABEL_TO_ACTION = {label: key for key, label in MAIN_MENU_ACTIONS + MORE_ACTIONS}

PLACEHOLDER = "¿Qué miramos?"


def main_menu_reply_keyboard() -> dict:
    """The persistent reply keyboard: daily actions in three coloured rows."""
    styles = {
        label: KEYBOARD_STYLES[key]
        for key, label in MAIN_MENU_ACTIONS
        if key in KEYBOARD_STYLES
    }
    rows = [[label for _, label in row] for row in KEYBOARD_ROWS]
    return build_reply_keyboard(rows, styles=styles, placeholder=PLACEHOLDER)


def more_keyboard() -> dict:
    """Inline keyboard behind "⚙️ Más": two actions per row, `m:<key>`."""
    buttons = [
        {"text": label, "callback_data": f"m:{key}"} for key, label in MORE_ACTIONS
    ]
    rows = [buttons[i : i + 2] for i in range(0, len(buttons), 2)]
    return {"inline_keyboard": rows}


def managers_keyboard(managers: Iterable[dict]) -> dict:
    """Inline keyboard with one button per manager + a "TODOS" row.

    Each manager dict needs `id`, `name`, `is_me`. "Mi equipo" sits at
    the top (the api already orders the list that way), then the rivals,
    then the "TODOS" row.
    """
    rows = []
    for m in managers:
        if m.get("is_me"):
            label = f"🛡️ Mi equipo ({m['name']})"
        else:
            label = f"👤 {m['name']}"
        rows.append([{"text": label, "callback_data": f"analizar:{m['id']}"}])
    rows.append([{"text": "🌍 TODOS", "callback_data": "analizar:all"}])
    return {"inline_keyboard": rows}


PACT_ON = "🤝"
PACT_OFF = "⚔️"


def pact_keyboard(managers: Iterable[dict]) -> dict:
    """Inline keyboard for `/pacto`: one toggle per rival manager.

    Each manager dict needs `id`, `name`, `pacted`; `is_me` is skipped —
    there is no pact with yourself, and a button that can only ever be a
    mistake should not be on the screen. 🤝 means protected, ⚔️ fair game;
    tapping flips it.
    """
    rows = [
        [
            {
                "text": f"{PACT_ON if m.get('pacted') else PACT_OFF} {m['name']}",
                "callback_data": f"pact:{m['id']}",
            }
        ]
        for m in managers
        if not m.get("is_me")
    ]
    return {"inline_keyboard": rows}


def public_members_keyboard(
    members: Iterable[int], names: dict | None = None, pending: dict | None = None
) -> dict:
    """`/publico`: a remove button per allowlisted chat, by name when the api
    knows one, and an authorize button per chat that asked without access."""
    names = names or {}
    rows = [
        [
            {
                "text": f"❌ Quitar {names.get(str(m)) or m}",
                "callback_data": f"pub:rm:{m}",
            }
        ]
        for m in members
    ]
    rows += [
        [{"text": f"✅ Autorizar {title}", "callback_data": f"pub:add:{chat}"}]
        for chat, title in (pending or {}).items()
    ]
    return {"inline_keyboard": rows}


def public_managers_keyboard(managers: Iterable[dict]) -> dict:
    """Public `/analizar`: one button per rival the api offers (`id`, `name`)."""
    return {
        "inline_keyboard": [
            [{"text": f"👤 {m['name']}", "callback_data": f"pa:{m['id']}"}]
            for m in managers
        ]
    }


# The public chats' buttons, under the help: inline, because a reply-keyboard
# tap arrives as plain text, which a bot that is not a group admin never sees.
PUBLIC_ACTIONS = [
    [("saldos", "💰 Saldos"), ("movimientos", "📋 Movimientos")],
    [("analizar", "👤 Analizar"), ("top", "🏆 Top 5")],
]


def public_menu_keyboard(web_url: str = "") -> dict:
    """Inline buttons for an allowlisted chat: `pm:<key>` per action, plus a
    link to the web's market page when `web_url` is set."""
    rows = [
        [
            {"text": label, "callback_data": f"pm:{key}", "style": "primary"}
            for key, label in row
        ]
        for row in PUBLIC_ACTIONS
    ]
    if web_url:
        rows.append([{"text": "🔗 Mercado (web)", "url": f"{web_url}/mercado"}])
    return {"inline_keyboard": rows}


# The draft group's reply keyboard: what anyone there taps between picks. It
# works because the bot is an admin there and so reads the tapped label.
DRAFT_KEYBOARD = [
    [("/estado", "📊 Estado"), ("/exportar", "📤 Exportar"), ("/soy", "🙋 Soy")]
]

DRAFT_LABEL_TO_COMMAND = {label: cmd for row in DRAFT_KEYBOARD for cmd, label in row}


def draft_reply_keyboard() -> dict:
    """The draft group's persistent keyboard: estado, exportar, soy."""
    return build_reply_keyboard(
        [[label for _, label in row] for row in DRAFT_KEYBOARD],
        styles={"📊 Estado": "primary"},
        placeholder="/pick nombre",
    )


def draft_estado_keyboard() -> dict:
    """Inline buttons under `/estado`: refresh it in place, or export."""
    return {
        "inline_keyboard": [
            [
                {
                    "text": "📊 Actualizar",
                    "callback_data": "r:estado",
                    "style": "primary",
                },
                {"text": "📤 Exportar", "callback_data": "x:export"},
            ]
        ]
    }


# The same actions as a reply keyboard, for an allowlisted group where the bot
# is an admin and so reads a tapped label. Taps elsewhere arrive unread.
PUBLIC_LABEL_TO_COMMAND = {
    label: f"/{key}" for row in PUBLIC_ACTIONS for key, label in row
}


def public_reply_keyboard() -> dict:
    """The public actions under the input field, blue like the inline ones."""
    labels = [[label for _, label in row] for row in PUBLIC_ACTIONS]
    return build_reply_keyboard(
        labels,
        styles={label: "primary" for row in labels for label in row},
        placeholder="¿Qué miramos?",
    )
