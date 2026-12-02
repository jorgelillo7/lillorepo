"""A projection far from what the player has actually done. Pure.

Compares each player's rank by projection with his rank by points per game
across the rows given, and flags a gap of `GAP` or more. Ranks, not values:
the catalogue's points are not established to be in the league's scoring, so
only their order is trusted. Spec: `openspec/specs/biwenger_tools/daily-digest`.
"""

from html import escape

from packages.biwenger_tools.api.player_formatting import shown_score

# Games played before points per game say anything.
MIN_GAMES = 5
# Share of the population between the two ranks that makes a flag.
GAP = 0.5
# Fewer comparable rows than this and a rank means little.
_MIN_POPULATION = 8


def _percentiles(values: list[float]) -> list[float]:
    """Each value's rank as a share of the population, ties averaged."""
    order = sorted(values)
    top = max(len(values) - 1, 1)
    return [(order.index(v) + (order.count(v) - 1) / 2) / top for v in values]


def comparable(row: dict) -> bool:
    """Enough games, a points-per-game figure and a projection."""
    return (
        (row.get("games") or 0) >= MIN_GAMES
        and row.get("points_per_game") is not None
        and (shown_score(row) or 0) > 0
    )


def flags(rows: list[dict], ids: set, gap: float = GAP) -> list[dict]:
    """`[{bw_id, name, sf, points_per_game, direction}]` for the players in
    `ids` whose projection rank and output rank differ by `gap` or more:
    `over` when the projection is the higher, `under` when it is the lower."""
    population = [r for r in rows if comparable(r)]
    if len(population) < _MIN_POPULATION:
        return []
    projected = _percentiles([float(shown_score(r) or 0) for r in population])
    output = _percentiles([float(r["points_per_game"]) for r in population])
    out = []
    for row, p, o in zip(population, projected, output):
        if row.get("bw_id") not in ids or abs(p - o) < gap:
            continue
        out.append(
            {
                "bw_id": row.get("bw_id"),
                "name": row.get("name"),
                "sf": shown_score(row) or 0,
                "points_per_game": row["points_per_game"],
                "direction": "over" if p > o else "under",
            }
        )
    return sorted(out, key=lambda f: -(f["sf"]))


def message(found: list[dict]) -> str | None:
    """The Telegram note, or `None` when nothing is flagged."""
    if not found:
        return None
    lines = [
        "🔎 <b>Proyección vs puntos reales</b> "
        "<i>(comprobación, no cambia ninguna decisión)</i>"
    ]
    for f in found:
        verdict = (
            "proyecta mucho más de lo que puntúa"
            if f["direction"] == "over"
            else "puntúa mucho más de lo que proyecta"
        )
        lines.append(
            f"• {escape(str(f['name']))} — SF {f['sf']}, "
            f"{f['points_per_game']:.1f} pts/partido: {verdict}"
        )
    return "\n".join(lines)
