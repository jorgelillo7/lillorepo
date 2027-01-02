"""What the browser sends about a label, turned into form fields."""

import json
import time

import pytest

from packages.be_water.web import label_reading


def _read(*lines, **minerals):
    return label_reading.fields_of(
        json.dumps({"minerals": minerals, "lines": list(lines)})
    )


@pytest.mark.parametrize(
    "raw",
    ["", "no", "[]", "3", '{"minerals": [], "lines": {}}', '{"lines": [3, null]}']
    + ["[" * 50_000, "x" * (label_reading.MAX_READING_CHARS + 1)],
)
def test_a_reading_that_is_not_one_gives_nothing(raw):
    assert label_reading.fields_of(raw) == {"doubts": []}


def test_minerals_keep_their_value_and_their_doubt():
    found = _read(
        tds={"value": 174, "doubt": False}, sodium={"value": 5.3, "doubt": True}
    )
    assert found == {"tds": 174, "sodium": 5.3, "doubts": ["sodium"]}


@pytest.mark.parametrize(
    "value", [None, "12", True, -1, 1e9, 10**400, float("nan"), float("inf"), [], {}]
)
def test_an_impossible_mineral_is_left_out(value):
    assert _read(tds={"value": value, "doubt": False}) == {"doubts": []}


@pytest.mark.parametrize("filler", [",", "a", " ", "\u2003", "20", "analisis 2024 "])
def test_a_hostile_text_does_not_hold_the_site(filler):
    """One request at a time is served: a slow reading is an outage."""
    lines = [(filler * 300)[:300]] * 200
    started = time.perf_counter()
    _read(*lines)
    assert time.perf_counter() - started < 1


def test_half_a_character_is_dropped():
    assert _read("Manantial abc\ud800def")["spring"] == "abcdef"


def test_an_unknown_mineral_is_left_out():
    assert _read(gold={"value": 3, "doubt": False}) == {"doubts": []}


def test_the_text_gives_the_identity_and_all_of_it_is_in_doubt():
    found = _read(
        "pH: 7,1 - Lab. Dr. Oliver Rodés, Septiembre/ Setembro 2022.",
        "débil. Agua mineral natural pouco mineralizada. MANANTIAL",
        "CABREIROA. Envasada por / Embalado por: Aguas de",
        "Cabreiroá, S.A. Manantial de Cabreiroá, Estrada de Cabreiroa",
        "s/n. 32600 Verin Ourense Galicia España / Espanha. N",
        "RGSEAA 27.01078/OR. Consumir preferentemente antes del:",
    )
    doubts = found.pop("doubts")
    assert found == {
        "name": "Cabreiroá",
        "spring": "Cabreiroá",
        "province": "Ourense",
        "community": "Galicia",
        "analysis_date": "2022-09",
        "registry_id": "27.01078/OR",
        "bottler": "Aguas de Cabreiroá, S.A.",
    }
    assert doubts == sorted(found)


def test_the_province_is_the_spring_s_and_not_the_bottler_s():
    found = _read(
        "Manantial Font Vella Sacalm (Sant Hilari",
        "Sacalm-Girona). Agua Mineral Natural de mineralización débil.",
        "Envasado por: Aguas Danone S.A. Buenos Aires, 21, 08029 Barcelona.",
    )
    assert found["province"] == "Girona"
    assert found["spring"] == "Font Vella Sacalm"


@pytest.mark.parametrize(
    ("line", "date"),
    [
        ("CNTA. Febrero 2025. Declarada de utilidad pública", "2025-02"),
        ("Laboratorio CNTA,octubre 2021. Embotellada por", "2021-10"),
        ("Lab. Dr Oliver Rodes Jullo 2024.", "2024-07"),
        ("LABORATORIO: CNTA (2020)", "2020"),
        ("Accimesa S.L., Guadix, octubre de 2024", None),
        ("Consumir preferentemente antes de 2026", None),
        ("©2026 Marca registrada", None),
        ("Laboratorio CNTA 2099", None),
    ],
)
def test_only_the_date_of_the_analysis_is_taken(line, date):
    assert _read(line).get("analysis_date") == date


def test_a_registry_number_broken_by_spaces_is_put_together():
    assert _read("RGSA 27.00.020/LO")["registry_id"] == "27.00020/LO"
    assert "registry_id" not in _read("RGSEAA no consta")


def test_gas_is_said_and_never_denied():
    assert _read("Agua mineral natural con gas")["sparkling"] is True
    assert "sparkling" not in _read("Agua mineral natural sin gas")
