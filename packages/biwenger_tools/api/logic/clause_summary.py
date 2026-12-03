"""The morning's "Cláusulas" summary: when clauses freeze, and which of the
owner's clauses to raise or lower by hand.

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
from packages.biwenger_tools.api.player_formatting import shown_score

WINDOW_S = 24 * 3600
# How many of the best starters count as stars worth paying to protect.
STARS = 3
# Recommended raises are rounded up to this.
_STEP = 10_000
# The heading alone is sent this close to a freeze, so the morning says when it is.
EVE_S = 2 * 24 * 3600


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


def _names(rows: list[dict]) -> str:
    names = [f"<b>{escape(r['name'])}</b>" for r in rows]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " y " + names[-1]


def _raise_line(row: dict, target: int, before: str) -> str:
    delta = target - int(row["clause_value"])
    return (
        f"⬆️ Sube <b>{escape(row['name'])}</b> +{league_cash._eur(delta)} "
        f"(hasta {league_cash._eur(target)}){before}: "
        "nadie fuera del pacto llega con saldo"
    )


def _unaffordable_line(rows: list[tuple[dict, int]], my_cash: int) -> str:
    cheapest = min(target - int(row["clause_value"]) for row, target in rows)
    verb = "la paga" if len(rows) == 1 else "las paga"
    return (
        f"⚠️ {_names([row for row, _ in rows])}: un rival fuera del pacto {verb} con "
        f"saldo. Subir cuesta desde +{league_cash._eur(cheapest)} y tienes "
        f"{league_cash._eur(my_cash)}: hoy no te alcanza para "
        + ("subirla" if len(rows) == 1 else "subir ninguna")
    )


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

    The conclusion only: when clauses freeze, then what to do. A star (one of
    the three best-projected starters) that a rival outside the pact pays from
    cash is raised before the freeze to just past that rival's cash; the ones
    the owner cannot afford go in one line. While clauses are frozen, what was
    raised is lowered. On the eve of a freeze with nothing at risk, the
    heading alone says when it is.
    """
    is_frozen = frozen(now, freeze_at, kickoff)
    ahead = freeze_at if freeze_at is not None and now < freeze_at.timestamp() else None
    soon = sorted(
        (r for r in payable_soon(rows, now) if r.get("bw_id") in starters),
        key=lambda r: shown_score(r) or 0,
        reverse=True,
    )
    lower = raised(rows) if is_frozen else []
    eve = ahead is not None and ahead.timestamp() - now <= EVE_S
    if not lower and not (soon and not is_frozen) and not eve:
        return None

    if is_frozen and kickoff:
        head = f"congeladas hasta el {_when(kickoff)}"
    elif ahead is not None:
        head = f"se congelan el {_when(ahead)}"
    else:
        head = "abiertas"
    out = [f"🛡️ <b>Cláusulas</b> — {head}"]

    raises, unaffordable = [], []
    if not is_frozen:
        before = f" antes del {_when(ahead)}" if ahead is not None else ""
        star_ids = stars(rows, starters)
        for row in soon:
            target = raise_to(int(row["clause_value"]), rivals)
            if row["bw_id"] not in star_ids or target is None:
                continue
            delta = target - int(row["clause_value"])
            if my_cash is not None and delta > my_cash:
                unaffordable.append((row, target))
            else:
                raises.append(_raise_line(row, target, before))
    out += raises
    if unaffordable:
        out.append(_unaffordable_line(unaffordable, my_cash or 0))
    for row in lower:
        back = league_cash.recoverable(int(row["clause_invested"]))
        out.append(
            f"⬇️ Baja <b>{escape(row['name'])}</b>: recuperas {league_cash._eur(back)}"
        )
    if raises or lower:
        out.append(
            "<i>Subir cuesta lo que subes; al bajar vuelve el 75 %. "
            "Hazlo tú en la app.</i>"
        )
    elif not unaffordable:
        out.append(
            "Ninguna estrella en riesgo."
            if soon
            else "Ninguno de tus titulares se puede clausular."
        )
    return "\n".join(out)
