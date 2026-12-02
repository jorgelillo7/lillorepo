"""When paying a rival's clause is worth it. Pure.

A clause target must pass all of: his clause is at most `CLAUSE_MAX_VALUE_RATIO`
times his value today (`LEADER_MAX_VALUE_RATIO` when the seller leads the
league, whose lead the money would feed); he starts in our best eleven once
signed; and what our eleven gains, in projected points with its captain, per
million of the clause clears `CLAUSE_MIN_GAIN_PER_M`. A clause paid well above
value hands the difference to a rival the day it is paid.

Shared by `/recomendar`, `/emergencia` and the pre-freeze proposal
(`clause_offence`). Spec: `openspec/specs/biwenger_tools/clausulazo-recommendations`.
"""

import time

from packages.biwenger_tools.api import config
from packages.biwenger_tools.api.logic import lineup


def ratio(row: dict) -> float | None:
    """Clause over today's value, or `None` when either is unknown."""
    price = int(row.get("price") or 0)
    clause = int(row.get("clause_value") or 0)
    if price <= 0 or clause <= 0:
        return None
    return clause / price


def ratio_ok(row: dict, leader: int | None) -> bool:
    """Whether the clause is close enough to his value, tighter for the leader."""
    r = ratio(row)
    if r is None:
        return False
    cap = (
        config.LEADER_MAX_VALUE_RATIO
        if leader is not None and row.get("owner_user_id") == leader
        else config.CLAUSE_MAX_VALUE_RATIO
    )
    return r <= cap


def _value(rows: list[dict]) -> tuple[int, set]:
    """The best eleven's projection plus its captain's, and its starter ids."""
    result = lineup.solve_lineup([dict(r) for r in rows])
    if not result:
        return 0, set()
    return (
        result["total_sf"] + (result.get("captain_sf") or 0),
        {r["bw_id"] for r, _ in result["starters"]},
    )


def passing(
    mine: list[dict],
    candidates: list[dict],
    leader_id: int | None,
    *,
    deadline: float | None = None,
) -> list[dict]:
    """The candidates that pass every rail, best gain per million first. Each
    comes back as a copy carrying `clause_ratio`, `clause_gain` and
    `clause_gain_per_m`. Candidates are solved best projection first; past
    `deadline` (monotonic) the rest are not judged."""
    base, _ = _value(mine)
    cheap_first = [c for c in candidates if ratio_ok(c, leader_id)]
    cheap_first.sort(key=lineup.projected_sf, reverse=True)
    out = []
    for cand in cheap_first:
        if deadline is not None and time.monotonic() > deadline:
            break
        total, starters = _value(mine + [cand])
        if cand["bw_id"] not in starters:
            continue
        gain = total - base
        per_m = gain / (int(cand["clause_value"]) / 1_000_000)
        if per_m < config.CLAUSE_MIN_GAIN_PER_M:
            continue
        out.append(
            {
                **cand,
                "clause_ratio": ratio(cand),
                "clause_gain": gain,
                "clause_gain_per_m": round(per_m, 1),
            }
        )
    return sorted(out, key=lambda c: -c["clause_gain_per_m"])


def leader_id(standings) -> int | None:
    """The manager in first place, or `None` when the standings are unreadable."""
    if not isinstance(standings, list):
        return None
    ranked = [s for s in standings if isinstance(s, dict) and s.get("id") is not None]
    if not ranked:
        return None
    return int(min(ranked, key=lambda s: s.get("position") or 99)["id"])
