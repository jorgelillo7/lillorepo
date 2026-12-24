import os
import sys

from dotenv import load_dotenv

from core.utils import load_json_secret

# Pulls vars from a local .env when present (used for local dev).
# Under `bazel run` the process starts inside the runfiles tree, where the
# gitignored .env cannot be: the bare search finds nothing and the module
# silently falls back to whatever the shell exports. BUILD_WORKSPACE_DIRECTORY
# is set by `bazel run` only, so this is a no-op on Cloud Run.
load_dotenv()
_WORKSPACE = os.getenv("BUILD_WORKSPACE_DIRECTORY")
if _WORKSPACE:
    load_dotenv(os.path.join(_WORKSPACE, "packages", "be_water", "web", ".env"))

# --- Firestore ---
# be_water deploys to its own GCP project; core.sdk.firestore honours this.
os.environ.setdefault("FIRESTORE_PROJECT", "be-water-app")

# --- Application secrets ---
# Prod: FLASK_WEB_CONFIG_JSON bound from Secret Manager (be-water-app).
# Local dev: SECRET_KEY env var (via .env) or the dev default below.
_FLASK_CFG = load_json_secret("FLASK_WEB_CONFIG_JSON")

# Refuse to start without a SECRET_KEY in production (session cookie signing).
SECRET_KEY = _FLASK_CFG.get("secret_key") or os.getenv("SECRET_KEY")
if not SECRET_KEY:
    if "pytest" in sys.modules:
        SECRET_KEY = "pytest-secret-key-not-for-prod"
    elif os.getenv("K_SERVICE"):  # only enforce on Cloud Run
        raise RuntimeError(
            "SECRET_KEY env var is required; refusing to start with a default."
        )
    else:
        SECRET_KEY = "dev-only-secret-key"

# --- Photos + Gemini OCR ---
PHOTOS_BUCKET = os.getenv("PHOTOS_BUCKET", "be-water-photos")
GEMINI_API_KEY = _FLASK_CFG.get("gemini_api_key") or os.getenv("GEMINI_API_KEY") or ""
# Optional second key, used only when the first one's free allowance is spent.
# The tier belongs to the key's *project*: this one lives in a project with a
# billing account attached, the default one does not. Empty means "never spend"
# — the calls simply fail on quota as they did before.
GEMINI_API_KEY_PAID = (
    _FLASK_CFG.get("gemini_api_key_paid") or os.getenv("GEMINI_API_KEY_PAID") or ""
)
# Pinned deliberately — see `core/sdk/gemini.DEFAULT_MODEL`. Changing it needs
# no deploy:
#   gcloud run services update be-water --update-env-vars GEMINI_MODEL=...
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.6-flash")
# Nano Banana 2. Measured against the paid key: the 2.5 flash image model it
# replaces answered 503 "experiencing high demand" through every retry, while
# this one returned first time.
GEMINI_IMAGE_MODEL = os.getenv("GEMINI_IMAGE_MODEL", "gemini-3.1-flash-image")

# Paid calls a day, across the whole service, once the free allowance is spent.
# Counted in Firestore (`repository.claim_paid_call`), so the limit holds across
# instances and restarts. Image generation costs far more per call than the
# label reader, hence the separate, smaller number.
PAID_IMAGE_DAILY_CAP = int(os.getenv("BEWATER_PAID_IMAGE_DAILY_CAP", "20"))
PAID_OCR_DAILY_CAP = int(os.getenv("BEWATER_PAID_OCR_DAILY_CAP", "100"))

# --- Google Sign-In (admin + future public login) ---
# Empty until the OAuth client exists (runbook in packages/be_water/OPERATIONS.md):
# the button hides and /admin returns 404, so shipping without it is safe.
GOOGLE_CLIENT_ID = (
    _FLASK_CFG.get("google_client_id") or os.getenv("GOOGLE_CLIENT_ID") or ""
)
# Google-verified emails allowed into /admin (comma-separated env).
ADMIN_EMAILS = {
    e.strip().lower()
    for e in os.getenv("BEWATER_ADMIN_EMAILS", "").split(",")
    if e.strip()
}

# --- Telegram (a notice for every saved water) ---
TELEGRAM_BOT_TOKEN = _FLASK_CFG.get("telegram_bot_token", "")
TELEGRAM_CHAT_ID = _FLASK_CFG.get("telegram_chat_id", "")

# --- Deployed version metadata (short SHA, 7 chars) ---
GIT_COMMIT = os.getenv("GIT_COMMIT", "local")
DEPLOY_TIME = os.getenv("DEPLOY_TIME", "")

# --- Canonical base URL for SEO tags (empty until there is a public domain) ---
BASE_URL = os.getenv("BASE_URL", "")
