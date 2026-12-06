"""What the quarter-hour kick-off tick checks besides the lineup.

Each check gates itself on the time and returns `{}` on every tick it has
nothing to do, without a login: the late-digest alarm, the clause proposal
before a freeze, the evening's bid review, and the warning that a round would
start with the balance negative. One failing never costs the
others or the lineup.
"""

from datetime import datetime

from core.sdk.telegram import send_telegram_message
from core.utils import get_logger
from packages.biwenger_tools.api.logic import (
    bid_recheck,
    clause_offence,
    digest_runs,
    kickoff_cash,
)
from packages.biwenger_tools.api.logic.orchestration import require_telegram

logger = get_logger(__name__)


def _notify(text: str) -> None:
    telegram = require_telegram()
    if telegram is None:
        return
    token, chat_id = telegram
    send_telegram_message(bot_token=token, chat_id=chat_id, text=text)


def run(round_data: dict, now: datetime) -> dict:
    """Run every check; only those that did something appear in the result."""
    checks = (
        ("digest_overdue", lambda: digest_runs.check_overdue(now, notify=_notify)),
        ("clause_proposal", lambda: clause_offence.run(round_data, now)),
        ("bid_recheck", lambda: bid_recheck.run(round_data, now)),
        ("kickoff_cash", lambda: kickoff_cash.run(round_data, now)),
    )
    out: dict = {}
    for name, check in checks:
        try:
            result = check()
        except Exception as exc:
            logger.exception("Tick check failed.", extra={"check": name})
            result = {"error": str(exc)}
        if result:
            out[name] = result
    return out
