"""Unit tests for `api/logic/image_formatter.build_table_image`."""

import io
from datetime import datetime
from unittest.mock import MagicMock, patch

from packages.biwenger_tools.api.logic.image_formatter import (
    _BENCH,
    _BENCH_BG,
    _MARK_BENCH,
    _MARK_OUT,
    _MARK_STARTS,
    _mark,
    _row_bg,
    _strip_emoji,
    build_cash_image,
    build_table_image,
    total_value,
)

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def test_build_table_image_renders_placeholder_on_empty_rows():
    """An empty squad/market (post league-reset) must render a placeholder
    PNG instead of crashing inside matplotlib's ax.table."""
    png = build_table_image([], "Mi equipo")
    assert png.startswith(PNG_MAGIC)


def test_build_table_image_renders_rows():
    rows = [
        {"name": "Lamine Yamal", "position_id": 4, "price": 24_500_000},
        {"name": "Vinicius", "position_id": 4, "price": 20_000_000},
    ]
    png = build_table_image(rows, "Mercado")
    assert png.startswith(PNG_MAGIC)


def test_total_value_sums_the_cf_base_prices():
    """The header figure must match the Precio column it sits above: the
    cf-base price, which is also what `/comparar` ranks managers by."""
    rows = [{"price": 7_400_000}, {"price": 6_500_000}, {"price": 100_000}]
    assert total_value(rows) == "14M"


def test_total_value_keeps_one_decimal_when_there_is_one():
    rows = [{"price": 7_400_000}, {"price": 3_300_000}]
    assert total_value(rows) == "10.7M"


def test_total_value_survives_rows_without_a_price():
    """A row can reach the renderer with no price — an unknown cf-base value
    is 0 elsewhere in this module, and must not blow up the header."""
    assert total_value([{"price": None}, {}, {"price": 2_000_000}]) == "2M"


def test_build_table_image_renders_with_the_total_shown():
    rows = [{"name": "Canales", "position_id": 3, "price": 7_400_000}]
    assert build_table_image(rows, "Mi equipo", show_total_value=True).startswith(
        PNG_MAGIC
    )


def test_strip_emoji_leaves_nothing_of_a_two_codepoint_icon():
    """`🛡️` is the shield (above the BMP) plus U+FE0F. Dropping only the
    astral half left the selector orphaned, and matplotlib draws an orphaned
    modifier as a dotted-circle placeholder — the stray glyph that used to sit
    where the squad image's icon should have been."""
    assert _strip_emoji("🛡️ Mi equipo") == "Mi equipo"


def test_strip_emoji_handles_the_icons_that_never_broke():
    """`👤` and `🛒` carry no variation selector, which is why only the squad
    title showed the artefact. They must keep working."""
    assert _strip_emoji("👤 Ruben") == "Ruben"
    assert _strip_emoji("🛒 Mercado") == "Mercado"


def test_strip_emoji_keeps_accented_text():
    """Stripping must not reach ordinary Latin-1 — manager names carry it."""
    assert _strip_emoji("👤 Expósito") == "Expósito"


# --- Suplentes: the third channel -----------------------------------------


def _jp(*, in_xi=True, status="ok", fixture="pending"):
    return {
        "status": status,
        "nextMatch": {"status": fixture, "playerInLineup": in_xi},
    }


def test_mark_distinguishes_starter_bench_and_out():
    assert _mark(_jp()) == _MARK_STARTS
    assert _mark(_jp(in_xi=False)) == _MARK_BENCH
    assert _mark(_jp(status="injured")) == _MARK_OUT


def test_an_injured_substitute_reads_as_out_not_as_bench():
    """Two marks for one player is how a reader stops trusting the column,
    and "no juega" is the news that matters about him."""
    injured_sub = _jp(in_xi=False, status="injured")
    assert _mark(injured_sub) == _MARK_OUT
    assert _row_bg(injured_sub) != _BENCH_BG


def test_bench_row_gets_its_own_tint():
    assert _row_bg(_jp(in_xi=False)) == _BENCH_BG
    assert _row_bg(_jp()) != _BENCH_BG


def test_bench_amber_is_not_reused_by_any_other_channel():
    """The reserved-hue rule: amber means "empieza en el banquillo" and
    nothing else, or the table teaches the reader a colour that lies."""
    from packages.biwenger_tools.api.logic import image_formatter as imf

    assert _BENCH not in imf._BAND_FG.values()
    assert _BENCH not in (imf._CRITICAL, imf._GOOD)


def test_markers_survive_the_emoji_stripper():
    """matplotlib draws a dotted-circle placeholder for anything above the
    BMP, which is why these are geometric glyphs and not a 🪑."""
    for mark in (_MARK_STARTS, _MARK_BENCH, _MARK_OUT):
        assert _strip_emoji(mark) == mark


def test_build_table_image_renders_a_squad_with_substitutes():
    rows = [
        {"name": "Titular", "position_id": 1, "price": 5_000_000, "jp_player": _jp()},
        {
            "name": "Suplente",
            "position_id": 3,
            "price": 1_000_000,
            "jp_player": _jp(in_xi=False),
        },
        {
            "name": "Lesionado",
            "position_id": 2,
            "price": 2_000_000,
            "jp_player": _jp(status="injured"),
        },
    ]
    assert build_table_image(rows, "Mi equipo", show_total_value=True).startswith(
        PNG_MAGIC
    )


def test_a_doubt_is_not_marked_as_a_certain_starter():
    """JP's `doubt` is not in CANNOT_PLAY — he may well play, so calling him
    unavailable would be wrong. Marking him a certain starter is the opposite
    error, and the one a reader acts on."""
    doubtful = _jp(status="doubt")
    assert _mark(doubtful) == _MARK_BENCH
    assert _row_bg(doubtful) == _BENCH_BG


def test_a_doubt_still_counts_among_the_players_who_can_play():
    """He is fit; only the marker channel reports the uncertainty."""
    from packages.biwenger_tools.api.player_formatting import (
        availability,
        count_availability,
    )

    assert availability(_jp(status="doubt")) == "plays"
    plays, out, _ = count_availability([{"jp_player": _jp(status="doubt")}])
    assert (plays, out) == (1, 0)


def test_bench_count_covers_both_ways_of_not_starting():
    from packages.biwenger_tools.api.player_formatting import count_bench

    rows = [
        {"jp_player": _jp()},
        {"jp_player": _jp(in_xi=False)},
        {"jp_player": _jp(status="doubt")},
        {"jp_player": _jp(status="injured")},
    ]
    assert count_bench(rows) == 2


def test_the_image_is_stamped_with_when_it_was_made():
    """These arrive as photos in a chat and outlive the morning they
    describe — scrolled back to a week later, an undated squad table is
    indistinguishable from today's."""
    from unittest.mock import MagicMock

    from packages.biwenger_tools.api.logic import image_formatter as imf

    ax = MagicMock()
    imf._draw_generated_stamp(ax)

    (x, y, text), kwargs = ax.text.call_args
    assert (x, y) == (1.0, -0.02)  # below the last row, right-aligned
    assert kwargs["ha"] == "right" and kwargs["va"] == "top"
    assert kwargs["color"] == imf._INK_FAINT  # provenance, not data
    assert kwargs["fontsize"] < 9  # smaller than any body cell
    datetime.strptime(text, "%d/%m/%Y %H:%M")  # a real stamp, not a label


def test_extra_columns_widen_the_canvas_instead_of_squeezing_the_others():
    """Column widths are normalised over their total, so every column added
    shrinks all the others. The canvas has to grow by what they weigh, or the
    clause view comes out narrower per column than the plain one — which is
    what made it unreadable when zoomed."""
    from PIL import Image

    rows = [
        {
            "name": f"P{i}",
            "position_id": 2,
            "price": 3_000_000,
            "jp_player": _jp(),
            "Clausulable": "Sí",
            "Cláusula": "5.5M",
        }
        for i in range(15)
    ]
    plain = Image.open(io.BytesIO(build_table_image(rows, "T")))
    clause = Image.open(
        io.BytesIO(build_table_image(rows, "T", extra_cols=["Clausulable", "Cláusula"]))
    )

    from packages.biwenger_tools.api.logic import image_formatter as imf

    # The base columns keep their absolute width: the canvas grows by what
    # the two extras weigh. Before this it barely grew, and the base columns
    # lost a third of their width.
    base = sum(w for _, w in imf._BASE_COLUMNS)
    extra = imf._extra_width("Clausulable") + imf._extra_width("Cláusula")
    assert clause.width >= plain.width * (base + extra) / base * 0.97


def test_the_render_is_dense_enough_to_zoom_into():
    """These are read on a phone by zooming in on one row of fifteen."""
    from packages.biwenger_tools.api.logic import image_formatter as imf

    assert imf._DPI >= 200


def test_racha_is_not_a_column():
    """Nobody read the streak; its width went to the fixture column."""
    from packages.biwenger_tools.api.logic import image_formatter as imf

    assert "Racha" not in [h for h, _ in imf._BASE_COLUMNS]


def test_the_name_column_still_fits_a_long_name():
    """`Jugador` was the widest column by far and mostly empty. Narrowed, it
    must still hold a realistic 22-character name — the cut applied to every
    name — with room for the cell's padding."""
    from matplotlib.font_manager import FontProperties
    from matplotlib.textpath import TextPath

    from packages.biwenger_tools.api.logic import image_formatter as imf

    name = "Unión Deportiva Lloros"
    assert len(name) == 22
    text_in = TextPath((0, 0), name, prop=FontProperties(size=9.5)).get_extents()
    base_weight = sum(w for _, w in imf._BASE_COLUMNS)
    weight = next(w for h, w in imf._BASE_COLUMNS if h == "Jugador")
    column_in = imf._BASE_FIG_WIDTH_IN * weight / base_weight
    assert text_in.width / 72 + 0.3 <= column_in


# --- the three columns: JP, Oráculo, and the blended Proyección ------------


def _row(**overrides):
    row = {
        "name": "Jugador",
        "position_id": 3,
        "price": 1_000_000,
        "jp_player": _jp(),
        "oraculo_matched": False,
        "oraculo_points": None,
        "oraculo_lists": [],
        "custom_prediction": None,
    }
    row.update(overrides)
    return row


def test_an_unmatched_row_renders_an_em_dash_in_the_oraculo_column():
    """No opinion is the normal state for most of a squad most of the week —
    an em-dash says so without reading as a zero score."""
    from packages.biwenger_tools.api.logic import image_formatter as imf

    assert imf._oraculo_cell(_row(oraculo_matched=False)) == "—"


def test_a_matched_row_with_no_points_also_renders_an_em_dash():
    """Matching the player is not the same as Oráculo having scored his next
    fixture yet — a still-missing `oraculo_points` is level-1 'no opinion',
    not a zero."""
    from packages.biwenger_tools.api.logic import image_formatter as imf

    assert imf._oraculo_cell(_row(oraculo_matched=True, oraculo_points=None)) == "—"


def test_a_zero_projection_is_shown_as_a_real_number():
    """`0.0` is an answer (Oráculo expects him not to play), and must read
    differently from 'no opinion' — see `oraculo_coverage`'s own contract."""
    from packages.biwenger_tools.api.logic import image_formatter as imf

    assert imf._oraculo_cell(_row(oraculo_matched=True, oraculo_points=0.0)) == "0.0"


def test_stars_count_qualifying_lists_only():
    """`chollos` ranks value, `capitanes` is derived from the other lists —
    neither is a quality signal, so neither earns a star."""
    from packages.biwenger_tools.api.logic import image_formatter as imf

    qualifying = _row(
        oraculo_matched=True,
        oraculo_points=7.4,
        oraculo_lists=["goleadores", "asistentes"],
    )
    non_qualifying = _row(
        oraculo_matched=True,
        oraculo_points=7.4,
        oraculo_lists=["chollos", "capitanes"],
    )
    # Stars still count only the quality lists; every list is named, because
    # a star alone did not say which one it was (25/10).
    assert imf._oraculo_cell(qualifying) == "7.4 ★★ gol·asis"
    assert imf._oraculo_cell(non_qualifying) == "7.4 cap·chollo"


def test_jp_cell_is_an_em_dash_with_no_jp_data():
    from packages.biwenger_tools.api.logic import image_formatter as imf

    assert imf._jp_cell(None) == "—"
    assert imf._jp_cell(892) == "892"


def test_projection_header_marks_only_when_the_blend_did_not_run():
    """Text first, colour second — the header must say so on its own."""
    from packages.biwenger_tools.api.logic import image_formatter as imf

    assert imf._projection_header(blend_ran=True) == "Proyección"
    assert imf._projection_header(blend_ran=False) == "Proyección (JP)"


def test_title_takes_a_suffix_only_when_the_blend_did_not_run():
    from packages.biwenger_tools.api.logic import image_formatter as imf

    assert imf._titled("Mi equipo", blend_ran=True) == "Mi equipo"
    assert imf._titled("Mi equipo", blend_ran=False) == "Mi equipo (solo JP)"


def _jp_with_sf(sf: int) -> dict:
    """A JP player carrying a predicted SF rate, the shape `get_predict_rate`
    reads — distinct from `_jp()` above, which only carries availability."""
    from packages.biwenger_tools.api.player_formatting import SCORE_SF

    return {"predict": [{"type": SCORE_SF, "rate": sf}]}


def test_blended_rows_falls_back_to_jp_when_the_request_did_not_blend():
    """The request decides once whether it blends. When it does not, rows
    arrive without `custom_prediction`: every number is JP's and the header
    says so, even for a row Oráculo has points for."""
    from packages.biwenger_tools.api.logic import image_formatter as imf

    rows = [
        _row(oraculo_matched=True, oraculo_points=4.0, jp_player=_jp_with_sf(892)),
        _row(oraculo_matched=False, jp_player=_jp_with_sf(300)),
    ]
    for row in rows:
        del row["custom_prediction"]
    enriched, blend_ran = imf._blended_rows(rows)
    assert blend_ran is False
    assert enriched[0]["custom_prediction"] == 892


def test_a_thin_table_of_a_blending_request_is_still_marked_as_blended():
    """One row in four with points: the table is not re-judged on its own."""
    from packages.biwenger_tools.api.logic import image_formatter as imf

    rows = [
        {
            **_row(
                oraculo_matched=True, oraculo_points=4.0, jp_player=_jp_with_sf(500)
            ),
            "custom_prediction": 540,
        },
        *[
            {
                **_row(oraculo_matched=False, jp_player=_jp_with_sf(300)),
                "custom_prediction": 300,
            }
            for _ in range(3)
        ],
    ]
    enriched, blend_ran = imf._blended_rows(rows)
    assert blend_ran is True
    assert [row["custom_prediction"] for row in enriched] == [540, 300, 300, 300]


def test_blended_rows_marks_solo_jp_when_coverage_is_high_but_scale_never_arrived():
    """A real production shape: Oráculo has matched every player (coverage
    1.0) but has not scored their fixture yet, so the scale — which needs
    positive points, not just a match — came back `None` and the builder
    added no `custom_prediction` key at all. Every number shown here is the raw JP
    rate, so the header must say so, or it drifts from what the column
    actually displays."""
    from packages.biwenger_tools.api.logic import image_formatter as imf

    rows = [
        _row(oraculo_matched=True, oraculo_points=None, jp_player=_jp_with_sf(300)),
        _row(oraculo_matched=True, oraculo_points=None, jp_player=_jp_with_sf(400)),
    ]
    for row in rows:
        del row["custom_prediction"]
    _, blend_ran = imf._blended_rows(rows)
    assert blend_ran is False


def test_blended_rows_never_recomputes_a_prediction_the_row_already_carries():
    """`custom_prediction` now arrives already computed by the builder from a
    global scale this function does not have. Recomputing a scale from just
    the rows in front of it — the defect this change closes — would blend
    the first row to a different number than the one the builder committed
    to."""
    from packages.biwenger_tools.api.logic import image_formatter as imf

    rows = [
        _row(
            oraculo_matched=True,
            oraculo_points=4.0,
            jp_player=_jp_with_sf(430),
            custom_prediction=999,
        ),
        _row(oraculo_matched=True, oraculo_points=3.0, jp_player=_jp_with_sf(300)),
        _row(oraculo_matched=True, oraculo_points=5.0, jp_player=_jp_with_sf(500)),
    ]
    enriched, blend_ran = imf._blended_rows(rows)
    assert blend_ran is True
    assert enriched[0]["custom_prediction"] == 999


def test_blended_rows_falls_back_to_jp_when_the_row_carries_no_prediction():
    """Several call sites still build rows with no `oraculo_index`/scale at all —
    those rows carry no `custom_prediction` key, and must render the plain JP
    rate rather than an em-dash."""
    from packages.biwenger_tools.api.logic import image_formatter as imf

    row = _row(jp_player=_jp_with_sf(300))
    del row["custom_prediction"]
    enriched, _ = imf._blended_rows([row])
    assert enriched[0]["custom_prediction"] == 300


def test_blended_rows_never_crashes_on_a_matched_row_with_no_jp_player():
    """A real production shape: Oráculo matched him but the JP name-match
    failed. `custom_prediction` needs a JP number to blend against, so this
    row must come out with no projection rather than raising."""
    from packages.biwenger_tools.api.logic import image_formatter as imf

    rows = [_row(oraculo_matched=True, oraculo_points=4.0, jp_player=None)]
    enriched, _ = imf._blended_rows(rows)
    assert enriched[0]["custom_prediction"] is None


# --- the table sorts and shades by the number it shows ---------------------


def _shown_row(name, jp_sf, custom=None):
    return {
        "name": name,
        "jp_player": {"predict": [{"type": 2, "rate": jp_sf}], "status": "ok"},
        "custom_prediction": custom,
    }


def test_the_table_sorts_by_the_projection_it_displays():
    """The blend moves players past each other. Sorting by the JP rate
    underneath leaves the Proyección column visibly unsorted — Juan Iglesias
    blended to 472 sat below a 437 in the rendered photo."""
    from packages.biwenger_tools.api.player_formatting import sort_key_sf_desc

    rows = [_shown_row("Canales", 461, 437), _shown_row("Iglesias", 430, 472)]
    order = [r["name"] for r in sorted(rows, key=sort_key_sf_desc, reverse=True)]
    assert order == ["Iglesias", "Canales"]


def test_a_row_without_a_blend_sorts_on_its_jp_rate():
    from packages.biwenger_tools.api.player_formatting import sort_key_sf_desc

    rows = [_shown_row("Bajo", 200), _shown_row("Alto", 600)]
    order = [r["name"] for r in sorted(rows, key=sort_key_sf_desc, reverse=True)]
    assert order == ["Alto", "Bajo"]


def test_the_colour_band_follows_the_blended_number():
    """A player the blend lifts across a threshold must be shaded for where he
    landed, not where JP left him."""
    from packages.biwenger_tools.api.player_formatting import (
        band_for_score,
        shown_score,
    )

    lifted = _shown_row("Dmitrovic", 404, 461)
    assert band_for_score(shown_score(lifted)) == band_for_score(461)


def test_shown_score_is_none_when_there_is_no_projection_at_all():
    from packages.biwenger_tools.api.player_formatting import shown_score

    assert shown_score({"name": "X", "jp_player": None}) is None


# --- /saldos ---------------------------------------------------------------


def test_build_cash_image_returns_a_png():
    """One row per manager with full figures, and the trust notes underneath,
    including a warning line — the renderer must not choke on either."""
    rows = [
        {"name": "La Luceneta", "cash": 35_954_400, "max_bid": 52_386_900},
        {"name": "Farolillo", "cash": 16_376_085, "max_bid": 29_556_085, "is_me": True},
        {"name": "El Tercer Reich", "cash": 89_890, "max_bid": 16_892_390},
    ]
    notes = [
        "✅ Tu saldo reconstruido cuadra con Biwenger.",
        "⚠️ Movimientos de un tipo desconocido en el tablón (loan).",
    ]
    png = build_cash_image(rows, "💰 Saldos", notes)
    assert png[:8] == b"\x89PNG\r\n\x1a\n"


def test_a_long_note_wraps_instead_of_widening_the_cash_image():
    """28/10: one note ran past the canvas, the tight crop widened the image to
    fit it, and the tables and title slid off centre."""
    import struct

    rows = [{"name": "A", "cash": 1, "max_bid": 2}]

    def width(png: bytes) -> int:
        return struct.unpack(">I", png[16:20])[0]

    short = build_cash_image(rows, "Saldos", ["Nota corta."])
    long = build_cash_image(rows, "Saldos", ["palabra " * 40])
    assert width(long) == width(short)


def test_build_cash_image_shows_money_in_clauses():
    rows = [
        {
            "name": "La Luceneta",
            "cash": 5_000_000,
            "max_bid": 30_000_000,
            "in_clauses": 12_500_000,
            "recoverable": 9_375_000,
        },
        {
            "name": "Farolillo",
            "cash": 1_000_000,
            "max_bid": 9_000_000,
            "in_clauses": 0,
            "recoverable": 0,
            "is_me": True,
        },
    ]
    with patch("matplotlib.axes.Axes.table", wraps=None) as table:
        table.return_value.get_celld.return_value = {}
        build_cash_image(rows, "Saldos", [])
    headers = table.call_args_list[0].kwargs["colLabels"]
    cells = table.call_args_list[0].kwargs["cellText"]
    assert "En cláusulas" in headers
    assert "12.500.000" in cells[0][headers.index("En cláusulas")]


def test_build_cash_image_draws_the_exposure_block():
    """The top-3 block adds a second table; the image grows rather than
    squeezing the first one."""
    rows = [{"name": "Luceneta", "cash": 1, "max_bid": 2}]
    exposure = [
        {
            "name": "Gueye",
            "projection": 557,
            "value": 8_050_000,
            "clause": 12_500_025,
            "by_cash": 3,
            "by_max_bid": 3,
            "locked_until": None,
        },
        {
            "name": "Parrott",
            "projection": None,
            "value": 4_960_000,
            "clause": 10_878_292,
            "by_cash": 3,
            "by_max_bid": 3,
            "locked_until": 4_102_444_800,
        },
    ]
    plain = build_cash_image(rows, "Saldos", [])
    with_block = build_cash_image(rows, "Saldos", [], exposure=exposure)
    assert with_block[:8] == b"\x89PNG\r\n\x1a\n"
    from PIL import Image

    height = lambda png: Image.open(io.BytesIO(png)).size[1]  # noqa: E731
    assert height(with_block) > height(plain)


def test_a_grouped_table_keeps_the_order_it_is_given():
    """`/top` groups rows by manager; sorting by projection would mix them."""
    rows = [
        {"name": "Low", "price": 1, "custom_prediction": 100, "Mánager": "A"},
        {"name": "High", "price": 1, "custom_prediction": 900, "Mánager": "B"},
    ]
    with patch(
        "packages.biwenger_tools.api.logic.image_formatter._row_data",
        side_effect=lambda row, extra: [row["name"]] * 9,
    ) as row_data:
        build_table_image(rows, "Top", extra_cols=["Mánager"], keep_order=True)
    assert [c.args[0]["name"] for c in row_data.call_args_list] == ["Low", "High"]


def test_a_grouped_table_opens_each_group_with_a_header_row():
    """`/top`'s seven managers read as seven blocks: a header row naming the
    manager, then his players, rather than one column repeating the name."""
    from packages.biwenger_tools.api.logic.image_formatter import (
        _GROUP_HEADER,
        _with_group_headers,
    )

    rows = [
        {"name": "a", "M": "Lucena"},
        {"name": "b", "M": "Lucena"},
        {"name": "c", "M": "Manu"},
    ]
    out = _with_group_headers(rows, "M")
    assert [r.get(_GROUP_HEADER) or r["name"] for r in out] == [
        "Lucena",
        "a",
        "b",
        "Manu",
        "c",
    ]


def test_a_grouped_table_renders():
    rows = [
        {"name": "Raphinha", "price": 1, "custom_prediction": 900, "M": "Lucena"},
        {"name": "Isco", "price": 1, "custom_prediction": 500, "M": "Fabio"},
    ]
    png = build_table_image(rows, "Top", keep_order=True, group_by="M")
    assert png[:8] == b"\x89PNG\r\n\x1a\n"


def test_a_table_can_hide_a_base_column():
    """`/top` drops `Juega`; the status marker still flags who is out."""
    rows = [{"name": "Isco", "price": 1, "custom_prediction": 500, "M": "Fabio"}]
    with patch("matplotlib.axes.Axes.table") as table:
        cell = table.return_value.__getitem__.return_value
        cell.get_text.return_value = MagicMock()
        # The group header's band is laid at the cell's place.
        cell.get_x.return_value = cell.get_y.return_value = 0.0
        cell.get_height.return_value = 0.1
        table.return_value.get_zorder.return_value = 10
        build_table_image(rows, "Top", group_by="M", hide_cols=("Juega",))
    headers = table.call_args.kwargs["colLabels"]
    assert "Juega" not in headers and "Jugador" in headers
    assert all(len(r) == len(headers) for r in table.call_args.kwargs["cellText"])


def test_a_row_the_caller_marks_is_drawn_dim():
    """`/top` greys out a player who cannot be claused yet: not worth reading,
    and not red, which says he does not play."""
    from packages.biwenger_tools.api.logic.image_formatter import _DIM_INK

    rows = [
        {"name": "Locked", "price": 1, "custom_prediction": 500, "lock": True},
        {"name": "Open", "price": 1, "custom_prediction": 400, "lock": False},
    ]
    cells = {}

    def cell_at(key):
        return cells.setdefault(key, MagicMock())

    with patch("matplotlib.axes.Axes.table") as table:
        table.return_value.__getitem__.side_effect = cell_at
        build_table_image(rows, "Top", keep_order=True, dim=lambda r: r["lock"])
    name_col = 1
    locked = cells[(1, name_col)].get_text.return_value.set_color.call_args.args[0]
    opened = cells[(2, name_col)].get_text.return_value.set_color.call_args.args[0]
    assert locked == _DIM_INK
    assert opened != _DIM_INK


def test_a_rival_squad_keeps_its_type_size_and_every_cell_fits():
    """One long Oráculo cell used to shrink a rival's whole squad to 3.5 pt,
    because matplotlib fits the type to the widest text. The type stays at
    its set size and the columns are wide enough for what they hold."""
    import matplotlib.table as mtable

    from packages.biwenger_tools.api.logic import image_formatter

    drawn: list[tuple[float, list]] = []
    original_draw = mtable.Table.draw

    def measuring_draw(self, renderer):
        original_draw(self, renderer)
        drawn.append(_measure(self, renderer))

    def row(name, oraculo=None):
        return {
            "name": name,
            "position_id": 3,
            # The widest Pos a player can carry: three positions.
            "alt_positions": [2, 4],
            "price": 24_700_000,
            "Clausulable": "No (6d)",
            "Cláusula": "54.1M",
            "oraculo": oraculo,
        }

    rows = [row("Raphinha", "14.0 ★★★ gol·asis·del·cap")]
    rows += [row(f"Jugador {i}") for i in range(12)]
    with (
        patch.object(mtable.Table, "draw", measuring_draw),
        patch.object(
            image_formatter, "_oraculo_cell", lambda r: r.get("oraculo") or "—"
        ),
    ):
        build_table_image(
            rows,
            "Unión deportiva la paja en el ojo",
            extra_cols=["Clausulable", "Cláusula"],
        )

    smallest, spilled = drawn[-1]
    assert smallest >= 8.5
    assert spilled == []


def _measure(table, renderer) -> tuple[float, list]:
    """The smallest type in a drawn table, and every visible cell whose text
    runs past either side of its cell or is taller than its row. A group
    label is drawn unclipped on purpose, across its row."""
    spilled = []
    for (i, j), cell in table._cells.items():
        if not cell.get_visible():
            continue
        text, box = cell.get_text(), cell.get_window_extent(renderer)
        extent = text.get_window_extent(renderer)
        sideways = extent.x0 < box.x0 or extent.x1 > box.x1
        if (sideways and text.get_clip_on()) or extent.height > box.height:
            spilled.append((i, j, text.get_text()))
    return min(c.get_fontsize() for c in table._cells.values()), spilled


def _drawn_tables(render) -> list[tuple[float, list]]:
    import matplotlib.table as mtable

    drawn: list[tuple[float, list]] = []
    original_draw = mtable.Table.draw

    def measuring_draw(self, renderer):
        original_draw(self, renderer)
        drawn.append(_measure(self, renderer))

    with patch.object(mtable.Table, "draw", measuring_draw):
        render()
    return drawn


def test_top_s_seven_blocks_of_five_keep_their_rows_apart():
    """`/top` stacks every manager's five best: 42 rows. The canvas grows with
    them instead of letting the lines run into each other, and a long
    manager's name runs across its header row."""
    from packages.biwenger_tools.api.logic import top_players

    blocks = [
        (
            name,
            [
                {"name": f"Jugador {k}", "position_id": 3, "price": 9_000_000}
                for k in range(5)
            ],
        )
        for name in ["Unión deportiva la paja en el ojo"] + [f"M{i}" for i in range(6)]
    ]
    drawn = _drawn_tables(
        lambda: build_table_image(
            top_players.rows_for_image(blocks, {}),
            "Top 5 por mánager",
            extra_cols=top_players.EXTRA_COLS,
            keep_order=True,
            group_by=top_players.GROUP_KEY,
            hide_cols=top_players.HIDDEN_COLS,
        )
    )
    smallest, spilled = drawn[-1]
    assert smallest >= 8.5
    assert spilled == []


def test_the_cash_tables_keep_their_type_size_and_every_cell_fits():
    rows = [
        {
            "name": "Unión deportiva la paja en el ojo",
            "cash": -31_173_127,
            "in_clauses": 36_955_591,
            "max_bid": 57_755_627,
            "is_me": True,
        }
    ]
    exposure = [
        {
            "name": "Aubameyang",
            "projection": 1243,
            "value": 12_290_000,
            "clause": 18_492_187,
            "by_cash": 4,
            "by_max_bid": 2,
            "locked_until": None,
        }
    ]
    drawn = _drawn_tables(
        lambda: build_cash_image(rows, "Saldos", ["Una nota."], exposure=exposure)
    )
    for smallest, spilled in drawn:
        assert smallest >= 9
        assert spilled == []


def _deuteranopia_lab(hex_colour: str) -> tuple[float, float, float]:
    """CIELAB of a colour as a deuteranope sees it (Machado et al., full severity)."""
    import math

    def linear(c: int) -> float:
        c /= 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    rgb = [linear(int(hex_colour[i : i + 2], 16)) for i in (1, 3, 5)]
    m = [
        [0.367322, 0.860646, -0.227968],
        [0.280085, 0.672501, 0.047413],
        [-0.011820, 0.042940, 0.968881],
    ]
    r, g, b = (
        max(0.0, min(1.0, sum(m[i][j] * rgb[j] for j in range(3)))) for i in range(3)
    )
    x = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.9505
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    z = (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.089

    def f(t: float) -> float:
        return (
            math.copysign(abs(t) ** (1 / 3), t)
            if t > 0.008856
            else 7.787 * t + 16 / 116
        )

    return 116 * f(y) - 16, 500 * (f(x) - f(y)), 200 * (f(y) - f(z))


def test_the_projection_ramp_stays_apart_from_red_for_a_deuteranope():
    """Green bands sat 12 apart from "does not play" red under deuteranopia;
    the ramp is chosen so every step stays far from it."""
    import math

    from packages.biwenger_tools.api.logic import image_formatter as imf

    red = _deuteranopia_lab(imf._CRITICAL)
    for band in ("low", "mid", "high"):
        assert math.dist(_deuteranopia_lab(imf._BAND_FG[band]), red) >= 40, band


def test_a_team_name_with_dollars_does_not_break_the_cash_image():
    """matplotlib reads `$...$` as mathtext; an unescaped `$$ Team $$` raised."""
    rows = [
        {"name": "$$ Team $$", "cash": 1, "max_bid": 2, "in_clauses": 0},
        {"name": "Ca$h FC", "cash": 3, "max_bid": 4, "in_clauses": 0},
    ]
    exposure = [
        {
            "name": "$x$",
            "projection": 5,
            "value": 1,
            "clause": 2,
            "by_cash": 0,
            "by_max_bid": 0,
            "locked_until": None,
        }
    ]
    png = build_cash_image(rows, "Saldos", ["$$ nota $$"], exposure=exposure)
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
