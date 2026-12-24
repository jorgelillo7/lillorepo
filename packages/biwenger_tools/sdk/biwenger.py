"""Biwenger API client."""

import hashlib
import json
import re
import time
from collections import Counter
from typing import Any, Optional, Tuple, Union

import requests

from core.sdk.http import retry_http_request
from core.utils import get_logger

logger = get_logger(__name__)


# How long a bid whose answer was lost gets to show up among the waiting ones.
BID_CHECK_WAIT_S = 2


class BiwengerError(Exception):
    """Biwenger API returned a well-formed but unusable response (bad
    login, missing league…). Transport errors stay requests exceptions."""


# --- Public Biwenger API URLs ---
# Any package can import these constants instead of redefining them.
BIWENGER_API_BASE = "https://biwenger.as.com/api/v2"
BIWENGER_CF_BASE = "https://cf.biwenger.com/api/v2"

LOGIN_URL = f"{BIWENGER_API_BASE}/auth/login"
ACCOUNT_URL = f"{BIWENGER_API_BASE}/account"
MARKET_URL = f"{BIWENGER_API_BASE}/market"
OFFERS_URL = f"{BIWENGER_API_BASE}/offers"
USER_OFFERS_URL = f"{BIWENGER_API_BASE}/user?fields=offers(*,from(*),to(*))"
LINEUP_URL = f"{BIWENGER_API_BASE}/user?fields=*,lineup(date)"
# `type` is what Biwenger calls the formation; asking for `formation` returns
# nothing, which is why the old projection could never log one. Requesting ids
# rather than `players` keeps the response at ~200 B instead of ~9.6 KB — the
# squad read already carries every player's detail, so inlining it again is
# 48x the bytes for data we hold.
USER_LINEUP_URL = (
    f"{BIWENGER_API_BASE}/user?fields=lineup(date,type,captain,playersID,reservesID)"
)
ROUND_URL = f"{BIWENGER_CF_BASE}/rounds/la-liga"
ROUND_LEAGUE_URL = f"{BIWENGER_API_BASE}/rounds/league"
# `score` picks the system `points`/`fitness` come back in; an id the competition
# has no base system for (a league's custom scoring is one) yields 0 points for
# everybody. `price` does not depend on it, so the 3 M captain cap is unaffected.
SOFASCORE_SCORE_ID = 2
ALL_PLAYERS_DATA_URL = (
    f"{BIWENGER_CF_BASE}/competitions/la-liga/data?lang=es&score={SOFASCORE_SCORE_ID}"
)


def league_url(league_id: Union[str, int]) -> str:
    return f"{BIWENGER_API_BASE}/league/{league_id}"


def league_standings_url(league_id: Union[str, int]) -> str:
    return f"{league_url(league_id)}?fields=standings"


def league_board_url(league_id: Union[str, int], type_filter: str = "text") -> str:
    return f"{league_url(league_id)}/board?type={type_filter}"


# Board entry types that move money — what `/saldos` rebuilds from and what the
# scraper archives, since Biwenger purges them at every season change.
MONEY_ENTRY_TYPES = frozenset(
    {
        "transfer",
        "market",
        "adminTransfer",
        "clauseIncrement",
        "bonus",
        "roundFinished",
        "seasonStarted",
        "loan",
        "loanReturn",
    }
)
_ITEM_FIELDS = ("type", "player", "amount", "releaseClause", "reason")
_ITEM_PEOPLE = ("from", "to", "user", "admin")


def _entry_identity(entry: dict):
    """What cannot change after the fact: ids and amounts, never names or icons."""
    content = entry.get("content")
    kind = entry.get("type")
    if kind == "roundFinished":
        return {
            "round": ((content or {}).get("round") or {}).get("id"),
            "scoreID": (content or {}).get("scoreID"),
        }
    if kind == "seasonStarted":
        return {"season": ((content or {}).get("season") or {}).get("id")}
    items = []
    for item in content if isinstance(content, list) else []:
        fields = {k: item.get(k) for k in _ITEM_FIELDS if k in item}
        if isinstance(fields.get("player"), dict):
            fields["player"] = fields["player"].get("id")
        for who in _ITEM_PEOPLE:
            if isinstance(item.get(who), dict):
                fields[who] = item[who].get("id")
        items.append(fields)
    return sorted(items, key=lambda f: json.dumps(f, sort_keys=True))


def board_entry_key(entry: dict) -> str:
    """Stable id for a board entry, which Biwenger does not give one.

    Built from type, date and `_entry_identity`, so a team renaming itself, an
    icon's cache buster or an article's comment count never changes it.
    """
    raw = json.dumps(
        [entry.get("type"), entry.get("date"), _entry_identity(entry)], sort_keys=True
    )
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


# Biwenger folds moves made moments apart into one board entry and moves its
# date to the latest, so an entry read mid-burst comes back later with more
# items and a new date. Seen at 97 s; this bounds how far apart they can be.
BOARD_FOLD_WINDOW_SECONDS = 15 * 60


def superseded_by(entry: dict, later: dict) -> bool:
    """True when `later` is `entry` after Biwenger folded more moves into it:
    same type, dated after it within `BOARD_FOLD_WINDOW_SECONDS`, and holding
    every one of its moves."""
    elapsed = later.get("date", 0) - entry.get("date", 0)
    if entry.get("type") != later.get("type"):
        return False
    if not 0 < elapsed <= BOARD_FOLD_WINDOW_SECONDS:
        return False
    moves, later_moves = _entry_identity(entry), _entry_identity(later)
    if not (isinstance(moves, list) and isinstance(later_moves, list)):
        return False
    remaining = Counter(json.dumps(m, sort_keys=True) for m in later_moves)
    remaining.subtract(json.dumps(m, sort_keys=True) for m in moves)
    return all(n >= 0 for n in remaining.values())


def league_board_all_url(league_id: Union[str, int]) -> str:
    """Board feed of every entry type, newest first — every movement of money.

    Carries `fields=*` so the paginator's `&limit=` has a query to join. Not
    `lang`: the board answers any parameter it does not filter on with a 400,
    "Invalid filter parameters".
    """
    return f"{league_url(league_id)}/board?fields=*"


# The app version Biwenger's API expects in `X-Version`. An older one gets
# 400 "Old version"; `_required_version` reads the current one from that answer.
APP_VERSION = "632"


def _required_version(response) -> str | None:
    """The version Biwenger asks for when it rejects ours, or None."""
    if response.status_code != 400:
        return None
    try:
        body = response.json()
    except ValueError:
        return None
    if body.get("message") != "Old version":
        return None
    match = re.search(r"cb=(\d+)", body.get("userMessage") or "")
    return match.group(1) if match else None


def clausulazos_url(league_id: Union[str, int]) -> str:
    return f"{league_url(league_id)}/board?type=transfer&fields=*,content(*,player(*))"


def admin_transfers_url(league_id: Union[str, int]) -> str:
    """Board feed of admin-made transfers — the draft's own movements.

    A different `type` from `clausulazos_url`: an admin transfer is not a
    clause, and does not appear in the `transfer` feed at all.
    """
    return (
        f"{league_url(league_id)}/board"
        "?type=adminTransfer&fields=*,content(*,player(*))"
    )


def league_transfer_url(league_id: Union[str, int]) -> str:
    return f"{league_url(league_id)}/transfer"


def league_bonus_url(league_id: Union[str, int]) -> str:
    return f"{league_url(league_id)}/bonus"


def manager_squad_url(manager_id: Union[str, int]) -> str:
    return f"{BIWENGER_API_BASE}/user/{manager_id}?fields=players(id,owner(*))"


def league_round_report_url(league_id: Union[str, int], mode: str = "total") -> str:
    """Per-user "Jornadas ganadas" + "Posición media"."""
    return f"{league_url(league_id)}/report/rounds?mode={mode}"


def league_round_points_report_url(
    league_id: Union[str, int], mode: str = "total"
) -> str:
    """Per-user "Puntos" + "Mejor jornada" + "Peor jornada"."""
    return f"{league_url(league_id)}/report/roundPoints?mode={mode}"


def fetch_round(round_id: Optional[int] = None) -> dict:
    """`BiwengerClient.get_round` without a client: the round read needs no
    login, so a caller that only wants the fixtures does not pay for one."""
    url = ROUND_URL if round_id is None else f"{ROUND_URL}/{int(round_id)}"
    response = retry_http_request(
        lambda: requests.get(
            url,
            params={"lang": "es"},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=30,
        ),
        label="biwenger round fetch",
    )
    data = (response.json() or {}).get("data") or {}
    logger.info(
        "Round fetched.",
        extra={
            "round_id": data.get("id"),
            "status": data.get("status"),
            "games": len(data.get("games") or []),
        },
    )
    return data


class BiwengerClient:
    """
    Client for the Biwenger API.
    All configuration (URLs, credentials) is injected at construction time.
    """

    DEFAULT_PAGE_LIMIT = 200

    def __init__(
        self,
        email: str,
        password: str,
        login_url: str,
        account_url: str,
        league_id: Union[str, int],
    ) -> None:
        self.session = requests.Session()
        self.email = email
        self.password = password
        self.login_url = login_url
        self.account_url = account_url
        self.league_id = str(league_id)
        self.user_id: int = self._authenticate()

    def _authenticate(self) -> int:
        """Logs in, configures the session headers, and returns the user's id
        in this league. Raises `BiwengerError` when the league has none."""
        logger.info("Authenticating with Biwenger...")
        login_headers = {
            "Accept": "application/json, text/plain, */*",
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/138.0.0.0 Safari/537.36"
            ),
            "X-Lang": "es",
            "X-Version": APP_VERSION,
        }
        login_payload = {"email": self.email, "password": self.password}

        login_response = self.session.post(
            self.login_url, data=login_payload, headers=login_headers, timeout=30
        )
        login_response.raise_for_status()
        token = login_response.json().get("token")
        if not token:
            raise BiwengerError("Login failed: no token received.")
        logger.info("Session token obtained.")

        self.session.headers.update(login_headers)
        self.session.headers.update({"Authorization": f"Bearer {token}"})

        logger.info("Fetching account data...")
        account_response = self.session.get(self.account_url, timeout=30)
        newer = _required_version(account_response)
        if newer:
            # Biwenger rejects an outdated app with 400 "Old version" and names
            # the current one; take it and retry once rather than lose the run.
            logger.warning(
                "Biwenger asked for a newer app version; retrying with it.",
                extra={"sent": self.session.headers.get("X-Version"), "now": newer},
            )
            self.session.headers.update({"X-Version": newer})
            account_response = self.session.get(self.account_url, timeout=30)
        account_response.raise_for_status()
        account_data = account_response.json()

        leagues = (account_data.get("data") or {}).get("leagues", [])
        user_id = next(
            (
                league.get("user", {}).get("id")
                for league in leagues
                if str(league.get("id")) == self.league_id
            ),
            None,
        )
        if not user_id:
            raise BiwengerError(f"Could not find user ID for league {self.league_id}.")
        logger.info(
            "User ID obtained.",
            extra={"user_id": user_id, "league_id": self.league_id},
        )

        self.session.headers.update(
            {"X-League": self.league_id, "X-User": str(user_id)}
        )
        logger.info("Biwenger session ready.")
        return int(user_id)

    def get_account_state(
        self,
        squad: Optional[list] = None,
        all_players: Optional[dict] = None,
    ) -> dict:
        """Returns the user's current cash balance and max bid for the league.

        Biwenger's `/account` endpoint exposes `balance` (cash) per league but
        NOT `maxBid` — the "Puja máxima" the mobile app shows is computed
        client-side as:

            puja_maxima = cash + 0.25 * sum(player.price for player in squad)

        If a future league setting changes the 25% factor, the drift surfaces
        in `/recomendar`'s `Saldo` header.

        Pass `squad` (list from `get_manager_squad`) and `all_players`
        (dict from `get_all_players_data_map`) to compute max_bid. Without
        them, max_bid is 0 (only cash is returned).
        """
        response = self.session.get(self.account_url, timeout=30)
        response.raise_for_status()
        leagues = (response.json().get("data") or {}).get("leagues", [])
        for league in leagues:
            if str(league.get("id")) != self.league_id:
                continue
            user = league.get("user", {}) or {}
            cash = int(user.get("balance") or 0)
            max_bid = 0
            if squad is not None and all_players is not None:
                squad_value = sum(
                    int(all_players.get(p.get("id"), {}).get("price") or 0)
                    for p in squad
                )
                max_bid = cash + squad_value // 4  # 25% factor
            return {"cash": cash, "max_bid": max_bid}
        return {"cash": 0, "max_bid": 0}

    def get_league_users(
        self, league_users_url: str, excluded_ids: frozenset[int]
    ) -> dict:
        """Returns a mapping of user ID → name for the league.

        `excluded_ids` drops accounts that do not compete, so squad
        iteration, manager pickers and clausulazo candidates never see them.
        Pass an empty set to get everyone — what the scraper needs, since
        board-message author resolution and participación must still count
        non-playing accounts.

        Required rather than defaulted on purpose: which accounts sit out is
        a property of a league, not of Biwenger, and a default here would let
        a new caller silently include them.
        """
        logger.info("Fetching league users...")
        response = self.session.get(league_users_url, timeout=30)
        response.raise_for_status()
        standings = (response.json().get("data") or {}).get("standings", [])
        if not standings:
            return {}
        user_map = {
            int(user["id"]): user["name"]
            for user in standings
            if user.get("id") and int(user["id"]) not in excluded_ids
        }
        logger.info("User map built.", extra={"count": len(user_map)})
        return user_map

    def get_standings_full(self, league_standings_url: str) -> list:
        """Returns the full standings list ordered by final position.

        Each entry is a dict with at least 'position', 'name', and 'points'.
        """
        response = self.session.get(league_standings_url, timeout=30)
        response.raise_for_status()
        standings = (response.json().get("data") or {}).get("standings", [])
        logger.info("Standings fetched.", extra={"count": len(standings)})
        return standings

    def get_report_rows(self, report_url: str) -> list[dict]:
        """Fetch a Biwenger `report/*` endpoint and parse `columns + rows`
        into a list of dicts keyed by column name.

        Biwenger report responses share the shape:
            {"data": {"columns": [{"name": ...}, ...],
                       "rows": [[...], ...]}}

        Row order matches column order. The first column ("Usuario") is
        a user object (`{id, name, icon}`); the rest are scalars whose
        types depend on the report. We keep the raw column names so the
        caller can pull by the same label that the UI uses.
        """
        response = self.session.get(report_url, timeout=30)
        response.raise_for_status()
        payload = response.json().get("data", {}) or {}
        columns = payload.get("columns", []) or []
        rows = payload.get("rows", []) or []
        col_names = [c.get("name", "") for c in columns]
        parsed = [
            {col_names[i]: row[i] for i in range(min(len(col_names), len(row)))}
            for row in rows
        ]
        logger.info(
            "Report rows fetched.",
            extra={"url": report_url, "count": len(parsed)},
        )
        return parsed

    def get_board_messages(self, board_messages_url: str) -> dict:
        """Returns a single page of board messages."""
        response = self.session.get(board_messages_url, timeout=30)
        response.raise_for_status()
        return response.json()

    def get_all_board_messages(
        self,
        base_url: str,
        limit: int = DEFAULT_PAGE_LIMIT,
        until_type: Optional[str] = None,
    ) -> list:
        """Paginates board messages from `base_url` until exhausted.

        `base_url` already contains the query string up to (but not including)
        `limit`/`offset`, e.g. ".../board?type=text".
        Returns a flat list of message entries.

        `until_type` stops after the page holding an entry of that type: the
        board pages newest first, so a season read ends at `seasonStarted`
        instead of walking every past season.
        """
        all_messages: list = []
        offset = 0
        while True:
            url = f"{base_url}&limit={limit}&offset={offset}"
            data = self.get_board_messages(url)
            messages = data.get("data", [])
            logger.info(
                "Board page fetched.", extra={"offset": offset, "count": len(messages)}
            )
            if not messages:
                break
            all_messages.extend(messages)
            offset += limit
            if len(messages) < limit:
                break
            if until_type and any(m.get("type") == until_type for m in messages):
                break
        logger.info("All board messages fetched.", extra={"total": len(all_messages)})
        return all_messages

    @staticmethod
    def _fetch_competition_data(url: str) -> dict:
        """Return the `data` block of the public competition payload.

        The endpoint sometimes answers with a JSONP wrapper instead of plain
        JSON, hence the fallback unwrap.
        """
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/138.0.0.0 Safari/537.36"
            )
        }
        response = requests.get(url, headers=headers, timeout=30)
        response.raise_for_status()
        try:
            data = response.json()
        except json.JSONDecodeError:
            match = re.search(r"^\s*jsonp_\d+\((.*)\)\s*$", response.text, re.DOTALL)
            if match is None:
                raise ValueError(
                    f"Competition payload from {url} is neither JSON nor JSONP: "
                    f"{response.text[:80]!r}"
                ) from None
            data = json.loads(match.group(1))
        return data.get("data", {}) or {}

    @staticmethod
    def _build_teams_map(data: dict) -> dict:
        teams = data.get("teams", {})
        entries = teams.values() if isinstance(teams, dict) else teams
        teams_map = {
            int(t["id"]): t.get("name", "")
            for t in entries
            if isinstance(t, dict) and t.get("id") is not None
        }
        logger.info("Team map built.", extra={"count": len(teams_map)})
        return teams_map

    @staticmethod
    def _build_players_map(data: dict) -> dict:
        players_dict = data.get("players", {})
        players_map = {
            player_info["id"]: player_info for _, player_info in players_dict.items()
        }
        played = [
            p
            for p in players_map.values()
            if (p.get("playedHome") or 0) + (p.get("playedAway") or 0) > 0
        ]
        if played and not any(p.get("points") for p in played):
            logger.warning(
                "Catalogue reports no points for anyone who played; dropping them."
            )
            for p in players_map.values():
                p["points"] = None
        logger.info("Player database built.", extra={"count": len(players_map)})
        return players_map

    def get_all_teams_map(self, all_players_data_url: str) -> dict:
        """Returns `{team_id: team_name}` from the public competition payload.

        Needed to tell apart namesakes: the player database carries only a
        numeric `teamID`, while the market CSV names the team in full.
        """
        return self._build_teams_map(self._fetch_competition_data(all_players_data_url))

    def get_all_players_data_map(self, all_players_data_url: str) -> dict:
        """Downloads the full Biwenger player database."""
        logger.info("Downloading Biwenger player database...")
        return self._build_players_map(
            self._fetch_competition_data(all_players_data_url)
        )

    @classmethod
    def get_competition_maps(cls, all_players_data_url: str) -> Tuple[dict, dict]:
        """Returns `(players_map, teams_map)` from a **single** download.

        Callers that need both would otherwise pull the same ~550-player
        payload twice. The endpoint is public, so this needs no session —
        hence a classmethod, callable without authenticating.
        """
        logger.info("Downloading Biwenger competition data...")
        data = cls._fetch_competition_data(all_players_data_url)
        return cls._build_players_map(data), cls._build_teams_map(data)

    def get_manager_squad(
        self, manager_squad_url_template: str, manager_id: Union[str, int]
    ) -> list:
        """Returns the squad of a specific manager."""
        url = manager_squad_url_template.format(manager_id=manager_id)
        response = self.session.get(url, timeout=30)
        response.raise_for_status()
        return (response.json().get("data") or {}).get("players", [])

    def get_market_players(self, market_url: str) -> list:
        """Returns the players currently on the transfer market."""
        logger.info("Fetching market players...")
        response = self.session.get(market_url, timeout=30)
        response.raise_for_status()
        market_players = (response.json().get("data") or {}).get("sales") or []
        logger.info("Market players fetched.", extra={"count": len(market_players)})
        return market_players

    def place_market_bid(
        self, *, player_id: int, amount: int, offers_url: str = OFFERS_URL
    ) -> dict:
        """POST a market bid on a daily-market (computer-owned) player.

        Body shape:
            {"to": null, "type": "purchase",
             "amount": <eur>, "requestedPlayers": [<player_id>]}

        `to=None` is the differentiator for daily-market players. User
        listings use `to=<seller_user_id>`; those are out of scope for
        auto-bid and should be filtered out by the caller.

        The POST carries no idempotency key, so a 5xx or a network failure
        does not say whether the bid went in: the waiting bids are read, and
        it is sent again, once, only when he is not among them (LP-12) and
        Biwenger did answer: after a timeout the first may still arrive. A 4xx
        (player gone, higher bid in) surfaces immediately so the caller can
        `skip + continue`; a failed read surfaces the original error.

        Returns the `data` dict from Biwenger's response (includes the
        offer `id`, useful for diagnostics).
        """
        payload = {
            "to": None,
            "type": "purchase",
            "amount": int(amount),
            "requestedPlayers": [int(player_id)],
        }
        logger.info(
            "Placing market bid.",
            extra={"player_id": player_id, "amount": amount},
        )
        try:
            data = self._post_offer(offers_url, payload)
        except requests.RequestException as exc:
            if exc.response is not None and exc.response.status_code < 500:
                raise
            logger.warning("Market bid unconfirmed.", extra={"player_id": player_id})
            time.sleep(BID_CHECK_WAIT_S)
            try:
                waiting = self.get_my_pending_bids()
            except requests.RequestException:
                raise exc from None
            asked = payload["requestedPlayers"]
            mine = [b for b in waiting if b.get("requestedPlayers") == asked]
            if mine and mine[0].get("amount") == payload["amount"]:
                data = mine[0]
            elif mine or isinstance(exc, requests.exceptions.ReadTimeout):
                # An older bid of ours, or one that may still be on its way in.
                raise
            else:
                data = self._post_offer(offers_url, payload)
        logger.info(
            "Market bid accepted.",
            extra={
                "player_id": player_id,
                "amount": amount,
                "offer_id": data.get("id"),
                "status": data.get("status"),
            },
        )
        return data

    def _post_offer(self, offers_url: str, payload: dict) -> dict:
        response = self.session.post(offers_url, json=payload, timeout=30)
        response.raise_for_status()
        return response.json().get("data", {}) or {}

    def raise_market_bid(
        self, *, offer_id: int, amount: int, offers_url: str = OFFERS_URL
    ) -> dict:
        """Change the amount of a bid of ours still waiting: PUT
        `{"amount": <eur>}` on its offer, as the app does. The offer keeps
        its id and stays `waiting`; a second POST would open a separate offer
        for the same player. Returns Biwenger's `data`. Raises on 4xx/5xx.
        """
        url = f"{offers_url}/{int(offer_id)}"
        logger.info(
            "Raising market bid.", extra={"offer_id": offer_id, "amount": amount}
        )
        response = self.session.put(url, json={"amount": int(amount)}, timeout=30)
        response.raise_for_status()
        data = (response.json() or {}).get("data") or {}
        logger.info(
            "Market bid raised.",
            extra={"offer_id": data.get("id"), "amount": data.get("amount")},
        )
        return data

    def place_clausulazo(
        self,
        *,
        player_id: int,
        amount: int,
        seller_user_id: int,
        offers_url: str = OFFERS_URL,
    ) -> dict:
        """POST a clausulazo offer (release-clause buyout of another user's player).

        Body shape (reverse-engineered from the live API, undocumented):

            {"to": <seller_user_id>, "type": "clause",
             "amount": <eur>, "requestedPlayers": [<player_id>]}

        ``to`` carries the current owner's user id (the seller); the
        ``fromID`` in Biwenger's response is the authenticated buyer.

        Biwenger validates `amount` server-side. To get a 200 the caller
        must (a) pass `amount >= player.clauseValue` and (b) the player's
        clause must be currently unlocked (Biwenger imposes a clause-lock
        window after a fresh purchase). Errors observed in the wild:

        +-----+---------------------------+----------------------------+
        | http| message                   | when                       |
        +-----+---------------------------+----------------------------+
        | 400 | Invalid amount            | amount outside             |
        |     |                           | [price, clauseValue]       |
        | 403 | Invalid clause: X < Y     | price <= amount <          |
        |     |                           | clauseValue (would be a    |
        |     |                           | regular offer, not a       |
        |     |                           | clausulazo)                |
        | 403 | Clause locked             | amount >= clauseValue but  |
        |     |                           | the player's clause is in  |
        |     |                           | the lock window            |
        | 200 | (data.status=processed)   | amount >= clauseValue,     |
        |     |                           | unlocked, player switches  |
        |     |                           | owner immediately          |
        +-----+---------------------------+----------------------------+

        Returns Biwenger's ``data`` dict on 200 (includes ``id``,
        ``status``, ``created`` and the echoed ``fromID``/``toID``/
        ``amount``/``type``). Raises ``HTTPError`` on any 4xx — the
        caller can inspect ``response.text`` for the human userMessage.
        """
        payload: dict[str, Any] = {
            "to": int(seller_user_id),
            "type": "clause",
            "amount": int(amount),
            "requestedPlayers": [int(player_id)],
        }
        logger.info(
            "Placing clausulazo.",
            extra={
                "player_id": player_id,
                "amount": amount,
                "seller_user_id": seller_user_id,
            },
        )
        # One POST, never retried: a 5xx or a timeout may have paid, and a
        # second one could pay again. `execute_clausulazo` keeps its claim on
        # such an answer and tells the owner to check the app.
        response = self.session.post(offers_url, json=payload, timeout=30)
        response.raise_for_status()
        data = response.json().get("data", {}) or {}
        logger.info(
            "Clausulazo accepted.",
            extra={
                "player_id": player_id,
                "amount": amount,
                "offer_id": data.get("id"),
                "status": data.get("status"),
            },
        )
        return data

    def _post_admin_operation(
        self, url: str, payload: dict, *, begin: str, done: str, extra: dict
    ) -> None:
        """POST a league-admin mutation, deliberately without retries.

        None of these endpoints carries an idempotency key and all answer
        204 with an empty body, so a retry after a lost response would
        apply the mutation twice — a player assigned and charged again, a
        refund paid twice. `raise_for_status` still surfaces hard
        failures; the caller must re-read Biwenger state to confirm the
        effect, because the empty 204 confirms nothing.
        """
        logger.info(begin, extra=extra)
        response = self.session.post(url, json=payload, timeout=30)
        response.raise_for_status()
        logger.info(done, extra=extra)

    def transfer_player(
        self,
        *,
        player_id: int,
        manager_id: int,
        amount: int,
        transfer_url: Optional[str] = None,
    ) -> None:
        """POST an admin transfer: assigns `player_id` to `manager_id` and
        charges `amount` euros, atomically. `manager_id=0` means free
        agency (nobody owns the player afterwards).
        """
        self._post_admin_operation(
            transfer_url or league_transfer_url(self.league_id),
            {
                "to": int(manager_id),
                "amount": int(amount),
                "player": int(player_id),
                "operation": "transfer",
            },
            begin="Transferring player.",
            done="Transfer applied.",
            extra={
                "player_id": player_id,
                "manager_id": manager_id,
                "amount": amount,
            },
        )

    def release_player(
        self,
        *,
        player_id: int,
        transfer_url: Optional[str] = None,
    ) -> None:
        """Send `player_id` back to free agency, moving no money.

        The undo path that does not need an `offer` id: Biwenger exposes no
        identifier for an admin transfer — not in the response (204, empty
        body, no headers) nor in the `adminTransfer` board feed — so
        `revert_transfer` is unusable for transfers we made ourselves. Pair
        this with `apply_bonus` to hand the price back.
        """
        self._post_admin_operation(
            transfer_url or league_transfer_url(self.league_id),
            {
                "to": 0,
                "amount": 0,
                "player": int(player_id),
                "operation": "transfer",
            },
            begin="Releasing player to free agency.",
            done="Player released.",
            extra={"player_id": player_id},
        )

    def revert_transfer(
        self,
        *,
        player_id: int,
        amount: int,
        offer_id: int,
        transfer_url: Optional[str] = None,
    ) -> None:
        """POST an admin transfer revert: returns `player_id` to the pool
        and refunds `amount` euros (the SAME positive amount as the
        original transfer), referencing the original transfer's `offer_id`.
        """
        self._post_admin_operation(
            transfer_url or league_transfer_url(self.league_id),
            {
                "to": 0,
                "amount": int(amount),
                "player": int(player_id),
                "offer": int(offer_id),
                "operation": "revertOffer",
            },
            begin="Reverting transfer.",
            done="Transfer revert applied.",
            extra={"player_id": player_id, "amount": amount, "offer_id": offer_id},
        )

    def apply_bonus(
        self,
        *,
        amounts: dict[int, int],
        reason: str,
        bonus_url: Optional[str] = None,
    ) -> None:
        """POST an admin bonus/penalty: applies a signed euro delta per
        manager. `amounts` must map EVERY league member's user id to a
        delta — 0 for untouched managers — mirroring what the Biwenger
        web UI sends. Sign convention is OPPOSITE `transfer_player`:
        negative deducts, positive credits. `reason` is free text
        rendered publicly on the league board.
        """
        deltas = {int(user_id): int(delta) for user_id, delta in amounts.items()}
        self._post_admin_operation(
            bonus_url or league_bonus_url(self.league_id),
            {"amount": deltas, "reason": reason},
            begin="Applying league bonus.",
            done="League bonus applied.",
            extra={"amounts": deltas, "reason": reason},
        )

    def get_received_offers(self, user_offers_url: str = USER_OFFERS_URL) -> list:
        """Return the user's pending received offers (status="waiting").

        Hits `/api/v2/user?fields=offers(*,from(*),to(*))` — the inbox
        endpoint that the Biwenger app reads. The plain `/offers` returns
        only historical (expired/processed) entries; the inbox lives here.

        Filter applied: `to.id == self.user_id` (offers TO me) and
        `status == "waiting"`. `from` is left to the caller to interpret:

        - ``from is None`` (or ``{}`` with no id) → MERCADO PÚBLICO (Biwenger
          auto-generates these when you put a player on sale).
        - ``from = {"id": X, "name": ...}`` → rival manager X is offering.

        Each entry shape (after `fields=offers(*,from(*),to(*))`):

            {
              id: int,
              type: "purchase",
              amount: int (euros),
              status: "waiting",
              created: unix_ts,
              until:   unix_ts,
              from: {id, name, icon} | null,
              to:   {id, name, icon},
              requestedPlayers: [int],
            }
        """
        response = self.session.get(user_offers_url, timeout=30)
        response.raise_for_status()
        offers = (response.json().get("data") or {}).get("offers") or []
        inbox = [
            o
            for o in offers
            if o.get("status") == "waiting"
            and ((o.get("to") or {}).get("id") == self.user_id)
        ]
        logger.info(
            "Received offers fetched.",
            extra={"total": len(offers), "inbox": len(inbox)},
        )
        return inbox

    def get_current_lineup(self, user_lineup_url: str = USER_LINEUP_URL) -> dict:
        """The lineup currently saved on Biwenger.

        Returns `{"player_ids": set[int], "reserve_ids": [int|None],
        "formation": str|None, "captain_id": int|None}`.

        Use this — NOT `pick_lineup` — to know what is *set*. `pick_lineup`
        computes the OPTIMAL eleven and returns None when none can be formed,
        which then silently flips every player's `is_starter` flag to False.

        `playersID` has one slot per position in the formation and sends
        `null` for an empty one, so a saved lineup with holes yields fewer
        than eleven ids — the caller has to treat that as incomplete rather
        than as a smaller team.
        """
        response = self.session.get(user_lineup_url, timeout=30)
        response.raise_for_status()
        lineup = ((response.json().get("data") or {}).get("lineup")) or {}
        player_ids = {p for p in (lineup.get("playersID") or []) if p}
        captain = lineup.get("captain") or {}
        current = {
            "player_ids": player_ids,
            "reserve_ids": list(lineup.get("reservesID") or []),
            "formation": lineup.get("type"),
            "captain_id": captain.get("id"),
        }
        logger.info(
            "Current lineup fetched.",
            extra={
                "formation": current["formation"],
                "filled_slots": len(player_ids),
                "has_captain": current["captain_id"] is not None,
            },
        )
        return current

    def get_current_lineup_player_ids(
        self, user_lineup_url: str = USER_LINEUP_URL
    ) -> set[int]:
        """Just the starting eleven's ids — what `/ofertas` needs to ask
        "is this player currently a starter"."""
        return self.get_current_lineup(user_lineup_url)["player_ids"]

    def get_round_league(
        self, round_id: Optional[int] = None, round_league_url: str = ROUND_LEAGUE_URL
    ) -> dict:
        """Standings + full settings for a round, one entry per manager.

        Unlike `get_round` (`cf.biwenger.com`, unauthenticated), this is the
        authenticated `biwenger.as.com` host and needs the session. No
        `round_id` asks for the current round.

        `data.league.standings[]` carries `points`, `position`, `teamValue`
        and `lineup` (`type`, `captain`, `players`/`reserves`/`discarded`
        ids) per manager — the only read that says what was actually fielded
        for a round, as opposed to what `get_round`'s fixture list schedules.
        """
        url = (
            round_league_url
            if round_id is None
            else f"{round_league_url}/{int(round_id)}"
        )
        response = self.session.get(url, timeout=30)
        response.raise_for_status()
        return (response.json() or {}).get("data") or {}

    def get_round(self, round_id: Optional[int] = None) -> dict:
        """A LaLiga round as Biwenger sees it: `games[]` with per-match
        `status` and kickoff, the round's own `status`, and `season.rounds[]`
        carrying every round's status for the season.

        No `round_id` asks for the current one.

        This is Biwenger's own answer to two things the platform currently
        infers from Jornada Perfecta: whether a matchday is still open (the
        reglamento's "jornada única" — a round is not final until every match
        in it is played) and what a fixture-less week actually looks like.

        Unauthenticated on purpose: `cf.biwenger.com` sits behind Cloudflare
        and rejects the API session, but answers a plain request carrying a
        browser User-Agent.
        """
        return fetch_round(round_id)

    def get_player_reports(self, slug: str) -> dict:
        """One player's per-match reports, with the raw stats behind them.

        Nested expansions must be **named**: `reports(*)` alone stopped
        returning `match` and `rawStats`, and every report came back as
        `{"home": true}` — which reads downstream as a season of zeros rather
        than as no data, and cost eight rounds of a backfill before anyone
        noticed. See `docs/external/biwenger-api.yaml`.

        Unauthenticated like `get_round`: `cf.biwenger.com` rejects the API
        session and answers a plain request with a browser User-Agent.

        Rate limited hard. A `429` means the window is spent for every
        consumer of this account, the phone app included, so it is surfaced
        rather than retried into a deeper hole.
        """
        fields = "*,reports(*,match(*,round(*)),rawStats(*))"
        url = f"{BIWENGER_CF_BASE}/players/la-liga/{slug}"
        response = requests.get(
            url,
            params={"fields": fields},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=30,
        )
        response.raise_for_status()
        return (response.json() or {}).get("data") or {}

    def decide_offer(
        self, offer_id: int, decision: str, offers_url: str = OFFERS_URL
    ) -> dict:
        """Accept or reject a received offer.

        Reverse-engineered from the live API (undocumented):
            PUT /api/v2/offers/{id}
            Body: {"status": "accepted"|"rejected"}
            Response: {"status": 200, "data": {<echoed offer>, status: ...}}

        After a successful accept the response `data.status` flips to
        "processed" (Biwenger has executed the transaction). After a reject
        it remains "rejected". Caller can inspect the returned dict to
        confirm the outcome and post a Telegram confirmation.

        Raises HTTPError on 4xx/5xx so the caller can surface the error.
        """
        if decision not in ("accepted", "rejected"):
            raise ValueError(
                f"decision must be 'accepted' or 'rejected', got {decision}"
            )
        url = f"{offers_url}/{int(offer_id)}"
        payload = {"status": decision}
        logger.info(
            "Deciding offer.",
            extra={"offer_id": offer_id, "decision": decision},
        )
        response = self.session.put(url, json=payload, timeout=30)
        response.raise_for_status()
        data = (response.json() or {}).get("data") or {}
        logger.info(
            "Offer decision accepted by Biwenger.",
            extra={
                "offer_id": offer_id,
                "requested": decision,
                "final_status": data.get("status"),
            },
        )
        return data

    def list_squad_for_sale(self, percent: int, market_url: str = MARKET_URL) -> None:
        """List every player of the squad at `percent` % of his market value.

        `POST /market {"type": "team", "price": percent}` — the web's "Vender
        plantilla completa". Listing sells nothing: offers arrive and are
        accepted or not through `decide_offer`. Not retried: a mutation's
        failure reaches the caller after one attempt.
        """
        payload: dict[str, str | int] = {"type": "team", "price": int(percent)}
        logger.info("Listing the squad for sale.", extra={"percent": percent})
        response = self.session.post(market_url, json=payload, timeout=30)
        response.raise_for_status()

    def withdraw_all_sales(self, market_url: str = MARKET_URL) -> None:
        """Take every listed player off the market (`{"type": "remove"}`)."""
        logger.info("Withdrawing every sale.")
        response = self.session.post(market_url, json={"type": "remove"}, timeout=30)
        response.raise_for_status()

    def get_my_pending_bids(self, market_url: str = MARKET_URL) -> list:
        """The user's own waiting market bids, out of the market read's
        `data.offers`.

        That list also carries the offers *received* for the user's listed
        players (`to` = the user); only a market bid has `to: null`. Biwenger
        does not deduct waiting bids from the balance, so a caller spending
        cash has to.
        """
        response = self.session.get(market_url, timeout=30)
        response.raise_for_status()
        offers = (response.json().get("data") or {}).get("offers") or []
        return [o for o in offers if not o.get("to")]

    def get_clausulazos(self, clausulazos_url: str) -> dict:
        """Returns a single page of release-clause transfer entries."""
        response = self.session.get(clausulazos_url, timeout=30)
        response.raise_for_status()
        return response.json()

    def get_all_clausulazos(
        self, base_url: str, limit: int = DEFAULT_PAGE_LIMIT
    ) -> dict:
        """Paginates clausulazos from `base_url` until exhausted.

        `base_url` already contains the query string up to (but not including)
        `limit`/`offset`. Returns `{"data": [...]}` to keep parity with the
        single-page response shape.
        """
        all_entries: list = []
        offset = 0
        while True:
            url = f"{base_url}&limit={limit}&offset={offset}"
            data = self.get_clausulazos(url)
            entries = data.get("data", [])
            if isinstance(entries, dict):
                entries = list(entries.values())
            logger.info(
                "Clausulazos page fetched.",
                extra={"offset": offset, "count": len(entries)},
            )
            if not entries:
                break
            all_entries.extend(entries)
            offset += limit
            if len(entries) < limit:
                break
        logger.info("All clausulazos fetched.", extra={"total": len(all_entries)})
        return {"data": all_entries}

    def set_lineup(
        self,
        lineup_url: str,
        formation: str,
        players_id: list,
        reserves_id: list,
        captain: Optional[int],
    ) -> dict:
        """Sets the lineup via PUT. Returns the API response dict.

        `captain=None` (or 0) tells Biwenger to apply the lineup without a
        captain — used when no starter clears the 3M MV cap. Internally we
        send `0`, which matches the "no captain selected" convention the
        Biwenger payload accepts.

        Wrapped in `retry_http_request`: 5xx + network errors retry with
        backoff, 4xx (invalid captain, malformed payload) surface
        immediately so the caller can fail fast.
        """
        payload: dict[str, Any] = {
            "lineup": {
                "type": formation,
                "playersID": players_id,
                "reservesID": reserves_id,
                "captain": captain if captain else 0,
            }
        }
        logger.info(
            "Sending lineup payload.",
            extra={
                "formation": formation,
                "playersID": players_id,
                "reservesID": reserves_id,
                "captain": captain,
            },
        )
        response = retry_http_request(
            lambda: self.session.put(lineup_url, json=payload, timeout=30),
            label="lineup PUT",
        )
        logger.info(
            "Lineup set.",
            extra={"formation": formation, "captain": captain},
        )
        return response.json()
