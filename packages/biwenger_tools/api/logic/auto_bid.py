"""Daily aggressive auto-bidding on the Biwenger daily market.

`POST /market/auto-bid` (Cloud Scheduler 07:15 Madrid) drives this. We
look at the rotating computer-owned free agents Biwenger exposes every
morning, attach SofaScore (Automanager) ratings from JP, and place a
bid on each player according to the tier below — best score first,
stopping when cash runs out.

Tiers (over Biwenger's cf-base `price`, NOT `owner.price`). Boundaries
are INCLUSIVE on the lower end (a player at exactly 400 lands in T3,
not T4). Each tier bids a flat share over the price, plus a random
0–`BID_JITTER_MAX` € so the amounts don't look botty:

    SF ≥ 700        (T1) → price × 1.15
    550 ≤ SF < 700  (T2) → price × 1.08
    400 ≤ SF < 550  (T3) → price × 1.06
    300 ≤ SF < 400  (T4) → price × 1.05
    SF < 300             → skip

The shares come from the season's resolved market (see `TIER_T*_OVERBID`).
A player whose price fell `FALLING_DAYS` running is bid his price plus
`FALLING_OVERBID` instead, whatever his tier.

Cash is never exceeded — we never go negative. A bid that does not fit is
skipped, whatever the tier: no single auction is worth the whole wallet.

Before the ladder sees a candidate, two guards adjust what it reads. A
player who cannot be fielded at all (injured, suspended, no fixture) is
skipped outright, and one who would not make the pitch — JP leaves him out
of its projected eleven, or the squad already has better cover at every
position he plays — has his SF clamped to `BENCH_PRICED_SF` so he cannot
reach T1 or T2. JP scores a benched star highly, and the ladder reads that
number alone; unclamped, a substitute would get the top tiers' premium.

Idempotency: Cloud Scheduler retries 5xx responses. We log placed bids
to `auto_bid_log/{YYYY-MM-DD}` (one doc per player) and skip anything
in that log before bidding, so a retry of a half-completed run does
not double-bid the players that already went through.
"""

import html
import os
import random
import re
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING, Optional

import requests

from core.constants import MADRID_TZ
from core.sdk import firestore
from core.sdk.telegram import send_telegram_message_or_raise
from core.utils import format_euros, get_logger
from packages.biwenger_tools.api import config
from packages.biwenger_tools.api.logic import (
    league_cash,
    lineup,
    price_history,
    price_history_store,
    projection_ledger,
    rival_contenders,
    rows,
)
from packages.biwenger_tools.api.logic.lineup import GK
from packages.biwenger_tools.api.logic.orchestration import build_context
from packages.biwenger_tools.api.logic.output_check import MIN_GAMES
from packages.biwenger_tools.api.logic.rows import build_squad_rows
from packages.biwenger_tools.api.logic.trader import best_eleven_ids
from packages.biwenger_tools.api.player_formatting import availability, shown_score

if TYPE_CHECKING:  # the annotation only; importing it at run time cycles
    from packages.biwenger_tools.api.logic.custom_prediction import ProjectionScale

logger = get_logger(__name__)

# Tier thresholds + (multiplier, absolute cap) pairs. Kept as module-level
# constants so the unit tests can pin every band without reaching into
# private helpers. Each non-T1 tier bids `min(price × MULT, price + CAP)`
# — see module docstring for the rationale + crossover prices.
TIER_ALL_IN_MIN = 700
TIER_T2_MIN = 550
TIER_T3_MIN = 400
TIER_T4_MIN = 300
# Share bid over the price, per tier, for value rather than win rate. Most
# rival bids land between +0 and +5 % over the price, so T3/T4 sit just above
# that cliff; T1/T2 stay lower than the contested stars' +20-35 %, which no
# tier chases. Spec: auto-bid, "Tier-based bid sizing".
TIER_T1_OVERBID = 0.15
TIER_T2_OVERBID = 0.08
TIER_T3_OVERBID = 0.06
TIER_T4_OVERBID = 0.05

# How many players deep a position is considered covered. Roughly the most
# any formation fields plus one: no shape uses more than 1 GK, 5 DEF, 6 MID
# or 5 FWD, and carrying one spare of each is the squad you want. A
# candidate who does not beat the Nth-best already owned at every position
# he covers is a bench signing, and gets bid for as one.
SQUAD_DEPTH_SLOTS = {1: 2, 2: 6, 3: 6, 4: 5}

# What a bench signing (or a player JP leaves out of its projected XI) is
# allowed to cost. Both are capped at the T3 ladder no matter how high the
# raw SF is: paying a starter's premium for depth is how this loses real
# money — a fourth forward behind three better ones scores from the bench,
# which in Biwenger is zero.
#
# Capped rather than skipped: a strong player at a covered position is still
# worth owning at the right price — squads change, and the market is the
# only place to buy. The clamp lands one point under T2, i.e. the top of the
# T3 ladder — the most a bench signing can cost.
BENCH_PRICED_SF = TIER_T2_MIN - 1

# The chollos trade. Oráculo's `chollos` shortlist ranks by price rather than
# quality — its players average 1.1M and will never be fielded — so it is
# excluded from the projection bonus and used here instead: bid a thin margin
# over the asking price on every one in the day's market, let the price rise,
# sell. The bid is weak on purpose. Biwenger sells to the highest offer, so
# anyone who actually wants the player outbids this; the ones that land are
# the ones nobody else bid on, which is the premise of the trade rather than a
# flaw in it. The daily ceiling is a safety net, not the control — the owner
# reviews the morning's bids in the app and cancels what does not convince.
# Both read from the environment so the trade can be tuned, or switched off
# entirely with `CHOLLO_MAX_BIDS=0`, without a deploy. It is the one path here
# that spends money on players nobody intends to field, so turning it off must
# not require shipping code.
CHOLLO_MARGIN = int(os.getenv("CHOLLO_MARGIN", "150000"))
CHOLLO_MAX_BIDS = int(os.getenv("CHOLLO_MAX_BIDS", "3"))

# A player whose price fell this many days running is bid his price plus
# `FALLING_OVERBID` instead of his tier's share: 86 % of fallers kept falling
# in a 10-day cut of the market, and the share bought Joan García and Koski on
# the way down (~20 % lost each). Never the bare price — a bid at exactly the
# value is the one every rival places, and ties go to whoever bid first.
FALLING_DAYS = 2
FALLING_OVERBID = 0.01

# A player out for a card misses a game or two, not the weeks after it: Jornada
# Perfecta zeroes his projection, so he is valued from his season points per
# game instead, times this weight for the game he misses. A ban for anything
# else (or one Biwenger does not explain) still reads as unavailable.
SHORT_SANCTION = re.compile(r"amarilla|roja", re.IGNORECASE)
SANCTION_RETURN_WEIGHT = float(os.getenv("SANCTION_RETURN_WEIGHT", "0.75"))
_POINTS_TO_SF = 100


def back_from_sanction(row: dict) -> dict | None:
    """The row as he will be after a short ban, or None when he is not out
    for a card or has no season output to value him by.

    Valued at his points per game (in Jornada Perfecta's hundredths) times
    `SANCTION_RETURN_WEIGHT`, and marked fit so the lineup search can say
    whether he would start once he is back. Fewer than `MIN_GAMES` games are
    too few to value him by."""
    jp = row.get("jp_player") or {}
    if jp.get("status") != "sanctioned":
        return None
    if not SHORT_SANCTION.search(jp.get("statusInfo") or ""):
        return None
    per_game = row.get("points_per_game")
    if not per_game or per_game <= 0 or (row.get("games") or 0) < MIN_GAMES:
        return None
    value = round(per_game * _POINTS_TO_SF * SANCTION_RETURN_WEIGHT)
    return {**row, "jp_player": {**jp, "status": "ok"}, "custom_prediction": value}


# Per-bid anti-pattern jitter. A bot that always bids in round euros
# (10.000.000, 10.500.000, …) is a tell — humans dragging the slider
# in the Biwenger UI never land on exact round numbers. Every bid gets
# a random 0–1000 € offset so the trail looks human. The economic
# impact is negligible (≤0.01% of any tier).
BID_JITTER_MAX = 1000

# Firestore path for today's per-player bid log. Cloud Scheduler retries
# on 5xx — looking up the log before bidding makes a retried run a no-op
# on the players that already went through.
AUTO_BID_LOG_PATH = "auto_bid_log"

# Per-bid Firestore TTL. The TTL policy on the `bids` collection-group
# (configured once via `gcloud firestore fields ttls update expires_at
# --collection-group=bids --enable-ttl`) deletes documents when the
# `expires_at` timestamp passes. 400 days keeps a whole season, so a bidding
# rule can be reviewed against every bid it placed.
_LOG_TTL_DAYS = 400

# `market_snapshots/{day}`: every listing of the day and what auto-bid did
# with each. TTL policy on `expires_at`, same span as the bid log.
MARKET_SNAPSHOTS = "market_snapshots"


def _today_madrid() -> str:
    """`YYYY-MM-DD` in Europe/Madrid — the doc id for today's log."""
    return datetime.now(MADRID_TZ).strftime("%Y-%m-%d")


def _log_collection_path(day: str) -> str:
    """`auto_bid_log/{day}/bids` — odd-segment subcollection for Firestore."""
    return f"{AUTO_BID_LOG_PATH}/{day}/bids"


def _jitter() -> int:
    """Random 0–`BID_JITTER_MAX` € offset for a bid. Indirection makes the
    randomness easy to pin from tests with a single `patch.object`."""
    return random.randint(0, BID_JITTER_MAX)


def tier_bid(
    sf: int,
    price: int,
    remaining_cash: int,
    label_sf: Optional[int] = None,
    falls: int = 0,
    captain: bool = False,
) -> tuple[Optional[int], str]:
    """Return `(target_bid, label)` for a player, or `(None, reason)` to skip.

    Each tier bids its share over the price plus a random 0-`BID_JITTER_MAX`
    € so the trail stops looking like a bot. A bid comes back whole even when
    it exceeds `remaining_cash`; the caller skips it for lack of cash.

    `label_sf` is the score to *print* when it differs from the one being
    priced on — `bid_sf` clamps a substitute's SF to hold him below the
    expensive tiers, and the summary must still report what JP actually
    said about him rather than the clamp.

    `falls` is how many days running his price has fallen; from
    `FALLING_DAYS` on, the tier decides only whether he is bid, and the bid
    is his price plus `FALLING_OVERBID`.

    `captain` marks a player under Biwenger's 3M captain cap who would
    captain better than anyone in the squad (`captain_upgrade`): he is bid
    the share of the tier above his own. A falling price still wins.
    """
    jitter = _jitter()
    sf_shown = sf if label_sf is None else label_sf
    ladder = (
        (TIER_ALL_IN_MIN, TIER_T1_OVERBID, "T1"),
        (TIER_T2_MIN, TIER_T2_OVERBID, "T2"),
        (TIER_T3_MIN, TIER_T3_OVERBID, "T3"),
        (TIER_T4_MIN, TIER_T4_OVERBID, "T4"),
    )
    for step, (floor, share, tier) in enumerate(ladder):
        if sf < floor:
            continue
        if falls >= FALLING_DAYS:
            return round(price * (1 + FALLING_OVERBID)) + jitter, (
                f"{tier} +{FALLING_OVERBID:.0%} cae {falls} días (SF {sf_shown})"
            )
        if captain:
            share = ladder[max(0, step - 1)][1]
            return round(price * (1 + share)) + jitter, (
                f"{tier} +{share:.0%} mejor capitán posible <3M (SF {sf_shown})"
            )
        return round(
            price * (1 + share)
        ) + jitter, f"{tier} +{share:.0%} (SF {sf_shown})"
    return None, f"SF {sf_shown} < {TIER_T4_MIN}"


def _price_history(players: dict) -> list[dict[int, int]]:
    """Recent daily prices ending today, oldest first, or `[]`. Never raises:
    without history every bid is priced on its tier, as before.

    The history ends yesterday, with `{}` for a day nothing was stored, and
    today is added from the morning's read.
    """
    try:
        today = price_history.prices_of(players or {})
        yesterday = datetime.now(MADRID_TZ).date() - timedelta(days=1)
        history = price_history_store.recent(FALLING_DAYS + 1, until=yesterday)
    except Exception:
        logger.warning("Price history unavailable — bidding on tiers alone.")
        return []
    if not history or history[-1] != today:
        history.append(today)
    return history


_PRIZE_WINDOW_HOURS = 36


def _pending_prize(biwenger) -> int:
    """The current round's prize when every game is played, the last kicked
    off less than `_PRIZE_WINDOW_HOURS` ago, and the board has not paid it
    yet under any id of its matchday, else 0. It lands hours after the last
    match, before tomorrow's 07:00
    settles a bid placed now; past the window the payout may have scrolled
    off the one board page read, so it is never counted twice. Never raises."""
    try:
        current = biwenger.get_round() or {}
        round_id = current.get("id")
        games = current.get("games") or []
        if round_id is None or not games:
            return 0
        if any(g.get("status") != "finished" for g in games):
            return 0
        last = max((g.get("date") or 0 for g in games), default=0)
        if last and time.time() - last > _PRIZE_WINDOW_HOURS * 3600:
            return 0
        board = biwenger.get_board_messages(f"{config.LEAGUE_BOARD_ALL_URL}&limit=50")
        entries = (board or {}).get("data") or []
        season_rounds = (current.get("season") or {}).get("rounds") or []
        matchday = projection_ledger.matchday_ids(int(round_id), season_rounds)
        if any(league_cash.round_paid(entries, rid) for rid in matchday or [round_id]):
            return 0
        return league_cash.round_prize(
            biwenger.get_round_league(int(round_id)), biwenger.user_id
        )
    except Exception:
        logger.warning("Round prize unknown — bidding on cash alone.", exc_info=True)
        return 0


def best_captain_sf(squad_rows: list) -> int:
    """The projection of the best captain the squad can field today: the
    highest among players under the 3M cap whom JP has in its eleven."""
    return max(
        (lineup.projected_sf(r) for r in squad_rows if lineup.captain_eligible(r)),
        default=0,
    )


def captain_upgrade(candidate: dict, squad_rows: list | None) -> bool:
    """Whether a market player under the 3M captain cap, JP having him in its
    eleven, would captain better than anyone the squad has. Without the squad
    there is nothing to compare with, so no."""
    if not squad_rows:
        return False
    price = candidate.get("price") or 0
    if not 0 < price < lineup.CAPTAIN_MAX_PRICE or candidate.get("uncalled"):
        return False
    if candidate["sf"] <= best_captain_sf(squad_rows):
        return False
    return not _scores_less_than_our_captain(candidate.get("row") or {}, squad_rows)


def _scores_less_than_our_captain(row: dict, squad_rows: list) -> bool:
    """Whether his points per game fall short of the squad's best eligible
    captain's, both having played enough games for the figure to mean
    something. Unmeasured, the projection decides alone."""
    from packages.biwenger_tools.api.logic.output_check import MIN_GAMES

    def measured(r: dict) -> float | None:
        if (r.get("games") or 0) < MIN_GAMES:
            return None
        return r.get("points_per_game")

    mine = measured(row)
    ours = [
        v
        for r in squad_rows
        if lineup.captain_eligible(r) and (v := measured(r)) is not None
    ]
    return mine is not None and bool(ours) and mine < max(ours)


def bid_sf(candidate: dict, would_be_bench: bool) -> tuple[int, Optional[str]]:
    """`(sf_for_pricing, reason)` — the SF the tier ladder should read.

    Returns the raw SF and `None` for a candidate who is going to play and
    would walk into the squad. Otherwise clamps him below `TIER_T2_MIN` so
    the ladder prices him as T3 at most, and names which of the two reasons
    applied. See `BENCH_TIER_CAP_MIN` for why capped and not skipped.
    """
    sf = candidate["sf"]
    if sf < TIER_T2_MIN:
        # Already at or below the cap — nothing to clamp, and saying so
        # would put a bewildering note on a bid that never changed.
        return sf, None
    if candidate.get("uncalled"):
        return BENCH_PRICED_SF, "suplente en su equipo"
    if would_be_bench:
        return BENCH_PRICED_SF, "sería suplente en tu plantilla"
    return sf, None


def _build_candidates(
    market_players: list,
    biwenger_players: dict,
    jp_index: dict,
    oraculo_index: dict | None = None,
    oraculo_scale: "ProjectionScale | None" = None,
) -> list[dict]:
    """Daily-market players (computer-owned) enriched with SF + price.

    `sale.get("user") is None` is the marker for daily-market entries;
    user listings carry the seller's id and are out of scope. Anything
    we cannot price (no Biwenger lookup) or cannot score (no JP match)
    is dropped here so the tier loop only sees actionable rows.

    A player out for a card is valued as he will be on his return
    (`back_from_sanction`). Each candidate also carries `unavailable`
    (injured, any other ban, no fixture) and `uncalled` (JP leaves him out
    of its projected eleven).
    The tier ladder reads a single SF number, and JP hands a high one to
    players in both states — so without these two flags the top tiers
    would pay their premium on a player who is not going to be on the pitch.
    """
    market_rows = []
    for sale in market_players:
        if sale.get("user") is not None:
            continue
        player_ref = sale.get("player") or {}
        bw_player = biwenger_players.get(player_ref.get("id"))
        if not bw_player:
            continue
        market_rows.append(rows.build_row(bw_player, jp_index, oraculo_index))
    rows.enrich_with_custom_prediction(market_rows, oraculo_index, oraculo_scale)

    candidates: list[dict] = []
    for row in market_rows:
        returning = back_from_sanction(row)
        if returning is not None:
            row = returning
        jp_player = row.get("jp_player")
        candidates.append(
            {
                "player_id": row.get("bw_id"),
                "name": row.get("name") or "?",
                "price": int(row.get("price") or 0),
                "sf": shown_score(row) or 0,
                "back_from_sanction": returning is not None,
                "position_id": row.get("position_id"),
                "team_id": row.get("team_id"),
                "alt_positions": row.get("alt_positions") or [],
                "chollo": "chollos" in (row.get("oraculo_lists") or []),
                "unavailable": availability(jp_player) == "out",
                "row": row,
                "uncalled": ((jp_player or {}).get("nextMatch") or {}).get(
                    "playerInLineup"
                )
                is False,
            }
        )
    candidates.sort(key=lambda c: c["sf"], reverse=True)
    return candidates


def chollo_bid(candidate: dict) -> tuple[int, str]:
    """A thin margin over the asking price, for a player bought to trade.

    Deliberately outside `tier_bid`. `bid_sf` clamps a would-be substitute to
    `BENCH_PRICED_SF` because the ladder once spent the wallet on a benched star,
    and a chollo is that same shape wearing a different intent — a little,
    knowingly, rather than everything, mistakenly. Giving this path its own
    flat price bypasses the clamp for the trade alone; loosening the clamp
    would reopen the original bug for every candidate.

    Price, not projection: nothing about his SF is consulted, because the
    trade does not care whether he plays.
    """
    return candidate["price"] + CHOLLO_MARGIN + _jitter(), "chollo (especulativo)"


def _chollo_reserve(candidates: list, remaining_cash: int) -> int:
    """Cash held back before the ladder starts, for the day's speculation.

    Sized from the chollos actually on offer this morning rather than a fixed
    figure, which would be too much on a quiet day and too little on a busy
    one. The ladder spends best-first, so "what is left over" is usually
    nothing and the trade would only ever fire on days it was not needed.

    Held back is not spent: a real signing that needs it releases it, because
    one genuine star beats three lottery tickets.
    """
    wanted = [c["price"] + CHOLLO_MARGIN for c in candidates if c.get("chollo")][
        :CHOLLO_MAX_BIDS
    ]
    return min(sum(wanted), remaining_cash)


def _squad_sf_by_position(squad_rows: list) -> dict[int, list[int]]:
    """Projections already owned at each position, best first.

    What a market player is actually worth to this squad depends on who he
    would have to displace. A 450 forward is a signing when the current
    forwards project 200; he is a bench-warmer when they project 600, and
    the tier ladder — which reads his SF and nothing else — prices both the
    same.
    """
    by_pos: dict[int, list[int]] = {}
    for row in squad_rows:
        sf = shown_score(row) or 0
        for pos in {row.get("position_id")} | set(row.get("alt_positions") or []):
            if pos is not None:
                by_pos.setdefault(pos, []).append(sf)
    for sfs in by_pos.values():
        sfs.sort(reverse=True)
    return by_pos


def _would_be_bench(candidate: dict, by_pos: dict[int, list[int]]) -> bool:
    """Whether this signing would sit behind the players already owned.

    "Behind" is measured against `SQUAD_DEPTH_SLOTS` per position rather
    than the starting eleven, because the eleven's shape moves week to week:
    a squad carrying three forwards who all out-project him does not need a
    fourth at any formation the optimizer might pick.

    Unknown positions count as *not* bench — a signal we do not have must
    not quietly suppress a bid.
    """
    positions = {candidate.get("position_id")} | set(
        candidate.get("alt_positions") or []
    )
    covered: set[int] = {p for p in positions if p is not None}
    if not covered:
        return False
    # He is bench only if he fails to break into the depth chart at EVERY
    # position he covers — a versatile player needs one door open, not all.
    for pos in covered:
        owned = by_pos.get(pos) or []
        if len(owned) < SQUAD_DEPTH_SLOTS.get(pos, 4):
            return False
        if candidate["sf"] > owned[SQUAD_DEPTH_SLOTS.get(pos, 4) - 1]:
            return False
    return True


def _club_counts(squad_rows: list) -> Counter:
    """Starters of the best eleven per club, for `MAX_PLAYERS_PER_CLUB`. The
    bench does not count: weak reserves must not block a good signing."""
    starters = best_eleven_ids(squad_rows)
    return Counter(
        r.get("team_id")
        for r in squad_rows
        if r["bw_id"] in starters and r.get("team_id") is not None
    )


def _starting_keeper(squad_rows: list) -> dict | None:
    """The owned keeper who projects best, or None without one."""
    keepers = [r for r in squad_rows if r.get("position_id") == GK]
    return max(keepers, key=lambda r: shown_score(r) or 0, default=None)


def _keeper_verdict(candidate: dict, keeper: dict | None) -> str | None:
    """For a keeper on the market: `"skip"` when he would not start over the
    one owned, `"replace"` when he would, None for anyone else. A manager's
    only keeper cannot be claused; a second one exposes both, so a keeper is
    only worth buying to replace the current one."""
    if candidate.get("position_id") != GK or keeper is None:
        return None
    if candidate["uncalled"] or candidate["sf"] <= (shown_score(keeper) or 0):
        return "skip"
    return "replace"


def _starts_in_best_eleven(candidate: dict, squad_rows: list) -> bool:
    """Whether the lineup search would field him if he joined the squad."""
    row = candidate.get("row")
    if not row:
        return True
    return row.get("bw_id") in best_eleven_ids(list(squad_rows) + [row])


def _would_start(candidate: dict, by_pos: dict[int, list[int]]) -> bool:
    """Whether a signing goes into the eleven, and so into his club's count."""
    return not candidate["uncalled"] and not _would_be_bench(candidate, by_pos)


def _already_bid_ids(day: str) -> set[int]:
    """Player ids already in today's Firestore log (Cloud Scheduler retries)."""
    try:
        return {
            int(doc_id)
            for doc_id, _ in firestore.list_documents(_log_collection_path(day))
        }
    except Exception:  # pragma: no cover — defensive: Firestore unreachable
        # If the log read fails we prefer to bid (the worst case is a rare
        # double-bid on a retry) over silently skipping every candidate
        # because the lookup blew up. The error surfaces in the response.
        logger.exception("Failed to read auto-bid log — proceeding without dedup.")
        return set()


def _log_bid(
    day: str,
    candidate: dict,
    bid_amount: int,
    offer: dict,
    source: str = "auto_bid",
    label: str | None = None,
) -> None:
    """Record a successful bid so a retried run won't repeat it. `source` says
    which step placed it and `label` the tier that priced it; the next
    morning's digest writes its outcome here."""
    now = datetime.now(MADRID_TZ)
    firestore.set_document(
        _log_collection_path(day),
        str(candidate["player_id"]),
        {
            "player_id": candidate["player_id"],
            "name": candidate["name"],
            "sf": candidate["sf"],
            "price": candidate["price"],
            "bid": bid_amount,
            "offer_id": offer.get("id"),
            "status": offer.get("status"),
            "source": source,
            "tier_label": label,
            "created_at": now.isoformat(),
            # Firestore TTL field — the policy on the `bids` collection-group
            # deletes the doc once this timestamp is in the past. Shift in UTC:
            # adding a timedelta to a ZoneInfo-aware datetime is DST-naive, so a
            # window that crosses a DST change would drift the instant by ±1h.
            "expires_at": now.astimezone(timezone.utc) + timedelta(days=_LOG_TTL_DAYS),
        },
    )


def _snapshot_market(
    day: str,
    market_players: list,
    candidates: list,
    placed: list,
    skipped: list,
    *,
    contenders: dict | None = None,
    fs=firestore,
) -> None:
    """`market_snapshots/{day}`: every listing (price, when listed, seller,
    our SF, the rivals who could want him: `rival_contenders`) and, per
    candidate, what was done: `bid` with its amount and tier,
    or the skip's `kind`. Both maps are keyed by player id, and a pass writes
    only the players it saw, each whole: an earlier pass's entries stay, and a
    retry's `already_bid` never replaces the pass that bid. Never raises: the
    bids are the job, this is their record."""
    try:
        sf = {c["player_id"]: c.get("sf") for c in candidates}
        listings = {}
        for sale in market_players:
            player_id = (sale.get("player") or {}).get("id")
            if player_id is None:
                continue
            listings[str(player_id)] = {
                "price": sale.get("price"),
                "listed_at": sale.get("date"),
                "seller_id": (sale.get("user") or {}).get("id"),
                "sf": sf.get(player_id),
                "contenders": (contenders or {}).get(player_id),
            }
        outcomes = {
            str(p["player_id"]): {
                "kind": "bid",
                "bid": p.get("bid"),
                "tier_label": p.get("tier_label"),
            }
            for p in placed
        }
        for s in skipped:
            if s.get("kind") == "already_bid":
                continue
            outcomes[str(s["player_id"])] = {
                key: s[key]
                for key in ("kind", "bid", "tier_label", "reason")
                if key in s
            }
        # A numeric key is not a simple field name: each path segment is quoted.
        fields = [f"listings.`{pid}`" for pid in listings] + [
            f"outcomes.`{pid}`" for pid in outcomes
        ]
        fs.set_document(
            MARKET_SNAPSHOTS,
            day,
            {
                "listings": listings,
                "outcomes": outcomes,
                "expires_at": datetime.now(timezone.utc)
                + timedelta(days=_LOG_TTL_DAYS),
            },
            merge=["expires_at", *fields],
        )
    except Exception:
        logger.exception("Market snapshot not stored.", extra={"day": day})


def _contenders(ctx, candidates: list) -> dict:
    """The rivals who could want each candidate, recorded only. `{}` when the
    morning's snapshots cannot be read: the bids never wait on it."""
    try:
        squads, cash = rival_contenders.latest(datetime.now(MADRID_TZ).date())
        positions = {
            pid: player.get("position")
            for pid, player in (ctx.biwenger_players or {}).items()
        }
        return rival_contenders.contenders(
            candidates, squads, cash, positions, int(ctx.biwenger.user_id)
        )
    except Exception:
        logger.exception("Rival contenders not read.")
        return {}


def _trader_bids_too(player_id, trader_bids: dict[int, int] | None, esc) -> str:
    """What follows a player auto-bid could not afford when the trader, whose
    wallet may go below zero, bid for him after all; empty when it did not."""
    amount = (trader_bids or {}).get(player_id)
    if amount is None:
        return ""
    return f"el mercado automático sí puja: <b>{esc(format_euros(amount))}</b>"


def _format_skip_line(
    entry: dict, esc, trader_bids: dict[int, int] | None = None
) -> str:
    """Render one skipped entry. Dispatches on `kind`:

    - `no_cash`     → 💸 with SF + tier label so we can see what we missed.
    - `already_bid` → 🔁 (idempotency replay).
    - `unavailable` → 🚑 (injured, suspended or no fixture).
    - `biwenger_reject` → ⚠️ (Biwenger 4xx on the POST).
    - `club_full`   → 🏟️ (already `MAX_PLAYERS_PER_CLUB` from his club).
    - `second_keeper` → 🧤 (a keeper who would not start over the owned one).
    - `bench_depth` → 🪑 (a T3/T4 who would not make the best eleven).
    - `tier_low` (or missing kind) → ⏭️ + the bare reason string.

    The `no_cash` branch is the user-visible payoff: it stops looking
    like a generic "skip" so a SF 700 / T2 player blocked purely by
    budget is visually distinct from a SF 280 / no-tier player.
    """
    kind = entry.get("kind")
    name = esc(entry["name"])
    if kind == "no_cash":
        # The literal `>` between bid and cash must be pre-escaped as
        # `&gt;` because Telegram's HTML parser reads a bare `>` after
        # whitespace as the end of a tag and rejects the whole message.
        line = (
            f"💸 Sin pasta para <b>{name}</b> · "
            f"{esc(entry['tier_label'])} · "
            f"puja {esc(format_euros(entry['bid']))} &gt; "
            f"cash {esc(format_euros(entry['cash']))}"
        )
        trader = _trader_bids_too(entry.get("player_id"), trader_bids, esc)
        return f"{line} · {trader}" if trader else line
    if kind == "already_bid":
        return f"🔁 Ya pujado <b>{name}</b>"
    if kind == "unavailable":
        return f"🚑 No disponible <b>{name}</b> · SF {esc(entry.get('sf', 0))}"
    if kind == "biwenger_reject":
        return f"⚠️ Biwenger rechazó <b>{name}</b>"
    if kind == "bench_depth":
        return (
            f"🪑 Banquillo <b>{name}</b> · SF {esc(entry.get('sf', 0))}, "
            "no entraría en tu once"
        )
    if kind == "second_keeper":
        return (
            f"🧤 Segundo portero <b>{name}</b> · no supera a "
            f"{esc(entry.get('keeper', 'tu portero'))}"
        )
    if kind == "club_full":
        return (
            f"🏟️ Tope por equipo <b>{name}</b> · "
            f"ya tienes {esc(entry.get('count', '?'))} de su equipo"
        )
    reason = esc(entry.get("reason") or "saltado")
    return f"⏭️ Saltado <b>{name}</b> ({reason})"


def _format_brief(
    skipped: list[dict],
    trader_bids: dict[int, int] | None = None,
    candidates: int = 0,
) -> str:
    """The digest's line for a morning with no new bid: the bids Biwenger
    refused, who did not fit in the cash and whom of them the trader bid for,
    or else how many players were looked at and left out."""
    esc = lambda s: html.escape(str(s), quote=False)  # noqa: E731

    def bold_names(entries: list[dict]) -> str:
        names = [f"<b>{esc(e['name'])}</b>" for e in entries]
        return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} y {names[-1]}"

    no_cash = [e for e in skipped if e.get("kind") == "no_cash"]
    rejected = [e for e in skipped if e.get("kind") == "biwenger_reject"]
    waiting = sum(e.get("kind") == "already_bid" for e in skipped)
    others = len(skipped) - len(no_cash) - len(rejected) - waiting
    line = f"{'⚠️' if rejected else '💸'} <b>Pujas</b>: ninguna"
    if waiting:
        line += f" nueva, {waiting} ya puesta{'s' if waiting > 1 else ''}"
    if not no_cash and not rejected:
        if not candidates:
            return f"{line}. Sin candidatos en el mercado."
        return (
            f"{line} ({candidates} mirado{'s' if candidates > 1 else ''}, "
            f"{others} descartado{'' if others == 1 else 's'})."
        )
    line += "."
    if rejected:
        which = "la puja" if len(rejected) == 1 else "las pujas"
        line += f" Biwenger rechazó {which} por {bold_names(rejected)}."
    if no_cash:
        verb = "no cabe" if len(no_cash) == 1 else "no caben"
        cheapest = esc(format_euros(min(e["bid"] for e in no_cash)))
        cash = esc(format_euros(no_cash[0]["cash"]))
        line += (
            f" {bold_names(no_cash)} {verb} en el saldo: puja desde "
            f"{cheapest}, tienes {cash}."
        )
    for e in no_cash:
        trader = _trader_bids_too(e.get("player_id"), trader_bids, esc)
        if trader:
            line += f" Por <b>{esc(e['name'])}</b> {trader}."
    if others:
        line += f" {others} más descartado{'s' if others > 1 else ''}."
    return line


def _format_telegram_text(
    day: str,
    placed: list[dict],
    skipped: list[dict],
    total_bid: int,
    remaining_cash: int,
    prize: int = 0,
    brief: bool = False,
    trader_bids: dict[int, int] | None = None,
    candidates: int = 0,
) -> str:
    """Render the per-run summary message the Telegram chat receives.
    `brief` turns a run that bid nothing into one line, for the digest, where
    `candidates` is how many players were looked at. `trader_bids` (player id
    to amount) adds the trader's bid to the players cash left out.

    Every dynamic value flowing in (player names, tier labels, skip
    reasons) is HTML-escaped because Telegram's HTML parser is strict:
    a stray `<`/`>`/`&` in the body triggers a 400 Bad Request and the
    whole message is dropped. The skip reason
    `"bid 1.000.000 € > cash 500.000 €"` is the canonical trigger.
    """
    if brief and not placed:
        return _format_brief(skipped, trader_bids, candidates)
    esc = lambda s: html.escape(str(s), quote=False)  # noqa: E731

    header_date = datetime.now(MADRID_TZ).strftime("%d/%m %H:%M")
    lines = [f"💸 <b>Pujas automáticas en el mercado — {header_date}</b>", ""]

    for entry in placed:
        lines.append(
            f"✅ Pujado <b>{esc(format_euros(entry['bid']))}</b> por "
            f"<b>{esc(entry['name'])}</b> ({esc(entry['tier_label'])})"
        )

    for entry in skipped:
        lines.append(_format_skip_line(entry, esc, trader_bids))

    if not placed and not skipped:
        lines.append("Sin candidatos en el mercado diario.")

    lines.append("")
    lines.append(
        f"Total pujado: <b>{esc(format_euros(total_bid))}</b> · "
        f"Cash restante: <b>{esc(format_euros(remaining_cash))}</b>"
    )
    if prize:
        lines.append(
            f"<i>Incluye el premio de la jornada, aún sin cobrar: "
            f"{esc(format_euros(prize))}</i>"
        )
    if not placed:
        lines.append(f"<i>Log: auto_bid_log/{esc(day)}</i>")
    return "\n".join(lines)


def _maybe_notify(text: str) -> int:
    """Send the summary to Telegram if creds are configured. Returns sent count.

    Lets `TelegramDeliveryError` propagate when Telegram refuses the
    message (4xx parse error, 5xx, timeout). The route handler turns
    it into a 500 so the bot can post a fallback plaintext error to
    the user instead of leaving the chat with an unresolved
    "⏳ procesando…".
    """
    if not (config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CHAT_ID):
        logger.warning("Telegram credentials missing — skipping send.")
        return 0
    send_telegram_message_or_raise(
        bot_token=config.TELEGRAM_BOT_TOKEN,
        chat_id=config.TELEGRAM_CHAT_ID,
        text=text,
    )
    return 1


def send_held(held: dict, trader_bids: dict[int, int] | None = None) -> int:
    """Send the summary `run_auto_bid(hold_no_cash=True)` returned as `held`,
    naming the trader's bids for the players cash left out. Returns sent count."""
    return _maybe_notify(_format_telegram_text(**held, trader_bids=trader_bids))


def run_auto_bid(
    ctx=None,
    *,
    quiet_if_idle: bool = False,
    brief: bool = False,
    hold_no_cash: bool = False,
) -> dict:
    """Walk the daily market, place tiered bids, log + notify.

    `ctx` lets the daily digest hand over its session, so chaining this step
    costs no second login. Returns a summary dict consumed by the route
    handler. Side effects: N `POST /api/v2/offers`, Firestore writes per
    successful bid, one Telegram message. With `quiet_if_idle`, as on the
    digest's second pass, a run that bid nothing sends none, since its skips
    would only repeat the first summary, unless Biwenger refused a bid; with
    `brief`, a run that bid nothing sends one line. With `hold_no_cash`, a summary that
    leaves someone out for want of cash is not sent but returned under `held`,
    for `send_held` once the trader has decided.
    """
    ctx = ctx or build_context()
    biwenger = ctx.biwenger
    market_players = biwenger.get_market_players(config.MARKET_URL)
    candidates = _build_candidates(
        market_players,
        ctx.biwenger_players,
        ctx.jp_index,
        oraculo_index=ctx.oraculo_index,
        oraculo_scale=ctx.oraculo_scale,
    )

    # What we already own, so a bid can be priced against the squad instead
    # of in a vacuum. Best-effort: without it every candidate simply prices
    # off his own SF, which is the behaviour this used to have.
    # Without the squad the club cap is off too.
    clubs: Counter | None
    try:
        my_squad = biwenger.get_manager_squad(config.USER_SQUAD_URL, biwenger.user_id)
        squad_rows = build_squad_rows(
            my_squad,
            ctx.biwenger_players,
            ctx.jp_index,
            oraculo_index=ctx.oraculo_index,
            oraculo_scale=ctx.oraculo_scale,
        )
        squad_by_pos = _squad_sf_by_position(squad_rows)
        clubs = _club_counts(squad_rows)
        keeper = _starting_keeper(squad_rows)
    except Exception:
        logger.exception("Squad fetch failed — bidding without the depth signal.")
        squad_rows = None
        squad_by_pos = {}
        clubs = None
        keeper = None

    keeper_name = (keeper or {}).get("name") or "tu portero"
    # Biwenger leaves waiting bids in the balance, so cash already promised to
    # them is taken off before anything is bid twice.
    pending = biwenger.get_my_pending_bids(config.MARKET_URL)
    committed = sum(int(b.get("amount") or 0) for b in pending)
    remaining_cash = int(biwenger.get_account_state().get("cash") or 0) - committed
    prize = _pending_prize(biwenger)
    remaining_cash += prize

    day = _today_madrid()
    # Today's log, plus any bid of ours still waiting — the trader's included,
    # on the second pass after its sales.
    already_bid = _already_bid_ids(day) | {
        p for b in pending for p in b.get("requestedPlayers") or []
    }
    history = _price_history(ctx.biwenger_players)

    # Held back before the ladder starts. Candidates arrive best-first, so a
    # signing that needs the reserve is met before any chollo and takes what
    # it needs of it on the way past.
    reserve = _chollo_reserve(candidates, remaining_cash)
    chollo_bids = 0

    placed: list[dict] = []
    skipped: list[dict] = []

    for candidate in candidates:
        club = candidate.get("team_id")
        if candidate["player_id"] in already_bid:
            # A retry's earlier bids still fill their club.
            if clubs is not None and club is not None:
                clubs[club] += _would_start(candidate, squad_by_pos)
            skipped.append(
                {
                    "player_id": candidate["player_id"],
                    "name": candidate["name"],
                    "kind": "already_bid",
                }
            )
            continue

        if candidate["unavailable"]:
            skipped.append(
                {
                    "player_id": candidate["player_id"],
                    "name": candidate["name"],
                    "kind": "unavailable",
                    "sf": candidate["sf"],
                }
            )
            continue

        keeper_verdict = _keeper_verdict(candidate, keeper)
        if keeper_verdict == "skip":
            skipped.append(
                {
                    "player_id": candidate["player_id"],
                    "name": candidate["name"],
                    "kind": "second_keeper",
                    "keeper": keeper_name,
                }
            )
            continue

        if (
            TIER_T4_MIN <= candidate["sf"] < TIER_T2_MIN
            and not candidate.get("chollo")
            and squad_rows
            and not _starts_in_best_eleven(candidate, squad_rows)
        ):
            # A T3/T4 who would not make the best eleven buys a substitute at
            # a starter's bid — 5.93M for a sixth defender on 24/10. T1/T2
            # are priced down by `bid_sf` instead, and a chollo is bought to
            # sell.
            skipped.append(
                {
                    "player_id": candidate["player_id"],
                    "name": candidate["name"],
                    "kind": "bench_depth",
                    "sf": candidate["sf"],
                }
            )
            continue

        if (
            clubs is not None
            and club is not None
            and clubs[club] >= config.MAX_PLAYERS_PER_CLUB
        ):
            skipped.append(
                {
                    "player_id": candidate["player_id"],
                    "name": candidate["name"],
                    "kind": "club_full",
                    "count": clubs[club],
                }
            )
            continue

        # Price him against the squad before the ladder sees him, so a
        # substitute cannot reach T1 or T2 on his raw SF alone.
        priced_sf, cap_reason = bid_sf(
            candidate, _would_be_bench(candidate, squad_by_pos)
        )
        spendable = remaining_cash - reserve
        # The reserve below gives way to a real signing that fits the wallet.
        target_bid, label = tier_bid(
            priced_sf,
            candidate["price"],
            remaining_cash,
            label_sf=candidate["sf"],
            falls=max(0, -price_history.streak(history, candidate["player_id"])),
            captain=captain_upgrade(candidate, squad_rows),
        )
        if cap_reason:
            label = f"{label} · rebajado: {cap_reason}"
        if candidate.get("back_from_sanction"):
            label = f"{label} · vuelve de sanción"
        if keeper_verdict == "replace":
            label = f"{label} · sustituye a {keeper_name}, que se vende"
        if (
            target_bid is not None
            and not candidate.get("chollo")
            and priced_sf >= TIER_T3_MIN
            and target_bid > spendable
            and target_bid <= remaining_cash
        ):
            # The reserve yields to a real signing — skipping one to keep
            # three lottery tickets alive is the trade backwards — but only
            # down to T3. Below that the ladder is buying squad filler, and a
            # ticket with an explicit exit (sell when the price
            # rises) is worth more than a marginal body. It gives way exactly
            # as far as this bid needs and no further.
            reserve = max(0, remaining_cash - target_bid)
            spendable = remaining_cash - reserve
        if target_bid is None and candidate.get("chollo"):
            speculative, label = chollo_bid(candidate)
            if chollo_bids < CHOLLO_MAX_BIDS and speculative <= remaining_cash:
                target_bid = speculative
                reserve = max(0, reserve - speculative)
                chollo_bids += 1
        if target_bid is None:
            # Below the SF floor — record as skipped only if it's borderline
            # interesting (price < 30M and SF > 200) to keep the message short.
            if candidate["sf"] > 200:
                skipped.append(
                    {
                        "player_id": candidate["player_id"],
                        "name": candidate["name"],
                        "kind": "tier_low",
                        "sf": candidate["sf"],
                        "reason": label,
                    }
                )
            continue
        affordable = remaining_cash if candidate.get("chollo") else spendable
        if target_bid <= 0 or target_bid > affordable:
            # Out-of-budget skip carries the SF + tier label so the summary
            # shows what a richer wallet would have grabbed (and so this skip
            # is visually distinct from a tier_low "irrelevant" skip).
            skipped.append(
                {
                    "player_id": candidate["player_id"],
                    "name": candidate["name"],
                    "kind": "no_cash",
                    "sf": candidate["sf"],
                    "tier_label": label,
                    "bid": target_bid,
                    "cash": remaining_cash,
                }
            )
            continue

        try:
            offer = biwenger.place_market_bid(
                player_id=candidate["player_id"], amount=target_bid
            )
        except requests.RequestException as exc:
            logger.warning(
                "Auto-bid request rejected — continuing.",
                extra={
                    "player_id": candidate["player_id"],
                    "player_name": candidate["name"],
                    "bid": target_bid,
                    "error": str(exc),
                },
            )
            skipped.append(
                {
                    "player_id": candidate["player_id"],
                    "name": candidate["name"],
                    "kind": "biwenger_reject",
                }
            )
            # Only a 4xx says it did not go in: otherwise its money may be taken.
            if exc.response is None or exc.response.status_code >= 500:
                remaining_cash -= target_bid
            continue

        placed.append(
            {
                "player_id": candidate["player_id"],
                "name": candidate["name"],
                "sf": candidate["sf"],
                "price": candidate["price"],
                "bid": target_bid,
                "tier_label": label,
                "offer_id": offer.get("id"),
            }
        )
        _log_bid(day, candidate, target_bid, offer, label=label)
        remaining_cash -= target_bid
        if clubs is not None and club is not None:
            clubs[club] += _would_start(candidate, squad_by_pos)

    _snapshot_market(
        day,
        market_players,
        candidates,
        placed,
        skipped,
        contenders=_contenders(ctx, candidates),
    )
    total_bid = sum(entry["bid"] for entry in placed)
    report = {
        "day": day,
        "placed": placed,
        "skipped": skipped,
        "total_bid": total_bid,
        "remaining_cash": remaining_cash,
        "prize": prize,
        "brief": brief or quiet_if_idle,
        "candidates": len(candidates),
    }
    held = hold_no_cash and any(e.get("kind") == "no_cash" for e in skipped)
    refused = any(e.get("kind") == "biwenger_reject" for e in skipped)
    silent = held or (quiet_if_idle and not placed and not refused)
    sent = 0 if silent else _maybe_notify(_format_telegram_text(**report))

    logger.info(
        "Auto-bid run finished.",
        extra={
            "day": day,
            "candidates": len(candidates),
            "placed": len(placed),
            "skipped": len(skipped),
            "total_bid": total_bid,
            "remaining_cash": remaining_cash,
        },
    )
    return {
        "sent": sent,
        "day": day,
        "candidates": len(candidates),
        "bid_count": len(placed),
        "skipped_count": len(skipped),
        "total_bid_eur": total_bid,
        "remaining_cash_eur": remaining_cash,
        "pending_prize_eur": prize,
        "bids": placed,
        **({"held": report} if held else {}),
    }
