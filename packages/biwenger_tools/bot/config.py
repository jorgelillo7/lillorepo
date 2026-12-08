import os

from dotenv import load_dotenv

from core.utils import load_json_secret

load_dotenv()


# Production: TELEGRAM_BOT_CONFIG_JSON (keys: bot_token, chat_id, webhook_secret)
# Local dev: TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID / TELEGRAM_WEBHOOK_SECRET fallback.
_TELEGRAM_CFG = load_json_secret("TELEGRAM_BOT_CONFIG_JSON")

TELEGRAM_BOT_TOKEN = (
    _TELEGRAM_CFG.get("bot_token") or os.getenv("TELEGRAM_BOT_TOKEN") or ""
).strip()
TELEGRAM_CHAT_ID = (
    _TELEGRAM_CFG.get("chat_id") or os.getenv("TELEGRAM_CHAT_ID") or ""
).strip()
TELEGRAM_WEBHOOK_SECRET = (
    _TELEGRAM_CFG.get("webhook_secret") or os.getenv("TELEGRAM_WEBHOOK_SECRET") or ""
).strip()

# The owner's Telegram user id. TELEGRAM_CHAT_ID is a group of the owner and
# the bot, so the chat alone does not say who wrote: every admin message, tap
# and photo there must also come from this user. Empty falls back to the chat.
OWNER_TELEGRAM_ID = (
    _TELEGRAM_CFG.get("draft_admin_telegram_id") or os.getenv("OWNER_TELEGRAM_ID") or ""
).strip()

# Supergroup where the annual draft runs. Distinct from TELEGRAM_CHAT_ID: that
# one is the owner's chat and reaches every admin command, while this
# group only ever routes the draft commands. Empty disables the group entirely.
TELEGRAM_DRAFT_CHAT_ID = (
    _TELEGRAM_CFG.get("draft_chat_id") or os.getenv("TELEGRAM_DRAFT_CHAT_ID") or ""
).strip()

# Base URL of the biwenger-api Cloud Run service. The bot calls it for every
# command (and uses the same URL as the audience for the ID token).
BIWENGER_API_URL = os.getenv("BIWENGER_API_URL", "")

# Deployed version metadata (set by CI, see deploy.yml). Used by /version.
GIT_COMMIT = os.getenv("GIT_COMMIT", "local")
DEPLOY_TIME = os.getenv("DEPLOY_TIME", "")

# Public web (biwenger-summary). `/mercado` for public members links its
# clausulazo page. Set by CI from the live service URL; empty hides the link.
BIWENGER_WEB_URL = os.getenv("BIWENGER_WEB_URL", "").rstrip("/")
