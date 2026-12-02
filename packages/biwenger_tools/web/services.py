"""Google API service initialization for the web app.

Only the Sheets client lives here now — Drive retired with the
Firestore migration. The Sheets API still needs an explicit SA key for
the trofeos / Liga H2H reads (the user shared those
sheets with the SA, not with the Cloud Run compute identity).
"""

from core.sdk.gcp import get_google_service
from core.utils import get_logger
from packages.biwenger_tools.web import config

logger = get_logger(__name__)

sheets_service = None
# True once init_services built a real client, so a worker thread may build
# its own (tests and fixtures set `sheets_service` to a stand-in instead).
_live = False


def init_services() -> None:
    """Initialize the Sheets service as a module-level global."""
    global sheets_service, _live

    try:
        sheets_service = get_google_service("sheets", "v4", config.SCOPES)
        _live = True
    except Exception as e:
        logger.critical(
            "Failed to initialize Sheets service.",
            extra={"error": str(e)},
            exc_info=True,
        )


def sheets_client():
    """A Sheets client one thread may use on its own.

    googleapiclient's transport is not thread-safe, so each parallel read gets
    a client of its own. Without a live client (tests, fixtures) the shared
    stand-in is returned.
    """
    if not _live:
        return sheets_service
    return get_google_service("sheets", "v4", config.SCOPES)
