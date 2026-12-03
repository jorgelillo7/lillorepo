"""Tests for `logic/clause_summary.py`: the morning's "Cláusulas" summary."""

from datetime import datetime, timedelta

from core.constants import MADRID_TZ
from packages.biwenger_tools.api.logic import clause_summary as cs

NOW = datetime(2026, 12, 3, 7, 15, tzinfo=MADRID_TZ).timestamp()
DAY = 86_400
FREEZE = datetime(2026, 12, 3, 21, 0, tzinfo=MADRID_TZ)
KICKOFF = FREEZE + timedelta(hours=24)

RIVALS = [
    {
        "name": "Rico",
        "cash": 20_000_000,
        "recoverable": 1_000_000,
        "max_bid": 30_000_000,
    },
    {"name": "Pacto", "cash": 25_000_000, "max_bid": 28_000_000, "pacted": True},
    {"name": "Justo", "cash": 500_000, "max_bid": 14_000_000},
]


def _mine(bw_id, name, score, clause, locked_until=None, price=8_000_000, invested=0):
    return {
        "bw_id": bw_id,
        "name": name,
        "price": price,
        "position_id": 3,
        "custom_prediction": score,
        "clause_value": clause,
        "clause_locked_until": locked_until,
        "clause_invested": invested,
    }


def _text(rows, starters=None, now=NOW, **kwargs):
    starters = {r["bw_id"] for r in rows} if starters is None else starters
    kwargs.setdefault("freeze_at", FREEZE)
    kwargs.setdefault("kickoff", KICKOFF)
    return cs.summary(rows, RIVALS, starters, now, **kwargs)


def test_a_clause_can_be_paid_soon_when_it_is_open_or_its_lock_ends_within_a_day():
    rows = [
        _mine(1, "abierta", 500, 1),
        _mine(2, "abre hoy", 500, 1, NOW + DAY // 2),
        _mine(3, "abre la semana que viene", 500, 1, NOW + 7 * DAY),
        _mine(4, "sin cláusula", 500, 0),
    ]
    assert [r["name"] for r in cs.payable_soon(rows, NOW)] == ["abierta", "abre hoy"]


def test_the_summary_is_the_conclusion_not_a_block_per_starter():
    text = _text([_mine(1, "Estrella", 700, 12_000_000, NOW + DAY // 2)])

    assert text.startswith("🛡️ <b>Cláusulas</b> — se congelan el 03/12 21:00")
    assert "Con saldo" not in text and "× valor" not in text
    assert "Se acaba la protección" not in text


def test_a_star_a_rival_reaches_from_cash_is_raised_past_the_richest_outside_the_pact():
    """Rico has 20 M and gets 1 M back by lowering his own clauses. The pacted
    rival is richer and is not who the clause is raised against."""
    text = _text([_mine(1, "Estrella", 700, 12_000_000)], my_cash=10_000_000)

    assert (
        "⬆️ Sube <b>Estrella</b> +9.010.000 € (hasta 21.010.000 €)"
        " antes del 03/12 21:00: nadie fuera del pacto llega con saldo" in text
    )
    assert "al bajar vuelve el 75 %" in text


def test_a_raise_the_owner_cannot_afford_says_so():
    """Stars the owner cannot afford to raise go in one line, cheapest raise first."""
    rows = [
        _mine(1, "Estrella", 700, 12_000_000),
        _mine(2, "Lucero", 650, 11_000_000),
    ]
    text = _text(rows, my_cash=2_000_000)

    assert (
        "⚠️ <b>Estrella</b> y <b>Lucero</b>: un rival fuera del pacto las paga con"
        " saldo. Subir cuesta desde +9.010.000 € y tienes 2.000.000 €: hoy no te"
        " alcanza para subir ninguna" in text
    )
    assert "⬆️" not in text and "75 %" not in text


def test_only_the_stars_are_raised_and_the_bench_is_left_out():
    """Four starters a rival can pay: the three best are stars. The bench
    player is not mentioned: a clause on him pays above his value."""
    rows = [_mine(i, f"Titular {i}", 900 - 100 * i, 12_000_000) for i in (1, 2, 3, 4)]
    rows.append(_mine(9, "Suplente", 950, 12_000_000))

    text = _text(rows, starters={1, 2, 3, 4})

    assert text.count("⬆️") == 3
    assert "Titular 4" not in text
    assert "Suplente" not in text


def test_a_clause_only_the_pact_or_a_negative_balance_reaches_is_not_raised():
    text = _text([_mine(1, "Cara", 700, 22_000_000)])

    assert "⬆️" not in text
    assert "Ninguna estrella en riesgo." in text


def test_while_clauses_are_frozen_what_was_raised_is_lowered_and_nothing_is_raised():
    frozen_now = (FREEZE + timedelta(hours=10)).timestamp()
    rows = [
        _mine(1, "Estrella", 700, 21_010_000, invested=9_010_000),
        _mine(2, "Otro", 500, 12_000_000),
    ]

    text = _text(rows, now=frozen_now)

    assert "congeladas hasta el 04/12 21:00" in text
    assert "⬇️ Baja <b>Estrella</b>: recuperas 6.757.500 €" in text
    assert "⬆️" not in text


def test_nothing_is_said_when_no_starter_can_be_claused_and_nothing_was_raised():
    """Far from a freeze, nothing. On its eve the heading alone says when it is."""
    rows = [_mine(1, "Blindado", 700, 12_000_000, NOW + 7 * DAY)]
    far = FREEZE + timedelta(days=5)

    assert _text(rows, freeze_at=far, kickoff=far + timedelta(days=1)) is None
    assert _text(rows) == (
        "🛡️ <b>Cláusulas</b> — se congelan el 03/12 21:00\n"
        "Ninguno de tus titulares se puede clausular."
    )


def test_frozen_with_nothing_raised_says_nothing():
    frozen_now = (FREEZE + timedelta(hours=10)).timestamp()
    assert _text([_mine(1, "Otro", 500, 12_000_000)], now=frozen_now) is None
