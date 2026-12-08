"""Where every squad stands: team value and projected points, ranked.

Two questions the league argues about all season, not just in August. The draft
post-mortem asks them of the fifteen players each manager drafted; this asks
them of whatever they own today, which after the first clausulazo is not the
same squad at all.

Shared so the two callers differ only in where the squads come from:

- `rank` and `render` take a `{manager: {value, projection, ...}}` map and know
  nothing about drafts, prices or Biwenger.
- `collect` builds that map from the live league — seven squad reads plus the
  competition payload and one Jornada Perfecta fetch.

`gain` is optional on purpose. Right after the draft "what it cost against what
it is worth" is the interesting number; a month later nobody remembers what a
squad cost, because half of it arrived by clause.
"""

import time
from html import escape

from core.sdk.telegram import TELEGRAM_MAX_MESSAGE_LENGTH
from core.utils import get_logger
from packages.biwenger_tools.api import config
from packages.biwenger_tools.api.logic import (
    board_archive_store,
    draft,
    eleven,
    league_cash,
)
from packages.biwenger_tools.api.logic.lineup import DEF, FWD, GK, MID, xi_snapshot
from packages.biwenger_tools.api.logic.rows import build_squad_rows
from packages.biwenger_tools.api.player_formatting import shown_score

logger = get_logger(__name__)


def _eur(amount) -> str:
    return f"{(amount or 0) / 1_000_000:.2f}M".replace(".", ",")


def _thousands(number) -> str:
    return f"{number:,}".replace(",", ".")


def collect_with_squads(ctx) -> tuple[dict, dict]:
    """`(summary, squads)`: `summary` is `{manager: {value, projection, eleven,
    size}}` for every squad in the league — `projection` sums every player,
    `eleven` only the best eleven the squad can field, the one that scores, and
    is 0 when it cannot field one — and `squads` is `{manager: {manager_id,
    rows}}`, the rows each measurement was made from, with their clauses.

    One squad read per manager for both, so what is built on the rows pays for
    no second round-trip. Reuses the caller's context for the same reason.
    """
    managers = ctx.biwenger.get_league_users(
        config.LEAGUE_DATA_URL, config.NON_PLAYING_MEMBER_IDS
    )
    out = {}
    squads = {}
    for manager_id, name in managers.items():
        squad = ctx.biwenger.get_manager_squad(config.USER_SQUAD_URL, manager_id)
        rows = build_squad_rows(
            squad,
            ctx.biwenger_players,
            ctx.jp_index,
            ctx.oraculo_index,
            include_clause=True,
            oraculo_scale=ctx.oraculo_scale,
        )
        best = xi_snapshot(rows)
        out[name] = {
            "manager_id": manager_id,
            "value": sum(r.get("price") or 0 for r in rows),
            "projection": sum(shown_score(r) or 0 for r in rows),
            "eleven": best["total_sf"] if best else 0,
            "size": len(rows),
        }
        squads[name] = {"manager_id": manager_id, "rows": rows}
        logger.info("Squad measured.", extra={"manager": name, "size": len(rows)})
    return out, squads


def collect(ctx) -> dict:
    """`collect_with_squads`' summary alone."""
    return collect_with_squads(ctx)[0]


# A squad read per manager is nine requests against a budget the whole league
# shares, and this hangs off a button. Repeat taps within the window reuse the
# answer instead of re-asking Biwenger the same question.
_CACHE_TTL_SECONDS = 300
_cache: tuple[float, dict, dict] | None = None


def collect_cached(ctx) -> dict:
    """`collect`, but at most once every few minutes."""
    global _cache
    now = time.monotonic()
    if _cache and now - _cache[0] < _CACHE_TTL_SECONDS:
        logger.info("League comparison served from cache.")
        return _cache[1]
    summary, squads = collect_with_squads(ctx)
    _cache = (now, summary, squads)
    return summary


def cached_squads() -> dict:
    """The squads behind the last cached comparison (`collect_with_squads`'
    second half), or `{}` when nothing is cached."""
    return _cache[2] if _cache else {}


def reset_cache() -> None:
    """Drop the cached comparison. Tests and the local runner call this."""
    global _cache
    _cache = None


def rank(summary: dict, key: str) -> list:
    """Managers ordered by `key`, best first."""
    return sorted(summary, key=lambda m: -summary[m].get(key, 0))


def render(summary: dict, title: str, note: str = "") -> str:
    """The two rankings as one Telegram message.

    Value and projection get equal billing and no combined score: they answer
    different questions, and merging them needs a weighting that would be
    invented rather than measured.
    """
    has_gain = any("gain" in record for record in summary.values())
    value_rows = "\n".join(
        f"{i}. <b>{escape(m)}</b> — {_eur(summary[m]['value'])}"
        + (f" ({_eur(summary[m]['gain'])} sobre lo que pagó)" if has_gain else "")
        for i, m in enumerate(rank(summary, "gain" if has_gain else "value"), 1)
    )
    # Only the eleven scores; a whole-squad sum rewards the longest bench.
    # The draft post-mortem has no eleven and ranks the fifteen it drafted.
    by_eleven = all("eleven" in record for record in summary.values())
    if by_eleven:
        projection_rows = "\n".join(
            f"{i}. <b>{escape(m)}</b> — {_thousands(summary[m]['eleven'])} SF "
            f"<i>(plantilla {_thousands(summary[m]['projection'])}, "
            f"{summary[m].get('size', 0)} jug.)</i>"
            for i, m in enumerate(rank(summary, "eleven"), 1)
        )
    else:
        projection_rows = "\n".join(
            f"{i}. <b>{escape(m)}</b> — {_thousands(summary[m]['projection'])} SF"
            for i, m in enumerate(rank(summary, "projection"), 1)
        )
    projection_heading = (
        "📈 <b>Quién proyecta más</b> · mejor once"
        if by_eleven
        else "📈 <b>Quién proyecta más</b>"
    )
    heading = (
        "💰 <b>Quién compró mejor</b>" if has_gain else "💰 <b>Equipo más caro</b>"
    )
    body = (
        f"{title}\n\n{heading}\n{value_rows}\n\n{projection_heading}\n{projection_rows}"
    )
    return f"{body}\n\n<i>{note}</i>" if note else body


# ---------------------------------------------------------------------------
# The season so far: who has really scored, and what their clauses cost
# ---------------------------------------------------------------------------

LINE_NAMES = {GK: "porteros", DEF: "defensas", MID: "medios", FWD: "delanteros"}
_LINE_LABELS = {GK: "POR", DEF: "DEF", MID: "MED", FWD: "DEL"}

# Games a player needs before his average is a form and not an afternoon.
MIN_GAMES_FOR_FREE_LIST = 6

MESSAGE_LIMIT = TELEGRAM_MAX_MESSAGE_LENGTH

# Biwenger's catalogue status, as the owner's chat reads it.
_STATUS_ES = {
    "injured": "lesionado",
    "doubt": "duda",
    "sanctioned": "sancionado",
    "warned": "apercibido",
    "discarded": "descartado",
}


def _ppg(row: dict) -> float:
    return row.get("points_per_game") or 0.0


def season_eleven(rows: list) -> dict | None:
    """`{formation, players, total}` for the legal eleven with the highest sum
    of season points per game (SofaScore, from the catalogue), or `None` when
    the squad cannot field one. A player with no games has no average and
    counts 0."""
    best = eleven.best_eleven(rows, _ppg, lambda r: r.get("position_id"))
    if best is None:
        return None
    return {
        "formation": best.formation,
        "players": best.players,
        "total": sum(_ppg(r) for r in best.players),
    }


def weakest_line(players: list) -> tuple[int, float]:
    """`(position id, mean points per game)` of the outfield line of `players`
    whose starters average the lowest. The mean, not the sum: a formation with
    one forward would otherwise always call the attack its weakest. The keeper
    is left out: one player is not a line, and he cannot be compared with one."""
    by_line: dict[int, list[float]] = {}
    for row in players:
        if row["position_id"] == GK:
            continue
        by_line.setdefault(row["position_id"], []).append(_ppg(row))
    means = {line: sum(v) / len(v) for line, v in by_line.items()}
    line = min(means, key=lambda k: means[k])
    return line, means[line]


def clause_reach(row: dict, rivals: list | None) -> dict:
    """`{ratio, payers}` for one player: his clause over his market value, and
    how many of `rivals` (`league_cash.reach` rows, the owner left out by the
    caller) could pay it from cash. `ratio` is `None` without a clause or a
    price; `payers` is `None` without a clause or without cash figures — not
    knowing is not "nobody"."""
    clause = row.get("clause_value") or 0
    price = row.get("price") or 0
    return {
        "ratio": clause / price if clause and price else None,
        "payers": (
            len(league_cash.reach(clause, rivals).by_cash)
            if clause and rivals is not None
            else None
        ),
    }


def _rival(name: str, cash: int, rows: list) -> dict:
    invested = sum(r.get("clause_invested") or 0 for r in rows)
    return {
        "name": name,
        "cash": cash,
        "recoverable": league_cash.recoverable(invested),
        "max_bid": league_cash.max_bid(cash, sum(r.get("price") or 0 for r in rows)),
    }


def _unowned(catalogue: dict, owned: set, limit: int) -> list[dict]:
    free = []
    for pid, player in catalogue.items():
        games = (player.get("playedHome") or 0) + (player.get("playedAway") or 0)
        if (
            pid in owned
            or player.get("position") not in LINE_NAMES
            or games < MIN_GAMES_FOR_FREE_LIST
            or player.get("points") is None
        ):
            continue
        free.append(
            {
                "name": player.get("name") or "?",
                "position": player["position"],
                "price": player.get("price") or 0,
                "ppg": player["points"] / games,
                "games": games,
                "status": player.get("status"),
            }
        )
    free.sort(key=lambda p: -p["ppg"])
    return free[:limit]


def season_report(
    squads: dict, catalogue: dict, cash: dict | None, free_limit: int = 10
) -> dict:
    """`{managers, free}`: each manager's best eleven by season points per game
    (`season_eleven`) with its weakest line and each starter's `clause_reach`,
    best first, and the best unowned players by points per game among those
    with `MIN_GAMES_FOR_FREE_LIST` games.

    `cash` is `{manager id: cash}`, or `None` when it could not be rebuilt, in
    which case no starter has a payer count. Only reads what `collect_with_
    squads` already read; the catalogue is the context's.
    """
    rivals = (
        {
            squad["manager_id"]: _rival(name, cash[squad["manager_id"]], squad["rows"])
            for name, squad in squads.items()
            if squad["manager_id"] in cash
        }
        if cash is not None
        else None
    )
    managers, owned = [], set()
    for name, squad in squads.items():
        owned |= {r["bw_id"] for r in squad["rows"]}
        best = season_eleven(squad["rows"])
        if best is None:
            continue
        others = (
            [r for mid, r in rivals.items() if mid != squad["manager_id"]]
            if rivals is not None
            else None
        )
        line, mean = weakest_line(best["players"])
        managers.append(
            {
                "name": name,
                "formation": best["formation"],
                "total": best["total"],
                "weakest": {"position": line, "mean": mean},
                "starters": [
                    {
                        "name": r["name"],
                        "position": r["position_id"],
                        "ppg": _ppg(r),
                        **clause_reach(r, others),
                    }
                    for r in best["players"]
                ],
            }
        )
    managers.sort(key=lambda m: -m["total"])
    return {"managers": managers, "free": _unowned(catalogue, owned, free_limit)}


def archived_cash(season: str, manager_ids) -> dict | None:
    """`{manager id: cash}` rebuilt from the season's board archive in
    Firestore alone, or `None` when it cannot be read or does not reach the
    season's start. No Biwenger request: it can trail the live board by what
    the scraper has not archived yet."""
    try:
        book = league_cash.rebuild(
            board_archive_store.load(season), draft.DEFAULT_BUDGET
        )
    except Exception:
        logger.exception("Board archive unusable — no cash for the season view.")
        return None
    return {mid: book.cash_of(mid) for mid in manager_ids}


def _num(value: float, digits: int = 1) -> str:
    return f"{value:.{digits}f}".replace(".", ",")


def _payers_text(count: int) -> str:
    if count == 0:
        return "nadie la paga"
    return "1 la paga" if count == 1 else f"{count} la pagan"


def _manager_block(entry: dict, with_payers: bool) -> str:
    weakest = entry["weakest"]
    lines = [
        f"<b>{escape(entry['name'])}</b> — {entry['formation']} · "
        f"{_num(entry['total'])} pts/partido",
        f"Línea más floja: {LINE_NAMES[weakest['position']]} "
        f"({_num(weakest['mean'])} de media)",
    ]
    for s in sorted(entry["starters"], key=lambda s: (s["position"], -s["ppg"])):
        text = f"{_LINE_LABELS[s['position']]} {escape(s['name'])} {_num(s['ppg'])}"
        if s["ratio"] is not None:
            text += f" · cláusula {_num(s['ratio'])}×"
            if with_payers and s["payers"] is not None:
                text += f" · {_payers_text(s['payers'])}"
        lines.append(text)
    return "\n".join(lines)


def _free_block(free: list) -> str:
    rows = [
        f"{_LINE_LABELS[p['position']]} {escape(p['name'])} · "
        f"{_num(p['price'] / 1_000_000)}M · {_num(p['ppg'])} pts/partido "
        f"({p['games']} pj)"
        + (
            f" · {escape(_STATUS_ES.get(p['status'], str(p['status'])))}"
            if p["status"] not in (None, "ok")
            else ""
        )
        for p in free
    ]
    return "🆓 <b>Libres con mejor media</b>\n" + "\n".join(rows)


def render_season(report: dict, title: str, note: str = "") -> list[str]:
    """The season view as Telegram messages, each within `MESSAGE_LIMIT`:
    one block per manager, then the unowned. Blocks are never split across
    messages. Without cash figures it says so instead of showing payer counts.
    """
    with_payers = any(
        s["payers"] is not None for m in report["managers"] for s in m["starters"]
    )
    head = title
    if not with_payers:
        head += "\n<i>Sin caja de los rivales: se omite cuántos pueden pagar.</i>"
    if note:
        head += f"\n<i>{note}</i>"
    blocks = [head] + [_manager_block(m, with_payers) for m in report["managers"]]
    if report["free"]:
        blocks.append(_free_block(report["free"]))
    messages: list[str] = []
    current = ""
    for block in blocks:
        joined = f"{current}\n\n{block}" if current else block
        if current and len(joined) > MESSAGE_LIMIT:
            messages.append(current)
            current = block
        else:
            current = joined
    if current:
        messages.append(current)
    return messages
