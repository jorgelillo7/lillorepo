"""The Oráculo blend — one number, JP as the base.

Pure functions over rows already carrying `oraculo_points`, `oraculo_chance`
and `oraculo_lists` (see `logic/rows.py`). No I/O and no caller yet: this
module computes the projection, it does not decide who reads it.
"""

from bisect import bisect_left, bisect_right
from collections.abc import Iterable
from dataclasses import dataclass

from packages.biwenger_tools.api import config
from packages.biwenger_tools.api.logic.rows import oraculo_coverage
from packages.biwenger_tools.api.player_formatting import SCORE_SF
from packages.biwenger_tools.sdk.jp import get_predict_rate

# The eight Oráculo shortlists split in two: these six carry a real
# quality signal and feed the projection. `chollos` ranks value rather than
# quality (cheap players that score less) and `capitanes` is derived from
# the others (every 3-and-4-list player is on it) — both would double-count
# rather than add information, so both stay out.
QUALIFYING_LISTS = frozenset(
    {
        "goleadores",
        "asistentes",
        "porteros",
        "defensas",
        "centrocampistas",
        "delanteros",
    }
)


def _jp_sf(row: dict) -> int | None:
    return get_predict_rate(row.get("jp_player"), SCORE_SF)


@dataclass(frozen=True)
class ProjectionScale:
    """A percentile map between the two providers' scales.

    `oraculo` and `jp` are the matched, positively-scored population, each
    sorted ascending independently — a percentile in one sequence reads off
    the same-percentile value in the other. Plain data (two tuples): passed
    around instead of a closure, comparable in tests, picklable, and cheap to
    build once per request.
    """

    oraculo: tuple[float, ...]
    jp: tuple[float, ...]


def scale_from_pairs(
    pairs: Iterable[tuple[float | None, float | None]],
) -> ProjectionScale | None:
    """The percentile scale over `(oraculo points, JP SF)` pairs, or `None`.

    A pair counts only with a positive Oráculo reading and a JP projection: a
    zero reading is "not expected to play" and a missing JP is "not
    projected", and neither is a point of the range the two providers share.
    """
    kept = [
        (points, jp_sf) for points, jp_sf in pairs if points and points > 0 and jp_sf
    ]
    if not kept:
        return None
    return ProjectionScale(
        oraculo=tuple(sorted(points for points, _ in kept)),
        jp=tuple(sorted(jp_sf for _, jp_sf in kept)),
    )


def build_scale(rows: list) -> ProjectionScale | None:
    """The percentile scale over matched, positively-scored rows, or `None`.

    Replaces a single multiplier: the two providers are not proportional —
    Oráculo has a floor that a multiplier cannot see, so the same `k` either
    over- or under-converts depending on where in the range a player sits.
    A percentile map has no such assumption: a reading at rank N converts to
    whatever sits at rank N in the other provider's own range, immune to
    either one rescaling its numbers (the reason the conversion self-
    calibrates in the first place).
    """
    return scale_from_pairs(
        (row.get("oraculo_points"), _jp_sf(row))
        for row in rows
        if row.get("oraculo_matched")
    )


def equivalent_jp(scale: ProjectionScale, points: float) -> float:
    """The JP value at `points`' percentile in `scale`.

    Interpolates between neighbours rather than snapping to the nearest —
    snapping would quantise every player onto as many discrete values as the
    scale has entries and make ties out of players who differ. A reading
    outside the population clamps to the top/bottom JP value; it does not
    extrapolate. `bisect` keeps this O(log n) per player.
    """
    oraculo, jp = scale.oraculo, scale.jp
    if points <= oraculo[0]:
        return jp[0]
    if points >= oraculo[-1]:
        return jp[-1]
    lo = bisect_left(oraculo, points)
    hi = bisect_right(oraculo, points)
    if lo < hi:
        # `points` matches one or more entries exactly: any index in the
        # matching block keeps the mapping monotonic across its edges.
        return jp[(lo + hi - 1) // 2]
    span = oraculo[lo] - oraculo[lo - 1]
    fraction = (points - oraculo[lo - 1]) / span
    return jp[lo - 1] + fraction * (jp[lo] - jp[lo - 1])


# Short names for the tables and the lineup message, quality lists first.
LIST_LABELS = {
    "goleadores": "gol",
    "asistentes": "asis",
    "porteros": "por",
    "defensas": "def",
    "centrocampistas": "med",
    "delanteros": "del",
    "capitanes": "cap",
    "chollos": "chollo",
}


def list_labels(row: dict) -> str:
    """Every Oráculo list the player is on, abbreviated and `·`-joined — the
    quality lists first, then `capitanes` and `chollos`, which earn no star
    but say something else (who to captain, who is cheap)."""
    names = row.get("oraculo_lists") or []
    ordered = [n for n in LIST_LABELS if n in names]
    ordered += sorted(n for n in names if n not in LIST_LABELS)
    return "·".join(LIST_LABELS.get(n, n) for n in ordered)


def qualifying_lists(row: dict) -> list[str]:
    return sorted(
        name for name in row.get("oraculo_lists") or [] if name in QUALIFYING_LISTS
    )


def custom_prediction(
    row: dict,
    jp_sf: int,
    scale: ProjectionScale | None,
    *,
    blend_on: bool,
    weight: float | None = None,
) -> int:
    """The one number: JP as the base, Oráculo as a bounded nudge on top.

    `weight` is Oráculo's share; left out it is `config.ORACULO_W`. Only a
    backtest passes one.

    Falls straight back to `jp_sf` when there is nothing to blend with: the
    blend switched off for the whole read, this row carrying no Oráculo
    opinion at all, or no `scale` to convert Oráculo's range into JP's.
    """
    oraculo_points = row.get("oraculo_points")
    if (
        not blend_on
        or not row.get("oraculo_matched")
        or scale is None
        or oraculo_points is None
    ):
        return jp_sf

    equiv = equivalent_jp(scale, oraculo_points)
    share = config.ORACULO_W if weight is None else weight
    blended = jp_sf * (1 - share) + equiv * share

    # A plain weighted average drags outliers toward the population median
    # (a backup keeper at JP 12 blended to 37 purely for existing in the
    # feed) — bound the movement instead of trusting the average.
    max_move = jp_sf * config.ORACULO_MAX_MOVE
    blended = max(jp_sf - max_move, min(jp_sf + max_move, blended))

    # `chance` is a guard, not a bonus — the source number already has it
    # baked in (`expectedPoints == predictedPoints x chance`). Below the
    # floor, shrink the movement in proportion to how far below it the
    # chance is, rather than trusting an opinion built on a player who
    # probably will not play.
    chance = row.get("oraculo_chance")
    if chance is not None and chance < config.ORACULO_CHANCE_FLOOR:
        damping = max(chance, 0) / config.ORACULO_CHANCE_FLOOR
        blended = jp_sf + (blended - jp_sf) * damping

    n_qualifying = len(qualifying_lists(row))
    blended *= 1 + config.ORACULO_LIST_BONUS * min(n_qualifying, 3)

    return round(blended)


def global_scale(
    biwenger_players: dict, jp_index: dict, oraculo_index: dict
) -> ProjectionScale | None:
    """`build_scale` over the whole player population, not a table, or `None`
    when Oráculo has points for too few of them.

    That `None` is the one decision on whether this request blends at all:
    under `ORACULO_MIN_COVERAGE` of the players Jornada Perfecta projects,
    nobody is blended. Taken per table it left a squad on Jornada Perfecta
    alone beside a blended market or rival, and they are compared.

    The scale is a conversion between two providers' ranges, not a property
    of which 15 players happen to be in front of a reader — building it from
    a table let the same player blend to a different number depending on
    who shared his table. The import is function-local: `rows.py` already
    imports `oraculo_coverage` from here, and a module-level import back
    would make the two modules initialise each other.
    """
    from packages.biwenger_tools.api.logic.rows import build_row

    rows = [
        build_row(player, jp_index, oraculo_index)
        for player in biwenger_players.values()
    ]
    projected = [row for row in rows if _jp_sf(row) is not None]
    if oraculo_coverage(projected) < config.ORACULO_MIN_COVERAGE:
        return None
    return build_scale(rows)
