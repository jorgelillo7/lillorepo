"""Reader for Analítica Fantasy's Oráculo — the second opinion beside JP.

Two sources, because neither covers the other's half:

- **`/api/v1/oraculo/{league}`** takes the scoring system as a query parameter
  resolved server-side and answers with the eight recommendation lists, the
  matchday and a `generatedAt`. It is the only route that can be *asked* for
  Biwenger scoring, and it echoes back what it served — which this module
  verifies rather than trusts.
- **`/biwenger/predicciones`** is a page, not an endpoint: its numbers live in
  the Next.js RSC flight payload embedded in the HTML. It covers the whole
  squad, which the API's highlights do not — but always in **Diario AS**
  points, never SofaScore: the site fixes that page's provider to
  `biwenger-diario-as`, and nothing in the request changes it. Map of every
  route: `docs/external/analitica-fantasy-api.yaml`.

The scoring system is the trap this module exists to avoid. The same player
reads 7.38 under LaLiga Fantasy and 3.60 under Biwenger, so a source read
through the wrong one looks healthy while halving every projection.

Nothing here decides anything. A failure raises `OraculoError`, never an empty
list: "no opinion on anybody" and "the read broke" call for opposite responses
and must not look alike.
"""

import json
import math
import re
import time
from typing import Iterable, Optional

import requests

from core.utils import get_logger

logger = get_logger(__name__)

LA_LIGA = 140
SISTEMA_BIWENGER = "biwenger-sofascore"

_API_HOST = "https://server.analiticafantasy.com"
PREDICTIONS_URL = "https://www.analiticafantasy.com/biwenger/predicciones"
_ROUND_PREDICTIONS_URL = (
    PREDICTIONS_URL + "/la-liga/temporada-{season}/jornada-{number}"
)
CALENDAR_URL = "https://www.analiticafantasy.com/la-liga/calendario-predictor"

# Identifies itself on purpose. The site keeps the ability to see, rate-limit
# or block this reader, which is what separates reading from hiding — and there
# is nothing to imitate in any case: the endpoint asks for no headers at all.
USER_AGENT = (
    "lillorepo-biwenger-tools/1.0 "
    "(personal non-commercial fantasy helper; jorge.lillo9@gmail.com)"
)
_HEADERS = {"accept": "application/json", "user-agent": USER_AGENT}

# The model retrains hourly, so a shorter cache buys nothing and spends
# someone else's bandwidth. Per-process, like `jp._CACHE`: losing it on a cold
# start costs one extra read.
CACHE_TTL_SECONDS = 3600
_CACHE: dict = {}

_TIMEOUT = 30

# `self.__next_f.push([1, "<chunk>"])` — the page's data, one JSON string per
# chunk, concatenated in order. The fragile half of this module, isolated so a
# framework change breaks one test instead of the service.
_FLIGHT = re.compile(r'self\.__next_f\.push\(\[1,\s*("(?:[^"\\]|\\.)*")\]\)')


class OraculoError(Exception):
    """The read failed, or served something other than what was asked for."""


def picks_url(league_id: int = LA_LIGA) -> str:
    return f"{_API_HOST}/api/v1/oraculo/{league_id}"


def _get(url: str, params: Optional[dict] = None) -> requests.Response:
    try:
        response = requests.get(url, params=params, headers=_HEADERS, timeout=_TIMEOUT)
        response.raise_for_status()
        return response
    except requests.RequestException as exc:
        raise OraculoError(f"Oráculo read failed: {url}") from exc


def _cached(key: str, produce):
    hit = _CACHE.get(key)
    if hit and time.monotonic() - hit[0] < CACHE_TTL_SECONDS:
        return hit[1]
    value = produce()
    _CACHE[key] = (time.monotonic(), value)
    return value


def fetch_picks(league_id: int = LA_LIGA, sistema: str = SISTEMA_BIWENGER) -> dict:
    """The eight recommendation lists, the matchday and when it was generated.

    Raises if the echoed `sistema` is not the one asked for. That check is the
    reason to prefer this route at all: it is the only one that can be asked,
    and an unverified answer would be worth less than no answer.
    """

    def produce() -> dict:
        body = _get(picks_url(league_id), {"sistema": sistema}).json()
        data = (body or {}).get("data") or {}
        served = data.get("sistema")
        if served != sistema:
            raise OraculoError(
                f"Oráculo served sistema={served!r}, asked for {sistema!r}"
            )
        logger.info(
            "Oráculo picks read.",
            extra={
                "matchday": data.get("matchday"),
                "sistema": served,
                "model": data.get("modelTag"),
            },
        )
        return {
            "matchday": data.get("matchday"),
            "round": data.get("round"),
            "season": data.get("season"),
            "generated_at": data.get("generatedAt"),
            "model_tag": data.get("modelTag"),
            "picks": data.get("picks") or {},
            "fixtures": data.get("fixtures") or [],
        }

    return _cached(f"picks:{league_id}:{sistema}", produce)


def lists_for(picks_result: dict, player_id: int) -> list[str]:
    """Which recommendation lists a player appears in, in a stable order."""
    picks = picks_result.get("picks") or {}
    return sorted(
        name
        for name, entries in picks.items()
        if any(entry.get("playerId") == player_id for entry in entries or [])
    )


def matchday_dates(picks_result: dict) -> set[str]:
    """The `YYYY-MM-DD` dates this matchday's fixtures are played on.

    The page route carries two matchdays at once; these are what separate them.
    """
    return {
        fixture["fixtureDate"][:10]
        for fixture in picks_result.get("fixtures") or []
        if fixture.get("fixtureDate")
    }


def _flight_payload(html: str) -> str:
    chunks = _FLIGHT.findall(html or "")
    if not chunks:
        raise OraculoError(
            "No RSC flight payload in the predictions page — the site's "
            "rendering changed, or something other than the page was served"
        )
    return "".join(json.loads(chunk) for chunk in chunks)


def _objects(payload: str, key: str) -> list[dict]:
    """Every JSON object in `payload` that opens with `key`.

    Brace-matched rather than parsed: the flight payload is a stream of
    fragments, not one document, so there is nothing to hand to `json.loads`.
    """
    found: list[dict] = []
    for match in re.finditer(r'\{"' + re.escape(key) + r'":', payload):
        start, depth = match.start(), 0
        for index in range(start, len(payload)):
            if payload[index] == "{":
                depth += 1
            elif payload[index] == "}":
                depth -= 1
                if depth == 0:
                    try:
                        found.append(json.loads(payload[start : index + 1]))
                    except json.JSONDecodeError:
                        pass
                    break
    return found


def fetch_predictions() -> list[dict]:
    """Every player row the predictions page carries, both matchdays.

    A row with `predictedPoints == 0` is kept: the site shows `Esperado 0.00`
    for a player it expects not to play, and that is an answer. Dropping it
    would be indistinguishable from Oráculo not carrying him at all.
    """

    def produce() -> list[dict]:
        html = _get(PREDICTIONS_URL).text
        rows = {
            row["playerId"]: row
            for row in _objects(_flight_payload(html), "playerId")
            if row.get("playerId") is not None
        }
        if not rows:
            raise OraculoError("Predictions page carried no player rows")
        logger.info("Oráculo predictions read.", extra={"rows": len(rows)})
        return list(rows.values())

    return _cached("predictions", produce)


def round_predictions_url(season: int, number: int) -> str:
    return _ROUND_PREDICTIONS_URL.format(season=int(season), number=int(number))


def round_name(number: int) -> str:
    """The name the routes know matchday `number` by."""
    return f"Regular Season - {int(number)}"


def fetch_round_predictions(season: Optional[int], number: Optional[int]) -> list[dict]:
    """The player rows of one matchday's predictions page, one per player.

    The round-less page carries each player's next fixture, whichever
    matchday it belongs to; this one carries a single matchday, for the
    players who had it as their next game when the site last rebuilt it
    (`with_missing_from` completes it). Points are Diario AS, as on the
    round-less page.
    """
    if not season or not number:
        raise OraculoError("Round predictions need the season and the matchday")

    def produce() -> list[dict]:
        html = _get(round_predictions_url(season, number)).text
        rows = {
            row["playerId"]: row
            for row in _objects(_flight_payload(html), "playerId")
            if row.get("playerId") is not None
        }
        if not rows:
            raise OraculoError(f"Predictions page for matchday {number} had no rows")
        logger.info(
            "Oráculo round predictions read.",
            extra={"matchday": number, "rows": len(rows)},
        )
        return list(rows.values())

    return _cached(f"round_predictions:{season}:{number}", produce)


def with_missing_from(
    page_rows: list[dict], next_fixture_rows: Iterable[dict]
) -> list[dict]:
    """`page_rows` (one matchday's page) plus the row of `next_fixture_rows`
    (the round-less page) for every player the matchday's page lacks.

    The matchday's page is rebuilt less often than the round-less one, so a
    club that had not finished its previous game at the last rebuild is
    missing from it. An added row keeps its own fixture: when that is a game
    of another matchday, `with_points_from` gives it no points for this one,
    which is right, because until the site projects this matchday for him the
    all-player route holds a placeholder (chance 50, deflated points).
    """
    listed = {row.get("playerId") for row in page_rows}
    added = [
        row for row in next_fixture_rows or [] if row.get("playerId") not in listed
    ]
    return list(page_rows) + added


def fantasy_points_url() -> str:
    return f"{_API_HOST}/api/v1/predictions/fantasy-points"


def fetch_fantasy_points(
    round_name: Optional[str], season: Optional[int], league_id: int = LA_LIGA
) -> list[dict]:
    """Every player's predicted points for one round, in LaLiga Fantasy scale.

    The only route with a number for every player. Its scale is not
    Biwenger's and no parameter changes that, so it is good for ranking
    players against each other, never for reading as points. `round_name` and
    `season` are the picks route's own (`"Regular Season - 15"`, `2026`);
    without both the route would answer for a round of its choosing, so that
    is an error.
    """
    if not round_name or not season:
        raise OraculoError("Fantasy points need the round and the season")

    def produce() -> list[dict]:
        params = {"leagueId": league_id, "season": season, "round": round_name}
        body = _get(fantasy_points_url(), params).json()
        players = ((body or {}).get("data") or {}).get("players") or []
        if not players:
            raise OraculoError(f"Fantasy points carried no players for {round_name!r}")
        logger.info(
            "Oráculo fantasy points read.",
            extra={"round": round_name, "rows": len(players)},
        )
        return players

    return _cached(f"fantasy_points:{league_id}:{season}:{round_name}", produce)


def with_points_from(page_rows: list[dict], scored: Iterable[dict]) -> list[dict]:
    """The predictions page's rows with `predictedPoints` taken from `scored`
    for the same player and fixture, or `None`.

    One source for every row keeps the points in one scale. A row `scored`
    does not carry keeps its identity and `chance` and loses its points.
    """
    points = {
        (entry.get("playerId"), entry.get("fixtureId")): entry.get("predictedPoints")
        for entry in scored or []
    }
    return [
        {
            **row,
            "predictedPoints": points.get((row.get("playerId"), row.get("fixtureId"))),
        }
        for row in page_rows
    ]


def in_sofascore(page_rows: list[dict], picks: dict) -> list[dict]:
    """The predictions page's rows with their points in SofaScore, or none.

    The page is fixed to Diario AS (`docs/external/analitica-fantasy-api.yaml`)
    and no public route gives SofaScore for every player. A row whose player
    and fixture are on the API's SofaScore lists takes that number; every
    other row keeps its identity and `chance`, which no scoring system
    changes, with `predictedPoints` set to `None` so nothing reads a Diario
    AS number as SofaScore.
    """
    return with_points_from(
        page_rows,
        [entry for entries in (picks or {}).values() for entry in entries or []],
    )


def team_outlook(payload: str) -> list[dict]:
    """Each team's fixtures still to play, from the calendar predictor's flight
    payload: win/draw/loss, the goals each side is expected to score, and the
    clean sheet those imply.

    The page lists a clean-sheet factor only where it stands out, so it is
    derived for every row the way its Poisson model does: the chance the rival
    scores none, `exp(-goals_against)`. Team names are the site's, not
    Biwenger's ("Celta de Vigo", "Atlético de Madrid").
    """
    rows = []
    for entry in _objects(payload, "matchday"):
        fixture = entry.get("matchday")
        if not isinstance(fixture, dict) or fixture.get("isFinal"):
            continue
        if not fixture.get("hasPrediction"):
            continue
        explanation = fixture.get("explanation") or {}
        against = explanation.get("opponentLambda")
        round_name = str(fixture.get("round") or "")
        number = round_name.rsplit(" ", 1)[-1]
        rows.append(
            {
                "team": entry.get("teamName"),
                "opponent": fixture.get("opponentName"),
                "home": bool(fixture.get("isHome")),
                "matchday": int(number) if number.isdigit() else None,
                "kickoff": fixture.get("fixtureDate"),
                "win": fixture.get("winProb"),
                "draw": fixture.get("drawProb"),
                "loss": fixture.get("lossProb"),
                "goals_for": explanation.get("teamLambda"),
                "goals_against": against,
                "clean_sheet": math.exp(-against) if against is not None else None,
            }
        )
    return rows


def fetch_team_outlook() -> list[dict]:
    """`team_outlook` of the live calendar predictor page, cached like the rest."""

    def produce() -> list[dict]:
        rows = team_outlook(_flight_payload(_get(CALENDAR_URL).text))
        if not rows:
            raise OraculoError("Calendar predictor carried no upcoming fixtures")
        logger.info("Oráculo team outlook read.", extra={"rows": len(rows)})
        return rows

    return _cached("team_outlook", produce)


def rows_for_dates(rows: Iterable[dict], dates: set[str]) -> list[dict]:
    """Rows whose fixture falls on one of `dates` — one matchday's worth."""
    return [row for row in rows if (row.get("fixtureDate") or "")[:10] in dates]
