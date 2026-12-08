"""Persistent reply keyboard for the Chuck Norris bot.

Same pattern as `biwenger_tools/bot/menu.py`: a list of
`(category, label)` pairs drives both the keyboard layout and the
label → action router consumed by the webhook handler.
"""

from core.sdk.telegram import build_reply_keyboard

# Main-menu actions. Order matters — the keyboard rows mirror this.
# Categories without an emoji button (version, help) stay accessible
# via slash commands.
MAIN_MENU_ACTIONS = [
    ("random", "🎲 Random"),
    ("science", "🧪 Science"),
    ("food", "🍔 Food"),
    ("animal", "🐶 Animal"),
    ("dev", "💻 Dev"),
]

# Reverse map for the webhook handler: `"🎲 Random"` → `"random"`. The old
# paw-print label stays mapped: a keyboard pinned before the change sends it.
LABEL_TO_CATEGORY = {label: key for key, label in MAIN_MENU_ACTIONS}
LABEL_TO_CATEGORY["🐾 Animal"] = "animal"


# Random on its own row, in blue: it is what most taps want; the four
# categories share the two rows under it.
KEYBOARD_ROWS = [["🎲 Random"], ["🧪 Science", "🍔 Food"], ["🐶 Animal", "💻 Dev"]]
PLACEHOLDER = "Pick a fact…"


def main_menu_reply_keyboard() -> dict:
    """Persistent reply keyboard: Random first and highlighted, then the
    categories two per row."""
    return build_reply_keyboard(
        KEYBOARD_ROWS, styles={"🎲 Random": "primary"}, placeholder=PLACEHOLDER
    )
