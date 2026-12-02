"""Biwenger web application."""

import os
import re

from flask import Flask, g, render_template, request, session

from core.web.compress import compress_responses
from core.web.csrf import get_csrf_token
from core.web.headers import add_security_headers, harden_session_cookie, style_hashes
from core.web.logs import use_json_logging
from core.web.static import version_static_urls
from packages.biwenger_tools.web import config, formats, services
from packages.biwenger_tools.web.routes.admin import bp as admin_bp
from packages.biwenger_tools.web.routes.main import bp as main_bp
from packages.biwenger_tools.web.routes.season import bp as season_bp
from packages.biwenger_tools.web.sanitize import safe_html

_SEASON_RE = re.compile(r"^\d{2}-\d{2}$")

template_dir = os.path.join(os.path.dirname(__file__), "templates")
# What the pages may load, and nothing else (docs/gcp.md, CSP). Inline <script>
# and <style> run only with this request's nonce; the offline page, a static
# file, is allowed by the hash of its styles.
CSP = {
    "default-src": ["'self'"],
    "script-src": ["'self'", "'nonce-{nonce}'"],
    "style-src": [
        "'self'",
        "'nonce-{nonce}'",
        *style_hashes(
            os.path.join(os.path.dirname(__file__), "static", "offline.html")
        ),
    ],
    "font-src": ["'self'"],
    "img-src": ["'self'", "data:", "https://storage.googleapis.com"],
    "frame-src": ["https://www.youtube.com", "https://www.youtube-nocookie.com"],
    "connect-src": ["'self'"],
    "manifest-src": ["'self'"],
    "worker-src": ["'self'"],
    "object-src": ["'none'"],
    "base-uri": ["'self'"],
    "form-action": ["'self'"],
    "frame-ancestors": ["'none'"],
}

app = Flask(__name__, template_folder=template_dir)
compress_responses(app)  # first registered, so it runs last
use_json_logging(app)
add_security_headers(app, csp=CSP)
version_static_urls(app)
app.config["SECRET_KEY"] = config.SECRET_KEY
# Session cookie hardening. SESSION_COOKIE_SECURE defaults to True so HTTPS
# is enforced in Cloud Run; local dev over plain HTTP can set
# SESSION_COOKIE_SECURE=false in .env.
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("SESSION_COOKIE_SECURE", "true").lower() != "false",
)
harden_session_cookie(app)

services.init_services()

# Register the sanitize filter so templates can do `{{ msg.contenido | safe_html }}`
# instead of the unsafe `| safe`.
app.jinja_env.filters["safe_html"] = safe_html
app.jinja_env.filters["fecha_corta"] = formats.fecha_corta
app.jinja_env.filters["fecha_hora"] = formats.fecha_hora
app.jinja_env.filters["fecha_iso"] = formats.fecha_iso

app.register_blueprint(main_bp)
app.register_blueprint(season_bp)
app.register_blueprint(admin_bp)


@app.context_processor
def inject_globals() -> dict:
    """Inject common variables into all templates automatically."""
    return {
        "season": g.get("season", config.TEMPORADA_ACTUAL),
        "temporada_actual": config.TEMPORADA_ACTUAL,
        "temporadas_disponibles": config.TEMPORADAS_DISPONIBLES,
        "git_commit": config.GIT_COMMIT,
        "deploy_time": config.DEPLOY_TIME,
        "csrf_token": get_csrf_token,
    }


@app.errorhandler(404)
def not_found(_error: Exception) -> tuple[str, int]:
    """The site's own page for an address that leads nowhere."""
    return render_template("not_found.html", active_page=""), 404


@app.before_request
def manage_season() -> None:
    """Persist and propagate the active season across requests."""
    if request.endpoint == "static" or request.path.endswith(".ico"):
        return

    if "current_season" not in session:
        session["current_season"] = config.TEMPORADA_ACTUAL

    season_from_url = request.view_args.get("season") if request.view_args else None
    if season_from_url and _SEASON_RE.match(season_from_url):
        session["current_season"] = season_from_url

    g.season = session["current_season"]


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    # Loopback only: the Werkzeug debugger executes code for whoever reaches it.
    app.run(debug=True, host="127.0.0.1", port=port)
