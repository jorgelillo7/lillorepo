"""Shared setup for endpoints that talk to JP + Biwenger.

- `build_context()` — full setup: JP health probe, JP index,
  Biwenger session, players map.
- `build_biwenger_session()` — Biwenger only, for handlers that
  don't need JP.
- `require_telegram()` — `(token, chat_id)` if configured, else None.
- `send_image_or_text_fallback()` — sendPhoto with a text fallback so a
  single Telegram refusal in a multi-photo flow doesn't kill the rest.
"""

import time
from dataclasses import dataclass
from datetime import datetime
from html import escape
from typing import Optional, Tuple

from core.constants import MADRID_TZ
from core.sdk.telegram import (
    TelegramDeliveryError,
    send_telegram_message,
    send_telegram_photo_or_raise,
)
from core.utils import get_logger
from packages.biwenger_tools.api import config
from packages.biwenger_tools.api.logic.custom_prediction import (
    ProjectionScale,
    global_scale,
)
from packages.biwenger_tools.api.logic.player_matching import build_jp_index
from packages.biwenger_tools.api.logic.round_fixtures import (
    OpenRounds,
    number,
    read_open,
)
from packages.biwenger_tools.api.logic.rows import build_oraculo_index
from packages.biwenger_tools.sdk.biwenger import BiwengerClient
from packages.biwenger_tools.sdk.jp import check_api_health, fetch_all_players
from packages.biwenger_tools.sdk.oraculo import (
    fetch_fantasy_points,
    fetch_picks,
    fetch_predictions,
    fetch_round_predictions,
    in_sofascore,
    round_name,
    with_missing_from,
    with_points_from,
)

logger = get_logger(__name__)


@dataclass
class OrchestratorContext:
    """Bundle of collaborators every endpoint needs.

    `biwenger_players` is the cf-base player database keyed by id —
    callers must read prices and positions from here (the per-league
    `owner.price` is unreliable for server-side caps).

    `oraculo_index` is `{}` and `oraculo_ok` is False whenever the second
    opinion could not be read — level 3 of the Oráculo design's fallback.
    Every reader must already treat an empty index as "no opinion on
    anybody" rather than an error.

    `oraculo_scale` is the JP/Oráculo percentile map, derived once from the
    whole `biwenger_players` population (see
    `custom_prediction.global_scale`) rather than per table — every reader
    passes it through unchanged so the same player blends to the same
    number regardless of which table shows him.

    `rounds` is the round the next lineup lands on and the round Jornada
    Perfecta's numbers are for, from Biwenger (`round_fixtures.read_open`);
    `None` when the calendar could not be read. `oraculo_index` is Oráculo for
    Jornada Perfecta's round, so the blend compares the same game.
    `oraculo_target_index` is Oráculo for the target round when that is a
    different one, else `None`; only the lineup reads it
    (`round_fixtures.annotate`).
    """

    biwenger: BiwengerClient
    biwenger_players: dict
    jp_index: dict
    oraculo_index: dict | None = None
    oraculo_ok: bool = False
    oraculo_scale: ProjectionScale | None = None
    rounds: OpenRounds | None = None
    oraculo_target_index: dict | None = None


def _read_oraculo(
    biwenger_players: dict, jp_index: dict, rounds: OpenRounds | None = None
) -> Tuple[dict, ProjectionScale | None, bool]:
    """The Oráculo index and the global scale, or empty ones. With `rounds`
    the index is over the matchday Jornada Perfecta projects, read from that
    matchday's page; without it, or when that read fails, over each player's
    next fixture from the round-less page.

    Never raises: an unreachable or wrong second opinion must degrade the
    whole context to JP alone rather than break `build_context` — the SLO
    already demands that a second provider never blocks the digest. The
    scale is derived from the same read and shares its fallback: there is no
    state where the index survives a failure but the scale does not, or the
    reverse.

    The catch is deliberately broad. Oráculo is read out of a page we do not
    control, so the likely failure is a shape change surfacing as `KeyError`
    or `TypeError`, not the `OraculoError` the SDK raises for the network.
    A narrow catch would take the 07:15 digest down for a provider we chose
    to treat as optional.
    """
    try:
        picks_result = fetch_picks()
        picks = picks_result.get("picks") or {}
        # Every row is kept: the page carries each player's next fixture, and
        # filtering to the matchday's dates dropped whole clubs whenever theirs
        # was an advanced or postponed game.
        predictions = _jp_round_rows(rounds, picks_result) or _points_for(
            fetch_predictions(), picks_result
        )
        _log_points_coverage(predictions)
        lists = {
            name: [entry.get("slug") for entry in entries or []]
            for name, entries in picks.items()
        }
        shortlist_entries = [
            entry for entries in picks.values() for entry in entries or []
        ]
        oraculo_index = build_oraculo_index(
            predictions, lists=lists, shortlist_entries=shortlist_entries
        )
        scale = global_scale(biwenger_players, jp_index, oraculo_index)
        if scale is None:
            logger.warning(
                "Oráculo blend off for this request: too few players with points."
            )
        return oraculo_index, scale, True
    except Exception:
        logger.warning("Oráculo read failed — falling back to JP alone.", exc_info=True)
        return {}, None, False


def _jp_round_rows(rounds: OpenRounds | None, picks_result: dict) -> list | None:
    """Oráculo's rows for the matchday Jornada Perfecta is on, or `None` when
    that matchday is unknown or its read fails."""
    matchday = number((rounds.jp or {}).get("name")) if rounds else None
    if matchday is None:
        return None
    try:
        return _round_rows(matchday, picks_result)
    except Exception:
        logger.warning(
            "Oráculo matchday page not read; using each player's next fixture.",
            extra={"matchday": matchday},
            exc_info=True,
        )
        return None


def _round_rows(matchday: int, picks_result: dict) -> list:
    """One matchday's rows with points in one scale: the matchday's page,
    completed from the round-less page with the players it lacks. A row takes
    points only for a fixture of this matchday, so a player whose next game
    is in another one keeps his row and has none. Raises when the matchday's
    page cannot be read."""
    season = picks_result.get("season")
    page = with_missing_from(
        fetch_round_predictions(season, matchday), _next_fixture_rows()
    )
    if config.ORACULO_POINTS == "all":
        try:
            everyone = fetch_fantasy_points(round_name(matchday), season)
            return with_points_from(page, everyone)
        except Exception:
            logger.warning(
                "Oráculo all-player points not read; using its lists.",
                extra={"matchday": matchday},
                exc_info=True,
            )
    return in_sofascore(page, picks_result.get("picks") or {})


def _next_fixture_rows() -> list:
    """The round-less page's rows, or none when it cannot be read: it only
    completes a matchday's page."""
    try:
        return fetch_predictions()
    except Exception:
        logger.warning("Oráculo round-less page not read.", exc_info=True)
        return []


def _read_target_oraculo(rounds: OpenRounds | None) -> dict | None:
    """The Oráculo index for the target round when Jornada Perfecta is on
    another one, else `None`. Never raises."""
    if rounds is None or not rounds.split:
        return None
    matchday = number(rounds.target.get("name"))
    if matchday is None:
        return None
    try:
        return build_oraculo_index(_round_rows(matchday, fetch_picks()))
    except Exception:
        logger.warning(
            "Oráculo not read for the target round.",
            extra={"matchday": matchday},
            exc_info=True,
        )
        return None


def _points_for(page: list, picks_result: dict) -> list:
    """The page's rows with points in one scale, for the same fixture only.

    The page's own points are Diario AS and never used. With
    `ORACULO_POINTS=all` every row takes Oráculo's all-player number; when
    that read fails, or with `lists`, only the listed players keep points, in
    SofaScore.
    """
    picks = picks_result.get("picks") or {}
    if config.ORACULO_POINTS == "all":
        try:
            everyone = fetch_fantasy_points(
                picks_result.get("round"), picks_result.get("season")
            )
            return with_points_from(page, everyone)
        except Exception:
            logger.warning(
                "Oráculo all-player points not read; using its lists.",
                exc_info=True,
            )
    return in_sofascore(page, picks)


def _log_points_coverage(predictions: list) -> None:
    """Say how many of Oráculo's players carry points, loudly when they are
    too few for the blend to run on a full table."""
    with_points = sum(
        1 for row in predictions if row.get("predictedPoints") is not None
    )
    share = with_points / len(predictions) if predictions else 0.0
    log = logger.warning if share < config.ORACULO_MIN_COVERAGE else logger.info
    log(
        "Oráculo points coverage.",
        extra={
            "players": len(predictions),
            "with_points": with_points,
            "share": round(share, 3),
            "floor": config.ORACULO_MIN_COVERAGE,
        },
    )


def build_context() -> OrchestratorContext:
    """JP health + JP players + JP index + Biwenger session + players map
    + Oráculo (best-effort — see `_read_oraculo`)."""
    check_api_health(
        config.JP_AUTH_TOKEN,
        competition=config.JP_COMPETITION,
        score_type=config.JP_SCORE_TYPE,
    )
    jp_players = fetch_all_players(
        config.JP_AUTH_TOKEN,
        competition=config.JP_COMPETITION,
        score_type=config.JP_SCORE_TYPE,
    )

    biwenger = build_biwenger_session()
    biwenger_players = biwenger.get_all_players_data_map(config.ALL_PLAYERS_DATA_URL)

    # The full roster (not just the players a given endpoint renders) is
    # required to detect a loose match claimed by 2+ Biwenger players.
    jp_index = build_jp_index(
        jp_players,
        biwenger_names=[
            p.get("name") for p in biwenger_players.values() if p.get("name")
        ],
    )
    rounds = read_open(biwenger.get_round, jp_players, datetime.now(MADRID_TZ))
    oraculo_index, oraculo_scale, oraculo_ok = _read_oraculo(
        biwenger_players, jp_index, rounds
    )
    return OrchestratorContext(
        biwenger=biwenger,
        biwenger_players=biwenger_players,
        jp_index=jp_index,
        oraculo_index=oraculo_index,
        oraculo_ok=oraculo_ok,
        oraculo_scale=oraculo_scale,
        rounds=rounds,
        oraculo_target_index=_read_target_oraculo(rounds) if oraculo_ok else None,
    )


def build_biwenger_session() -> BiwengerClient:
    """Biwenger session only — for handlers that don't need JP / player map."""
    return BiwengerClient(
        config.BIWENGER_EMAIL,
        config.BIWENGER_PASSWORD,
        config.LOGIN_URL,
        config.ACCOUNT_URL,
        config.LEAGUE_ID,
    )


def require_telegram() -> Optional[Tuple[str, str]]:
    """Return `(bot_token, chat_id)` if both are configured, else None."""
    if not (config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CHAT_ID):
        logger.warning("Telegram credentials missing — skipping send.")
        return None
    return config.TELEGRAM_BOT_TOKEN, config.TELEGRAM_CHAT_ID


def send_image_or_text_fallback(
    token: str, chat_id: str, image: bytes, caption: str
) -> bool:
    """sendPhoto + a small pause to stay under Telegram's send-rate cap.

    Returns True on success. On photo failure (Telegram refusal, network
    blip), sends a short text fallback instead and returns False. Multi-
    photo flows (`/digests/daily`, `/teams` ALL-managers) MUST use this
    instead of `send_telegram_photo_or_raise` — a single broken photo
    would otherwise skip every later step (digest auto-bid, remaining
    manager squads, mercado).
    """
    try:
        send_telegram_photo_or_raise(token, chat_id, image, caption)
        time.sleep(0.5)
        return True
    except TelegramDeliveryError as exc:
        logger.error(
            "Photo delivery failed, sending text fallback.",
            extra={"caption": caption, "error": str(exc)},
        )
        send_telegram_message(
            bot_token=token,
            chat_id=chat_id,
            text=(
                f"⚠️ <b>{escape(caption)}</b> — la foto no salió "
                "(Telegram rechazó el envío). Continúo con el resto."
            ),
        )
        return False
