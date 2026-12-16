"""Every manager's cash and maximum bid, rebuilt from the league board.

The league hides balances, so nothing returns a rival's cash. Every movement
of money is on the board, though, and the starting balance is known — so cash
is the starting balance plus the signed sum of the season's movements.

Pure functions only: `actions.run_league_cash` does the reads and the sending.
Spec: `openspec/specs/biwenger_tools/league-cash/spec.md`.
"""

import json
from dataclasses import dataclass
from datetime import datetime
from html import escape
from typing import Any

from core.constants import MADRID_TZ
from packages.biwenger_tools.api.player_formatting import shown_score
from packages.biwenger_tools.sdk.biwenger import board_entry_key, superseded_by

SEASON_START_TYPE = "seasonStarted"

# Entry types that move money between a `from` and a `to`.
_TRANSFER_TYPES = frozenset({"transfer", "market", "adminTransfer"})

# `transfer` kinds seen so far: a plain sale or purchase, a clause, and an
# immediate sale to the market (no buyer, cash on the spot). Any other kind —
# an exchange is the likely one — is booked the same way but reported, since
# that is a guess.
_SEEN_TRANSFER_KINDS = frozenset({None, "clause", "immediateSale"})


@dataclass(frozen=True)
class CashBook:
    """Rebuilt cash per manager id, plus any money-carrying type it could not read."""

    cash: dict[int, int]
    unknown_types: frozenset[str]
    starting_balance: int = 0

    def cash_of(self, manager_id: int) -> int:
        """A manager with no movement this season is still at the start."""
        return self.cash.get(manager_id, self.starting_balance)


def _user_id(user) -> int | None:
    return int(user["id"]) if isinstance(user, dict) and user.get("id") else None


def season_entries(entries: list[dict]) -> list[dict]:
    """The entries dated at or after the latest season start, oldest first.

    Raises `ValueError` when the read never reached a season start: the
    rebuild would be missing the season's first movements.
    """
    starts = [e["date"] for e in entries if e.get("type") == SEASON_START_TYPE]
    if not starts:
        raise ValueError(
            f"The board read holds no {SEASON_START_TYPE} entry; "
            "it does not reach back to the start of the season."
        )
    season_start = max(starts)
    return sorted(
        (e for e in entries if e.get("date", 0) >= season_start),
        key=lambda e: e["date"],
    )


def _moves(entry: dict) -> int:
    content = entry.get("content")
    return len(content) if isinstance(content, list) else 0


def with_archive(live: list[dict], archived: list[dict]) -> tuple[list[dict], int]:
    """The live read plus the archived entries it no longer returns, and how many
    of those the rebuild uses (dated at or after the union's season start).

    The live read is deduped by `board_entry_key` (offset paging can repeat an
    entry across a page boundary) and otherwise kept whole: two identical
    moves minutes apart are real money twice. An archived entry is dropped
    when the live read holds it, when Biwenger later folded it into a live
    entry (`superseded_by`), or when another archived entry is that fold, with
    strictly more moves. Any order, since `season_entries` sorts.
    """
    live_unique: dict[str, dict] = {}
    for entry in live:
        live_unique.setdefault(board_entry_key(entry), entry)
    archived_unique: dict[str, dict] = {}
    for entry in archived:
        key = board_entry_key(entry)
        if key not in live_unique:
            archived_unique.setdefault(key, entry)
    live_entries = list(live_unique.values())
    candidates = list(archived_unique.values())

    def folded(entry: dict) -> bool:
        return any(superseded_by(entry, newer) for newer in live_entries) or any(
            other is not entry
            and _moves(other) > _moves(entry)
            and superseded_by(entry, other)
            for other in candidates
        )

    lost = [e for e in candidates if not folded(e)]
    entries = live_entries + lost
    starts = [e["date"] for e in entries if e.get("type") == SEASON_START_TYPE]
    since = max(starts, default=0)
    return entries, sum(1 for e in lost if e.get("date", 0) >= since)


def rebuild(entries: list[dict], starting_balance: int) -> CashBook:
    """Cash per manager from board `entries` (any order, any history depth)."""
    moves: dict[int, int] = {}
    rounds: dict[int, dict] = {}
    unknown: set[str] = set()
    loan_fees: dict[Any, int] = {}

    def add(user, amount) -> None:
        uid = _user_id(user)
        if uid is not None:
            moves[uid] = moves.get(uid, 0) + int(amount or 0)

    for entry in season_entries(entries):
        kind = entry.get("type")
        content: Any = entry.get("content")  # board JSON: shape depends on kind
        if kind in _TRANSFER_TYPES:
            for move in content or []:
                add(move.get("to"), -(move.get("amount") or 0))
                add(move.get("from"), move.get("amount"))
                if kind == "transfer" and move.get("type") not in _SEEN_TRANSFER_KINDS:
                    unknown.add(f"transfer:{move.get('type')}")
        elif kind == "loan":
            for move in content or []:
                fee = int(move.get("amount") or 0)
                add(move.get("to"), -fee)
                add(move.get("from"), fee)
                loan_fees[move.get("player")] = fee
        elif kind == "loanReturn":
            # The player goes back `from` the borrower, who gets the refund.
            for move in content or []:
                refund = int(move.get("refund") or 0)
                add(move.get("to"), -refund)
                add(move.get("from"), refund)
                if refund == 1 and loan_fees.get(move.get("player")) != 1:
                    # Only a refund of 1 on a fee of 1 has been seen: on any
                    # other fee it could be a yes/no flag instead of euros.
                    unknown.add("loanReturn:refund")
        elif kind == "clauseIncrement":
            # A negative amount is the 75 % refund of a lowered clause.
            for move in content or []:
                add(move.get("user"), -(move.get("amount") or 0))
        elif kind == "bonus":
            for move in content or []:
                add(move.get("user"), move.get("amount"))
        elif kind == "roundFinished":
            # A score correction republishes the whole round; the latest wins.
            round_id = ((content or {}).get("round") or {}).get("id")
            if round_id is None:
                unknown.add("roundFinished sin jornada")
            else:
                rounds[round_id] = content
        elif '"amount"' in json.dumps(content):
            # No other type has ever carried money; the first one that does
            # is named rather than guessed at.
            unknown.add(str(kind))

    for content in rounds.values():
        for result in content.get("results") or []:
            add(result.get("user"), result.get("bonus"))

    cash = {uid: starting_balance + delta for uid, delta in moves.items()}
    return CashBook(cash, frozenset(unknown), starting_balance)


def squad_value(squad: list[dict], players: dict) -> int:
    """Sum of today's catalogue prices over a squad; unknown players count 0."""
    return sum(int((players.get(p.get("id")) or {}).get("price") or 0) for p in squad)


# Lowering a raised clause refunds this share of what went in, on the spot
# (`clauseDecrement = 75`): money a rival can turn back into cash any day.
CLAUSE_REFUND_PERCENT = 75


def in_clauses(squad: list[dict]) -> int:
    """What a manager has put into raising the clauses of the squad he holds."""
    return sum(int((p.get("owner") or {}).get("invested") or 0) for p in squad)


def recoverable(invested: int) -> int:
    """The part of `invested` a manager gets back by lowering the clauses."""
    return invested * CLAUSE_REFUND_PERCENT // 100


def max_bid(cash: int, squad_value: int) -> int:
    """`maximumBid = quarterTeam`: cash plus a quarter of the squad's value."""
    return cash + squad_value // 4


def _eur(amount: int) -> str:
    return f"{amount:,} €".replace(",", ".")


def notes(
    unknown_types: frozenset[str],
    rebuilt_mine: int,
    real_mine: int,
    lost: int | None = 0,
    public: bool = False,
) -> list[str]:
    """The lines that say how far the figures can be trusted, in Spanish.

    `lost` is how many archived entries the live board no longer returns;
    None when the archive could not be read. `public` words them for a league
    member: the self-check is on the owner's balance, which they never show.
    """
    lines = []
    if rebuilt_mine == real_mine:
        lines.append(
            "✅ El saldo reconstruido de control cuadra con Biwenger."
            if public
            else "✅ Tu saldo reconstruido cuadra con Biwenger."
        )
    elif public:
        lines.append(
            "⚠️ El saldo reconstruido de control no cuadra con Biwenger: "
            "las cifras pueden ir desviadas."
        )
    else:
        lines.append(
            f"⚠️ Tu saldo reconstruido ({_eur(rebuilt_mine)}) no cuadra "
            f"con el real ({_eur(real_mine)})."
        )
    if unknown_types:
        lines.append(
            f"⚠️ Movimientos desconocidos ({', '.join(sorted(unknown_types))}): "
            "las cifras pueden estar mal."
        )
    if lost is None:
        lines.append(
            "⚠️ No se pudo leer el archivo del tablón: solo cuenta lo que "
            "Biwenger devuelve hoy."
        )
    elif lost:
        lines.append(
            f"⚠️ Biwenger ya no devuelve {lost} "
            f"movimiento{'s' if lost != 1 else ''} de la temporada; "
            "salen del archivo."
        )
    lines.append("Puja máx. = saldo + ¼ de la plantilla, sin restar pujas pendientes.")
    lines.append(
        "En cláusulas = lo metido en subirlas; bajándolas se recupera el 75 %."
        if public
        else "En cláusulas = lo metido en subirlas; bajándolas recupera el 75 %, "
        "y eso ya cuenta para quién llega a tus cláusulas."
    )
    return lines


def ranked(rows: list[dict]) -> list[dict]:
    """Rows ordered by maximum bid, highest first."""
    return sorted(rows, key=lambda r: r["max_bid"], reverse=True)


@dataclass(frozen=True)
class Reach:
    """Who can pay a clause: from cash alone, or only by going negative."""

    by_cash: tuple[dict, ...] = ()
    by_max_bid: tuple[dict, ...] = ()

    @property
    def anyone(self) -> bool:
        return bool(self.by_cash or self.by_max_bid)


def reach(clause: int, rivals: list[dict]) -> Reach:
    """Split `rivals` (`name`, `cash`, `max_bid`, optional `recoverable`) by
    how they could pay `clause`.

    Cash counts what a rival gets back by lowering his own clauses, since he
    can do it the same minute. Paying past that leaves him negative, which
    costs him the round if it lasts to the kickoff — a real but lesser threat.
    """
    if not clause:
        return Reach()

    def liquid(r: dict) -> int:
        return r["cash"] + int(r.get("recoverable") or 0)

    by_cash = tuple(r for r in rivals if liquid(r) >= clause)
    by_max_bid = tuple(r for r in rivals if liquid(r) < clause <= r["max_bid"])
    return Reach(by_cash, by_max_bid)


def exposed(rows: list[dict], n: int) -> list[dict]:
    """The `n` rows with the best shown projection; unprojected rows last out."""
    scored = [r for r in rows if shown_score(r) is not None]
    return sorted(scored, key=lambda r: shown_score(r) or 0, reverse=True)[:n]


def _names(rivals: tuple[dict, ...]) -> str:
    return ", ".join(
        escape(r["name"]) + (" (pacto)" if r.get("pacted") else "") for r in rivals
    )


def exposure_rows(rows: list[dict], rivals: list[dict]) -> list[dict]:
    """For each squad row: its shown projection, market value, clause, how many rivals
    reach it from cash and how many only by going negative, and its lock
    (`None` when open)."""
    out = []
    for row in rows:
        clause = row.get("clause_value") or 0
        who = reach(clause, rivals)
        out.append(
            {
                "name": row["name"],
                "projection": shown_score(row),
                "value": int(row.get("price") or 0),
                "clause": clause,
                "by_cash": len(who.by_cash),
                "by_max_bid": len(who.by_max_bid),
                "locked_until": row.get("clause_locked_until"),
            }
        )
    return out


MOVEMENTS_WINDOW_S = 24 * 3600
_MOVEMENT_TYPES = frozenset(
    {"transfer", "market", "adminTransfer", "clauseIncrement", "loan", "loanReturn"}
)


def _who(user) -> str:
    return escape((user or {}).get("name") or "?")


def _movement_line(kind: str, move: dict, players: dict) -> str | None:
    """One Telegram HTML line for a board item, or None for a shape not listed."""
    player = escape(
        ((players.get(move.get("player")) or {}).get("name"))
        or f"#{move.get('player')}"
    )
    amount = _eur(abs(int(move.get("amount") or 0)))
    seller, buyer = move.get("from"), move.get("to")
    if kind == "clauseIncrement":
        if int(move.get("amount") or 0) < 0:
            who = _who(move.get("user"))
            return f"🔓 {who} baja la cláusula de {player} · recupera {amount}"
        return (
            f"🔒 {_who(move.get('user'))} blinda a {player} · +{amount}"
            f" (cláusula {_eur(int(move.get('releaseClause') or 0))})"
        )
    if kind == "loan":
        return f"🔁 {_who(seller)} cede a {player} a {_who(buyer)} · {amount}"
    if kind == "loanReturn":
        return f"↩️ {player} vuelve de su cesión en {_who(seller)} a {_who(buyer)}"
    if move.get("type") == "clause":
        return f"🎯 {_who(buyer)} clausula a {player} de {_who(seller)} · {amount}"
    if move.get("type") == "immediateSale":
        return f"⚡ {_who(seller)} vende {player} en venta inmediata · {amount}"
    if kind == "adminTransfer":
        target = f"a {_who(buyer)}" if buyer else f"desde {_who(seller)}"
        return f"🛠️ Admin: {player} {target} · {amount}"
    if seller and buyer:
        return f"🤝 {_who(seller)} vende {player} a {_who(buyer)} · {amount}"
    if buyer:
        return f"🛒 {_who(buyer)} ficha a {player} del mercado · {amount}"
    if seller:
        return f"💸 {_who(seller)} vende {player} al mercado · {amount}"
    return None


def movements(entries: list[dict], now: float, players: dict) -> list[dict]:
    """Board movements of the last `MOVEMENTS_WINDOW_S`, newest first:
    `{date, line}`. Trades, loans, clausulazos and clause raises only."""
    since = now - MOVEMENTS_WINDOW_S
    out = []
    for entry in entries:
        if entry.get("type") not in _MOVEMENT_TYPES or entry.get("date", 0) < since:
            continue
        for move in entry.get("content") or []:
            line = _movement_line(entry["type"], move, players)
            if line:
                out.append({"date": entry["date"], "line": line})
    return sorted(out, key=lambda m: -m["date"])


def render_movements(items: list[dict]) -> str:
    """The `/movimientos` message."""
    if not items:
        return "📋 <b>Movimientos · últimas 24 h</b>\n\nSin movimientos."

    def when(m: dict) -> str:
        return datetime.fromtimestamp(m["date"], MADRID_TZ).strftime("%d/%m %H:%M")

    lines = [f"{when(m)} · {m['line']}" for m in items]
    return "📋 <b>Movimientos · últimas 24 h</b>\n\n" + "\n".join(lines)


def round_prize(round_league_data: dict, manager_id: int) -> int:
    """What a round pays a manager: `bonusPoint` (75 k) times the points of the
    manager in the mirror position — the last is paid the winner's points, the
    second-last the runner-up's. From `get_round_league()`; a manager who
    fielded nothing is not ranked. On a tie the lower mirror counts, and
    bonuses on top (the ideal eleven) are left out, so it never overstates.
    Checked against round 11 to the euro."""
    league = round_league_data.get("league") or {}
    bonus = int((league.get("settings") or {}).get("bonusPoint") or 0)
    scores = {
        int(s["id"]): s["lineup"]["points"]
        for s in league.get("standings") or []
        if (s.get("lineup") or {}).get("points") is not None
    }
    mine = scores.get(int(manager_id))
    if mine is None or not bonus:
        return 0
    ranked = sorted(scores.values(), reverse=True)
    positions = [i for i, pts in enumerate(ranked) if pts == mine]
    mirror = min(ranked[len(ranked) - 1 - i] for i in positions)
    return bonus * mirror


def round_paid(entries: list[dict], round_id: int) -> bool:
    """Whether the board already carries the round's `roundFinished` entry,
    the one that pays it."""
    return any(
        e.get("type") == "roundFinished"
        and ((e.get("content") or {}).get("round") or {}).get("id") == round_id
        for e in entries
    )
