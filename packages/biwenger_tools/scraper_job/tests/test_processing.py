from packages.biwenger_tools.domain.models import Clausulazo, LeagueMessage
from packages.biwenger_tools.scraper_job.logic.processing import (
    build_tabla_justicia,
    categorize_title,
    exact_instants,
    parse_clausulazos,
    process_participation,
    sort_messages,
)


def _msg(autor: str, categoria: str, id_hash: str) -> LeagueMessage:
    return LeagueMessage(
        id_hash=id_hash,
        fecha="",
        autor=autor,
        titulo="",
        contenido="",
        categoria=categoria,
    )


def test_categorize_title():
    assert categorize_title("Crónica - La final") == "cronica"
    assert categorize_title("CRONICAS") == "cronica"
    assert categorize_title("Dato - Venta de jugadores") == "dato"
    assert categorize_title("DATOS - Fichaje millonario") == "dato"
    assert categorize_title("Cesión - Última hora") == "cesion"
    assert categorize_title("Comunicado - La liga comienza") == "comunicado"
    assert categorize_title("Fichajes del mes") == "comunicado"
    assert categorize_title("") == "comunicado"
    assert categorize_title("  noticia sin categoria ") == "comunicado"
    assert categorize_title("Crónica - con acento") == "cronica"
    # Lenient cronica: bare "CRÓNICA" and "CRÓNICA <something>" without dash.
    assert categorize_title("CRÓNICA") == "cronica"
    assert categorize_title("CRÓNICA FINAL") == "cronica"
    assert categorize_title("Crónica jornada 10") == "cronica"
    assert categorize_title("CRÓNICAS Jornada 10") == "cronica"
    # Should NOT match words that merely *start* with the substring.
    assert categorize_title("Cronicado el partido") == "comunicado"


def test_process_participation():
    """Aggregates message IDs per author/category, deduplicating by id_hash."""
    messages = [
        _msg("Autor1", "comunicado", "id1"),
        _msg("Autor2", "dato", "id2"),
        _msg("Autor1", "dato", "id3"),
        _msg("Autor1", "comunicado", "id1"),  # duplicate
        _msg("Autor3", "cronica", "id4"),
        _msg("Reportajes Lloriquin", "cronica", "id5"),
    ]
    # The scraper passes the include_non_playing map, so the cronista is a
    # first-class author here even though he never competes.
    user_map = {
        1: "Autor1",
        2: "Autor2",
        3: "Autor3",
        4: "Autor4",
        13945871: "Reportajes Lloriquin",
    }

    result = process_participation(messages, user_map)
    by_author = {p.autor: p for p in result}

    assert len(result) == 5
    assert by_author["Reportajes Lloriquin"].cronicas == ["id5"]
    assert by_author["Autor1"].comunicados == ["id1"]
    assert by_author["Autor1"].datos == ["id3"]
    assert by_author["Autor2"].comunicados == []
    assert by_author["Autor2"].datos == ["id2"]
    assert by_author["Autor3"].cronicas == ["id4"]
    assert by_author["Autor4"].comunicados == []
    # Property total = sum of all four lists
    assert by_author["Autor1"].total == 2


def test_sort_messages():
    messages = [
        LeagueMessage("h1", "02-01-2024 10:00:00", "", "", "", ""),
        LeagueMessage("h2", "01-01-2024 12:00:00", "", "", "", ""),
        LeagueMessage("h3", "03-01-2024 08:00:00", "", "", "", ""),
        LeagueMessage("h4", "fecha-invalida", "", "", "", ""),
    ]
    sorted_msgs = sort_messages(messages)
    assert sorted_msgs[0].id_hash == "h3"
    assert sorted_msgs[1].id_hash == "h1"
    assert sorted_msgs[2].id_hash == "h2"
    assert sorted_msgs[3].id_hash == "h4"  # invalid date sorts last


def test_parse_clausulazos_with_dict_player():
    raw_data = {
        "data": [
            {
                "date": 1700000000,
                "content": [
                    {
                        "type": "clause",
                        "amount": 5000000,
                        "from": {"name": "Equipo A"},
                        "to": {"name": "Equipo B"},
                        "player": {"id": 1, "name": "Lewandowski"},
                    }
                ],
            }
        ]
    }
    result = parse_clausulazos(raw_data, players_map={})
    assert len(result) == 1
    assert result[0].jugador == "Lewandowski"
    assert result[0].equipo_vendedor == "Equipo A"
    assert result[0].equipo_comprador == "Equipo B"
    assert result[0].precio == 5000000


def test_parse_clausulazos_with_int_player():
    raw_data = {
        "data": [
            {
                "date": 1700000000,
                "content": [
                    {
                        "type": "clause",
                        "amount": 3000000,
                        "from": {"name": "Equipo C"},
                        "to": {"name": "Equipo D"},
                        "player": 42,
                    }
                ],
            }
        ]
    }
    players_map = {42: {"id": 42, "name": "Vinicius Jr."}}
    result = parse_clausulazos(raw_data, players_map=players_map)
    assert len(result) == 1
    assert result[0].jugador == "Vinicius Jr."
    assert result[0].precio == 3000000


def test_parse_clausulazos_skips_non_clause_entries():
    raw_data = {
        "data": [{"date": 1700000000, "content": [{"type": "other", "amount": 1000}]}]
    }
    assert parse_clausulazos(raw_data, players_map={}) == []


def test_build_tabla_justicia():
    clausulazos = [
        Clausulazo("01-01-2025 10:00", "P1", "Equipo B", "Equipo A", 1000),
        Clausulazo("02-01-2025 10:00", "P2", "Equipo B", "Equipo A", 2000),
        Clausulazo("03-01-2025 10:00", "P3", "Equipo A", "Equipo C", 3000),
    ]
    tabla = build_tabla_justicia(clausulazos)
    by_team = {row.equipo: row for row in tabla}

    assert "Equipo A" in by_team
    assert by_team["Equipo A"].total_hechos == 2
    assert by_team["Equipo A"].total_recibidos == 1
    assert by_team["Equipo A"].punto_de_mira == "Equipo B"
    assert by_team["Equipo A"].mayor_agresor == "Equipo C"
    assert by_team["Equipo A"].hechos[0] == ["Equipo B", 2]

    assert by_team["Equipo B"].total_hechos == 0
    assert by_team["Equipo B"].total_recibidos == 2


def test_build_tabla_justicia_empty():
    assert build_tabla_justicia([]) == []


def test_parse_anulaciones_reads_admin_transfers_between_two_managers():
    """A draft transfer has no `from`; only a move between two managers can
    undo a clausulazo."""
    from packages.biwenger_tools.scraper_job.logic.processing import parse_anulaciones

    raw = {
        "data": [
            {
                "type": "adminTransfer",
                "date": 1792696998,
                "content": [
                    {
                        "player": 16738,
                        "from": {"name": "Cebollitas FC"},
                        "to": {"name": "Rayo Entrebirras"},
                        "amount": 8865000,
                        "reason": "clausulazo a único portero - cancelamos",
                    },
                    {"player": 1, "to": {"name": "Kairat FC"}, "amount": 150000},
                ],
            }
        ]
    }
    (a,) = parse_anulaciones(raw, {16738: {"name": "Courtois"}})
    assert (a.jugador, a.de, a.a, a.precio) == (
        "Courtois",
        "Cebollitas FC",
        "Rayo Entrebirras",
        8865000,
    )
    assert a.motivo == "clausulazo a único portero - cancelamos"


def test_each_clausulazo_carries_its_entry_second_and_place():
    """Biwenger folds moves made moments apart into one entry, oldest first: the
    entry's second and each clause's place in it are what order them."""
    raw_data = {
        "data": [
            {
                "date": 1795715683,
                "content": [
                    {
                        "type": "clause",
                        "amount": 14793750,
                        "from": {"name": "Unión"},
                        "to": {"name": "Farolillo"},
                        "player": {"name": "Grimaldo"},
                    },
                    {"amount": 1, "from": {"name": "X"}, "player": {"name": "Venta"}},
                    {
                        "type": "clause",
                        "amount": 11452500,
                        "from": {"name": "Rayo"},
                        "to": {"name": "Unión"},
                        "player": {"name": "Gerard Martín"},
                    },
                ],
            }
        ]
    }

    result = parse_clausulazos(raw_data, players_map={})

    assert [(c.jugador, c.segundos, c.orden) for c in result] == [
        ("Grimaldo", 1795715683, 0),
        ("Gerard Martín", 1795715683, 2),
    ]


ENTRY = 1_797_018_000  # the board entry's second, its last move's


def _folded(jugador, comprador, precio, orden):
    return Clausulazo(
        "10-12-2026 20:59",
        jugador,
        "Vendedor",
        comprador,
        precio,
        segundos=ENTRY,
        orden=orden,
    )


def test_a_folded_clausulazo_takes_its_buyers_ownership_second():
    baile = [
        _folded("Suazo", "Cebollitas", 6_160_000, 0),
        _folded("Oyarzabal", "Kairat", 20_859_375, 1),
    ]
    owners = {
        "Suazo": ("Cebollitas", {"date": ENTRY - 708, "price": 6_160_000}),
        "Oyarzabal": ("Kairat", {"date": ENTRY, "price": 20_859_375}),
    }
    assert [c.instante for c in exact_instants(baile, owners)] == [ENTRY - 708, ENTRY]


def test_an_ownership_that_is_not_the_clausulazos_is_not_taken():
    baile = [
        _folded("Rodri", "Rayo", 21_287_500, 0),  # claused again since: dearer
        _folded("Hancko", "Rayo", 10_368_750, 1),  # sold on: another owner
        _folded("Isco", "Kairat", 15_131_251, 2),  # bought after the entry
        _folded("Lemar", "Kairat", 8_190_000, 3),  # nobody's player now
    ]
    owners = {
        "Rodri": ("Rayo", {"date": ENTRY - 60, "price": 33_261_718}),
        "Hancko": ("Cebollitas", {"date": ENTRY - 60, "price": 10_368_750}),
        "Isco": ("Kairat", {"date": ENTRY + 1, "price": 15_131_251}),
    }
    assert [c.instante for c in exact_instants(baile, owners)] == [None] * 4


def test_an_ownership_older_than_the_fold_window_is_not_taken():
    c = _folded("Suazo", "Cebollitas", 6_160_000, 0)
    owners = {"Suazo": ("Cebollitas", {"date": ENTRY - 901, "price": 6_160_000})}
    assert exact_instants([c], owners)[0].instante is None


def test_an_entry_whose_seconds_run_against_its_order_keeps_none():
    baile = [_folded("A", "X", 1, 0), _folded("B", "Y", 2, 1)]
    owners = {
        "A": ("X", {"date": ENTRY, "price": 1}),
        "B": ("Y", {"date": ENTRY - 30, "price": 2}),
    }
    assert [c.instante for c in exact_instants(baile, owners)] == [None, None]


def test_a_player_claused_twice_in_one_entry_gives_the_second_only_to_the_last():
    baile = [_folded("Pedri", "X", 5, 0), _folded("Pedri", "X", 5, 1)]
    owners = {"Pedri": ("X", {"date": ENTRY, "price": 5})}
    assert [c.instante for c in exact_instants(baile, owners)] == [None, ENTRY]
