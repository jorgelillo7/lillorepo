"""The morning's "Cláusulas" summary: which of the owner's starters can be
claused soon, who could pay, and which clauses to raise or lower by hand.

A narrow defence. Raising a clause costs its amount and lowering it refunds
75 %, so protecting everybody is paying a quarter of a wall nobody was going
to climb. Only the stars a rival can pay from cash are worth raising, before
the freeze; once clauses are frozen the money can come back.

Pure, and it raises nothing: the owner does it in the app.
"""

from datetime import datetime
from html import escape

from core.constants import MADRID_TZ
from packages.biwenger_tools.api.logic import league_cash
from packages.biwenger_tools.api.player_formatting import short_position, shown_score

WINDOW_S = 24 * 3600
# How many of the best starters count as stars worth paying to protect.
STARS = 3
# Recommended raises are rounded up to this.
_STEP = 10_000


def payable_soon(rows: list[dict], now: float, within: float = WINDOW_S) -> list[dict]:
    """Rows with a clause that is open, or whose lock ends within `within`."""
    return [
        r
        for r in rows
        if r.get("clause_value") and (r.get("clause_locked_until") or 0) <= now + within
    ]


def raised(rows: list[dict]) -> list[dict]:
    """Rows whose clause the owner has put money into."""
    return [r for r in rows if r.get("clause_invested")]


def frozen(now: float, freeze_at: datetime | None, kickoff: datetime | None) -> bool:
    """Whether clauses are frozen now: from `freeze_at` to the round's kick-off."""
    return bool(
        freeze_at and kickoff and freeze_at.timestamp() <= now < kickoff.timestamp()
    )


def stars(rows: list[dict], starters: set, n: int = STARS) -> set:
    """Ids of the `n` best-projected starters."""
    in_eleven = [r for r in rows if r.get("bw_id") in starters]
    best = sorted(in_eleven, key=lambda r: shown_score(r) or 0, reverse=True)[:n]
    return {r["bw_id"] for r in best}


def raise_to(clause: int, rivals: list[dict]) -> int | None:
    """The clause that no rival outside the pact reaches from cash, rounded
    up, or `None` when none of them reaches the current one."""
    threats = [
        r for r in league_cash.reach(clause, rivals).by_cash if not r.get("pacted")
    ]
    if not threats:
        return None
    richest = max(r["cash"] + int(r.get("recoverable") or 0) for r in threats)
    return (richest // _STEP + 1) * _STEP


def _when(moment: datetime) -> str:
    return moment.astimezone(MADRID_TZ).strftime("%d/%m %H:%M")


def _player_line(row: dict, rivals: list[dict], now: float) -> str:
    clause = int(row["clause_value"])
    who = league_cash.reach(clause, rivals)
    value = int(row.get("price") or 0)
    ratio = f" · {clause / value:.2f}× valor" if value else ""
    by_cash = league_cash._names(who.by_cash) if who.by_cash else "nadie"
    more = f" · {len(who.by_max_bid)} más con puja máx." if who.by_max_bid else ""
    lock = row.get("clause_locked_until")
    opens = (
        f" · abre el {_when(datetime.fromtimestamp(lock, MADRID_TZ))}"
        if lock and lock > now
        else ""
    )
    return (
        f"• <b>{escape(row['name'])}</b> ({short_position(row.get('position_id'))})"
        f" · {league_cash._eur(clause)}{ratio}{opens}\n"
        f"   Con saldo: {by_cash}{more}"
    )


def _raise_line(row: dict, target: int, my_cash: int | None, before: str) -> str:
    delta = target - int(row["clause_value"])
    line = (
        f"⬆️ Sube <b>{escape(row['name'])}</b> +{league_cash._eur(delta)} "
        f"(hasta {league_cash._eur(target)}){before}: nadie llega con saldo"
    )
    if my_cash is not None and delta > my_cash:
        line += f". No te alcanza: tienes {league_cash._eur(my_cash)}"
    return line


def summary(
    rows: list[dict],
    rivals: list[dict],
    starters: set,
    now: float,
    *,
    my_cash: int | None = None,
    freeze_at: datetime | None = None,
    kickoff: datetime | None = None,
) -> str | None:
    """Telegram HTML, or `None` when there is nothing to say.

    One block per starter whose clause can be paid soon: the clause, its
    ratio to his value, who reaches it from cash and how many more only by
    going negative. Then what to do: raise the stars a rival outside the pact
    reaches from cash to just past the richest of them; while clauses are
    frozen, lower what was raised. Bench players are left out: one taken by a
    clause pays his clause, usually above his value.
    """
    is_frozen = frozen(now, freeze_at, kickoff)
    soon = sorted(
        (r for r in payable_soon(rows, now) if r.get("bw_id") in starters),
        key=lambda r: shown_score(r) or 0,
        reverse=True,
    )
    lower = raised(rows) if is_frozen else []
    if not soon and not lower:
        return None

    if is_frozen and kickoff:
        head = f"congeladas hasta el {_when(kickoff)}"
    elif freeze_at and freeze_at.timestamp() > now:
        head = f"se congelan el {_when(freeze_at)}"
    else:
        head = "abiertas"
    out = [f"🛡️ <b>Cláusulas</b> — {head}"]
    out += [_player_line(row, rivals, now) for row in soon]

    advice = []
    if not is_frozen:
        before = (
            f" antes del {_when(freeze_at)}"
            if freeze_at and freeze_at.timestamp() > now
            else ""
        )
        star_ids = stars(rows, starters)
        for row in soon:
            target = raise_to(int(row["clause_value"]), rivals)
            if row["bw_id"] in star_ids and target is not None:
                advice.append(_raise_line(row, target, my_cash, before))
    for row in lower:
        back = league_cash.recoverable(int(row["clause_invested"]))
        advice.append(
            f"⬇️ Baja <b>{escape(row['name'])}</b>: recuperas {league_cash._eur(back)}"
        )
    if advice:
        out.append("")
        out += advice
        out.append("<i>Subir cuesta lo que subes; al bajar vuelve el 75 %.</i>")
    elif soon:
        out.append("")
        out.append("Ninguna estrella en riesgo: no hace falta subir nada.")
    out.append("<i>Nada se sube solo: hazlo tú en la app.</i>")
    return "\n".join(out)
