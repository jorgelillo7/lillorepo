"""Admin routes: login panel, logout, and on-demand scraper trigger."""

import hmac

import google.auth.exceptions
import requests as http_requests
from flask import (
    Blueprint,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask.typing import ResponseReturnValue

from core.sdk.gcp import trigger_cloud_run_job
from core.utils import get_logger
from core.web.csrf import verify_csrf_token
from core.web.ratelimit import RateLimiter, client_ip
from packages.biwenger_tools.web import config
from packages.biwenger_tools.web.routes.season import invalidate_competiciones_cache

bp = Blueprint("admin", __name__)
logger = get_logger(__name__)

# A password form on the open internet gets brute-forced eventually;
# a per-IP sliding window blunts it (per instance — good enough here).
_LOGIN_LIMITER = RateLimiter(10, 900)


def _trigger_scraper_job() -> tuple[bool, str]:
    """Trigger the scraper Cloud Run Job. Returns (success, message)."""
    project, region = config.GCP_PROJECT_ID, config.CLOUD_RUN_REGION
    if not (project and region and config.CLOUD_RUN_JOB_NAME):
        return False, "Falta configurar el proyecto, la región o el job de Cloud Run."
    try:
        execution_name = trigger_cloud_run_job(
            project, region, config.CLOUD_RUN_JOB_NAME
        )
        return True, f"Job lanzado correctamente (ejecución: {execution_name})."
    except (
        google.auth.exceptions.GoogleAuthError,
        http_requests.RequestException,
    ) as exc:
        logger.error("Failed to trigger scraper job.", extra={"error": str(exc)})
        return False, f"Error al lanzar el job: {exc}"


def _password_matches(given: str) -> bool:
    """Constant-time check. An unconfigured password matches nothing."""
    expected = config.ADMIN_PASSWORD
    if not expected:
        return False
    # Bytes, not str: `compare_digest` raises on a non-ASCII str.
    return hmac.compare_digest(given.encode(), expected.encode())


@bp.route("/admin", methods=["GET", "POST"])
def admin() -> ResponseReturnValue:
    """Admin panel: login form or scraper-trigger dashboard."""
    if "admin_logged_in" in session:
        log_url = (
            f"https://console.cloud.google.com/run/jobs/details/"
            f"{config.CLOUD_RUN_REGION}/{config.CLOUD_RUN_JOB_NAME}"
            f"/logs?project={config.GCP_PROJECT_ID}"
        )
        return render_template(
            "admin_panel.html",
            active_page="admin",
            log_url=log_url,
            gcp_project=config.GCP_PROJECT_ID,
            cloud_run_region=config.CLOUD_RUN_REGION,
            job_name=config.CLOUD_RUN_JOB_NAME,
        )

    if request.method == "POST":
        if not verify_csrf_token():
            logger.warning(
                "CSRF token mismatch on /admin login.",
                extra={"remote_addr": request.remote_addr},
            )
            flash("Sesión expirada. Vuelve a intentarlo.", "error")
            return redirect(url_for("admin.admin"))
        if not _LOGIN_LIMITER.allow(client_ip()):
            logger.warning("Admin login rate-limited.", extra={"ip": client_ip()})
            flash("Demasiados intentos — espera unos minutos.", "error")
            return redirect(url_for("admin.admin"))
        if _password_matches(request.form.get("password") or ""):
            session["admin_logged_in"] = True
            return redirect(url_for("admin.admin"))
        flash("Contraseña incorrecta. Inténtalo de nuevo.", "error")

    return render_template("admin_login.html", active_page="admin")


@bp.route("/admin/run-scraper", methods=["POST"])
def run_scraper() -> ResponseReturnValue:
    """Trigger the scraper Cloud Run Job on demand."""
    if "admin_logged_in" not in session:
        flash("Acceso denegado.", "error")
        return redirect(url_for("admin.admin"))

    if not verify_csrf_token():
        logger.warning(
            "CSRF token mismatch on /admin/run-scraper.",
            extra={"remote_addr": request.remote_addr},
        )
        flash("Sesión expirada. Recarga la página y vuelve a intentarlo.", "error")
        return redirect(url_for("admin.admin"))

    success, message = _trigger_scraper_job()
    flash(message, "success" if success else "error")
    return redirect(url_for("admin.admin"))


@bp.route("/admin/refresh-competiciones", methods=["POST"])
def refresh_competiciones() -> ResponseReturnValue:
    """Drop the cached competitions read so the next visit re-reads the sheets.

    The cache is five minutes, which is short enough for the league and long
    enough to be maddening for whoever just typed a score and wants to see it.
    """
    if "admin_logged_in" not in session:
        flash("Acceso denegado.", "error")
        return redirect(url_for("admin.admin"))

    if not verify_csrf_token():
        logger.warning(
            "CSRF token mismatch on /admin/refresh-competiciones.",
            extra={"remote_addr": request.remote_addr},
        )
        flash("Sesión expirada. Recarga la página y vuelve a intentarlo.", "error")
        return redirect(url_for("admin.admin"))

    invalidate_competiciones_cache()
    flash(
        "Caché de competiciones vaciada. Recarga la página para ver los cambios.",
        "success",
    )
    return redirect(url_for("admin.admin"))


@bp.route("/logout")
def logout() -> ResponseReturnValue:
    """Log out the admin user."""
    session.pop("admin_logged_in", None)
    flash("Has cerrado la sesión correctamente.", "info")
    return redirect(url_for("main.home"))
