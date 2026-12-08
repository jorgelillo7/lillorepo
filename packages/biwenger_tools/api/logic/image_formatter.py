"""Generates PNG table images for Telegram using matplotlib."""

import io
import textwrap
import time
import unicodedata
from collections.abc import Callable
from datetime import datetime

import matplotlib

matplotlib.use("Agg")  # non-interactive backend, must be set before pyplot import
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.artist import Artist  # noqa: E402
from matplotlib.offsetbox import (  # noqa: E402
    AnchoredOffsetbox,
    HPacker,
    TextArea,
    VPacker,
)
from matplotlib.patches import Rectangle  # noqa: E402
from matplotlib.transforms import Bbox, ScaledTranslation  # noqa: E402

from core.constants import MADRID_TZ  # noqa: E402
from packages.biwenger_tools.api.logic import custom_prediction as cp  # noqa: E402
from packages.biwenger_tools.api.logic.rows import clausulable_str  # noqa: E402
from packages.biwenger_tools.api.player_formatting import (  # noqa: E402
    SCORE_SF,
    availability,
    band_for_score,
    count_availability,
    count_bands,
    count_bench,
    is_bench,
    play_status_label,
    short_position,
    shown_score,
    sort_key_sf_desc,
)
from packages.biwenger_tools.sdk.jp import get_predict_rate  # noqa: E402

# Three colour jobs, and only three. Dark surface: the table is read on a
# phone, in Telegram, which is dark for most of the day.
#
# Availability is a *status*: reserved hues, never reused for anything else, and
# never carrying meaning alone — the reason is spelled out beside it.
#
# Not being a certain starter is the third job — left out of the projected
# eleven, or listed as a doubt — and it is a state rather than a quantity or an
# injury. It gets amber, its own reserved hue: such a player is available (so
# he is not red) and his projection is whatever it is (so he is not a step on
# the violet ramp). Amber measures normal-vision
# ΔE 15.6 against the reserved red — the pair a reader must never confuse,
# because "no juega" and "sale del banquillo" are different news.
#
# The projection is *magnitude*, so it is one hue stepped dark→light. Light is
# the high end here: on a dark surface, brightness is what reads as "more". It
# used to be green/amber/grey, which is a rainbow for a quantity: three hues
# imply three kinds, not three amounts.
#
# The chrome is the web's dark theme (`web/DESIGN.md`): the pitch-green
# surfaces, lines and inks, with amber and red from its warn and danger tokens.
# The projection ramp is blue, not the web's green: green sits close to the
# reserved red under deuteranopia, and both appear in this same table, so a
# reader with the commonest colour blindness could not tell "projects well"
# from "does not play". The ramp is one hue, monotone in lightness, every step
# clears 3:1 on the row, and a test holds each step far from the red.
_SURFACE = "#0b120e"
_INK = "#edf2ee"
_INK_SOFT = "#c3cfc7"
_INK_FAINT = "#93a399"

# Row tints are the faintest legible step off the surface: the row's job is to
# group, and anything stronger competes with the data for the reader's eye.
_ROW_BG = {
    "plays": "#131c17",
    "out": "#3a1613",
    "unknown": "#111915",
}
_BENCH_BG = "#3a2a0a"
_CRITICAL = "#ff9d92"
_GOOD = "#4fcb86"
_BENCH = "#f5c069"

# Projected score, low -> high.
_BAND_FG = {
    "low": "#5b8fd6",
    "mid": "#86aef0",
    "high": "#bcd3ff",
    "none": "#6b7d72",
}

# Chrome stays neutral so a hue never means "header" and "high projection" at
# once — a colour that labels furniture cannot also label data.
_HEADER_BG = "#1a2620"
_HEADER_FG = "#edf2ee"
_TITLE_FG = "#edf2ee"
_EDGE = "#26332b"
# The marker for a player with nothing to report. Deliberately near the
# surface: eleven of these in a column of fifteen, and anything more legible
# competes with the three that are the reason the column exists.
_MARK_QUIET = "#3a4a40"
# A row the reader may skip (`dim`): the "no projection" grey, far enough
# below the body ink to read as set aside, still legible on the surface.
_DIM_INK = _BAND_FG["none"]

# The bench marker. A filled circle starts, a hollow one comes on later — the
# shape carries it, so the amber is reinforcement rather than the only signal.
# Both are BMP glyphs: `_strip_emoji` exists because matplotlib draws a
# dotted-circle placeholder for anything above it, and a 🪑 would land there.
_MARK_STARTS = "●"
_MARK_BENCH = "○"
_MARK_OUT = "\u2715"

# Base columns: (header, relative_width). Keep header and width together so
# adding/removing a column is a single-line edit instead of two parallel lists.
#
# `JP` and `Oráculo` are the raw inputs to `Proyección`, shown beside it so
# the blend stays arguable without leaving Telegram (see the Oráculo design's
# "Three columns, not one"). Both are *base* columns, not `extra_cols` — they
# widen `_BASE_FIG_WIDTH_IN` accordingly, below.
#
# `Jugador` is sized to the 22-character cut every name gets, not to the
# widest column it used to be, and there is no streak column: nobody read it,
# and the room went to the `Calendario` extra column the views now carry.
_BASE_COLUMNS: list[tuple[str, float]] = [
    ("", 0.03),
    ("Jugador", 0.18),
    ("Pos", 0.14),
    ("Precio", 0.09),
    ("JP", 0.08),
    ("Oráculo", 0.26),
    ("Proyección", 0.16),
    ("Juega", 0.12),
]
# Extra columns by what they hold: the clause pair is short ("No (6d)",
# "54.1M"); anything else (the fixture run) keeps the wide default.
_EXTRA_COL_WIDTHS = {"Clausulable": 0.14, "Cláusula": 0.10}
_EXTRA_COL_WIDTH = 0.18
# The least height a row needs for its type (8.5 pt plus its padding).
_ROW_MIN_IN = 0.21
# Where the legend starts, under the top of the canvas.
_LEGEND_BELOW_TITLE_IN = 0.36


def _extra_width(header: str) -> float:
    return _EXTRA_COL_WIDTHS.get(header, _EXTRA_COL_WIDTH)


# Canvas width for a table with no extra columns; the clause views scale up
# from it in proportion to what they add.
#
# `fig_w` below only rescales for `extra_cols`, so a change to the *base*
# columns has to move the canvas here too — the clause view once came out at
# 1122px for a 15-player squad when extra weight landed on an unwidened
# canvas. Scaled with the base weight (1.06) so every column keeps its
# absolute width.
_BASE_FIG_WIDTH_IN = 11.0

# These are read on a phone, and read by zooming in — the row you care about
# is one of fifteen at six-point type. 200 dpi over the old 150 is a third
# more pixels on each axis for a file still well inside Telegram's limit
# (the widest table here lands around 300 KB against a 10 MB cap).
_DPI = 200


# Modifiers that only exist to decorate an adjacent emoji: variation
# selectors, the zero-width joiner and the combining keycap. They sit inside
# the BMP, so dropping only the astral plane leaves them orphaned — and an
# orphaned modifier is what matplotlib draws as a dotted-circle placeholder.
_EMOJI_MODIFIERS = frozenset([0x200D, 0x20E3] + list(range(0xFE00, 0xFE10)))


def _strip_emoji(text: str) -> str:
    """Remove emoji and anything left behind that only decorated one.

    `🛡️` is two codepoints — the shield above the BMP plus U+FE0F. Removing
    the shield alone left the selector standing, which is why the squad image
    carried a stray glyph where its icon should have been.
    """
    return "".join(
        c for c in text if ord(c) <= 0xFFFF and ord(c) not in _EMOJI_MODIFIERS
    ).strip()


def _price_exact(price) -> str:
    """Show price with one decimal place (e.g. 24.5M) instead of rounding."""
    if not price:
        return "0"
    m = int(price) / 1_000_000
    return f"{m:.1f}M" if price % 1_000_000 else f"{int(m)}M"


def _pos_str(row: dict) -> str:
    """Primary position + alt positions, e.g. 'DEF/MED'."""
    primary = short_position(row.get("position_id"))
    alts = row.get("alt_positions") or []
    if alts:
        return "/".join([primary] + [short_position(a) for a in alts[:2]])
    return primary


# Five blocks of projected score, so the eye ranks players without reading a
# number. The thresholds are the same ones `sf_band` uses.
_BAR_MAX = 500


def _sf_bar(sf) -> str:
    """`▮▮▮▯▯ 328` — the projection as a shape first and a number second."""
    if sf is None:
        return "—"
    filled = max(1, min(5, round(sf / _BAR_MAX * 5)))
    return "\u25ae" * filled + "\u25af" * (5 - filled) + f" {sf}"


def _mark(jp_player: dict | None) -> str:
    """The marker glyph: he starts, he comes on, or he is not there at all.

    Availability wins over the bench: an injured substitute is out, and two
    marks for one player is how a reader stops trusting the column.
    """
    if availability(jp_player) == "out":
        return _MARK_OUT
    return _MARK_BENCH if is_bench(jp_player) else _MARK_STARTS


def _row_bg(jp_player: dict | None) -> str:
    """The row tint. Availability first — an injured substitute is out, and
    saying "banquillo" about him would bury the news that matters."""
    state = availability(jp_player)
    if state == "plays" and is_bench(jp_player):
        return _BENCH_BG
    return _ROW_BG[state]


def _jp_cell(sf) -> str:
    """The raw JP number, or an em-dash when JP carries nothing for him."""
    return "—" if sf is None else str(sf)


def _oraculo_cell(row: dict) -> str:
    """`points ★★ gol·asis` — one star per qualifying list, then every list
    named (a bare star did not say which) — or an em-dash for "no
    opinion". Matching the player and having a projection are different
    states (`oraculo_matched=True` with `oraculo_points=None` is still "no
    opinion yet"); only the second earns a number."""
    if not row.get("oraculo_matched"):
        return "—"
    points = row.get("oraculo_points")
    if points is None:
        return "—"
    stars = "★" * len(cp.qualifying_lists(row))
    parts = [f"{points:.1f}", stars, cp.list_labels(row)]
    return " ".join(p for p in parts if p)


def _blended_rows(rows: list[dict]) -> tuple[list[dict], bool]:
    """Every row, its `custom_prediction` untouched, and whether the blend ran.

    `custom_prediction` is already on the row by the time it gets here:
    `logic/rows.py` computed it from the request's one scale, or left the key
    off when the request does not blend (Oráculo unread, or covering too few
    players league-wide). Recomputing or re-deciding it here from just these
    rows let the same player render a different number depending on who
    shared his table. A row without the key falls back to the plain JP rate,
    and the header says so.
    """
    blend_ran = any("custom_prediction" in row for row in rows)
    enriched = []
    for row in rows:
        custom = row.get("custom_prediction")
        if custom is None:
            custom = get_predict_rate(row.get("jp_player"), SCORE_SF)
        enriched.append({**row, "custom_prediction": custom})
    return enriched, blend_ran


def _projection_header(blend_ran: bool) -> str:
    """`Proyección` normally; `Proyección (JP)` when the blend did not run.

    Text carries the meaning on its own — this file's own colour rule is
    that hue only ever reinforces a shape or a word, never stands alone.
    """
    return "Proyección" if blend_ran else "Proyección (JP)"


def _titled(title: str, blend_ran: bool) -> str:
    """The title's own marker, beside the column header's."""
    return title if blend_ran else f"{title} (solo JP)"


def _row_data(row: dict, extra_cols: list[str]) -> list[str]:
    jp = row.get("jp_player")
    sf = get_predict_rate(jp, SCORE_SF) if jp else None
    cells = [
        _mark(jp),
        _strip_emoji(row.get("name", ""))[:22],
        _pos_str(row),
        _price_exact(row.get("price", 0)),
        _jp_cell(sf),
        _oraculo_cell(row),
        _sf_bar(row.get("custom_prediction")),
        play_status_label(jp),
    ]
    for col in extra_cols:
        cells.append(str(row.get(col, "")))
    return cells


def _row_of(parts: list[tuple[str, str]]) -> HPacker:
    """One legend line. `HPacker` measures each run and spaces them for real —
    the previous version advanced x by character count, which drifted as soon
    as the figure widened for extra columns and collided with the table."""
    return HPacker(
        children=[
            TextArea(text, textprops={"color": color, "fontsize": 9})
            for text, color in parts
        ],
        pad=0,
        sep=6,
        align="baseline",
    )


def total_value(rows: list[dict]) -> str:
    """The squad's worth: every row's cf-base price, formatted like the column.

    Squads only. The market table's rows are other people's players, so
    summing them would answer a question nobody asked.
    """
    return _price_exact(sum(r.get("price") or 0 for r in rows))


def _draw_status_summary(ax, rows: list[dict], show_total_value: bool) -> None:
    """Two lines because there are two questions, and one line answering both
    is what made a fit starter with a modest forecast read like an injury.

    Who can play, then how the ones who play are projected.
    """
    plays, out, unknown = count_availability(rows)
    first = [
        (f"{len(rows)} jugadores", _INK_SOFT),
        ("\u25cf", _GOOD),
        (f"{plays} juegan", _INK),
    ]
    if out:
        first += [("\u25cf", _CRITICAL), (f"{out} no juegan", _INK)]
    if unknown:
        first += [("\u25cf", _INK_FAINT), (f"{unknown} sin datos", _INK)]
    bench = count_bench(rows)
    if bench:
        # Inside "juegan", not beside it: a substitute or a doubt is fit and
        # available, and moving either out of that count would contradict the
        # row colour.
        first += [(_MARK_BENCH, _BENCH), (f"{bench} no salen de inicio", _INK)]
    if show_total_value:
        first += [
            ("\u00b7", _INK_FAINT),
            ("valor", _INK_SOFT),
            (total_value(rows), _INK),
        ]
    lines: list[Artist] = [_row_of(first)]

    high, mid, low = count_bands(rows)
    if high or mid or low:
        lines.append(
            _row_of(
                [
                    ("de los que juegan:", _INK_SOFT),
                    (f"\u25ae\u25ae\u25ae {high} alto", _BAND_FG["high"]),
                    (f"\u25ae\u25ae {mid} medio", _BAND_FG["mid"]),
                    (f"\u25ae {low} bajo", _INK_FAINT),
                ]
            )
        )
    box = AnchoredOffsetbox(
        loc="upper left",
        child=VPacker(children=lines, pad=0, sep=3, align="left"),
        # A fixed distance under the title, whatever the canvas height: as a
        # fraction of the axes it sat right against the title on short tables.
        bbox_to_anchor=(0.0, 1.0),
        bbox_transform=ax.transAxes
        + ScaledTranslation(0, -_LEGEND_BELOW_TITLE_IN, ax.figure.dpi_scale_trans),
        frameon=False,
        borderpad=0,
        pad=0,
    )
    ax.add_artist(box)


def _draw_generated_stamp(ax) -> None:
    """When this picture was made, in the corner where nothing else lives.

    Bottom right, under the last row and right-aligned: the table grows
    downward and its rightmost column is the shortest text on the row, so
    that corner is the one place a line can go without displacing anything.
    Muted ink and small type — it is provenance, and provenance that competes
    with the data has been put in the wrong place.

    Worth having at all because these arrive as photos in a chat and outlive
    the morning they describe: scrolled back to a week later, a squad table
    with no date is indistinguishable from today's.
    """
    ax.text(
        1.0,
        -0.02,
        datetime.now(MADRID_TZ).strftime("%d/%m/%Y %H:%M"),
        transform=ax.transAxes,
        fontsize=7,
        ha="right",
        va="top",
        color=_INK_FAINT,
    )


# Marks a header row inserted by `group_by`; a key no player row carries.
_GROUP_HEADER = "_group_header"


def _with_group_headers(rows: list[dict], key: str) -> list[dict]:
    """`rows` with a header row before each run of the same `key` value."""
    out: list[dict] = []
    last: object = object()
    for row in rows:
        if row.get(key) != last:
            out.append({_GROUP_HEADER: str(row.get(key) or "—")})
            last = row.get(key)
        out.append(row)
    return out


def build_table_image(
    rows: list[dict],
    title: str,
    extra_cols: list[str] | None = None,
    show_total_value: bool = False,
    keep_order: bool = False,
    group_by: str | None = None,
    hide_cols: tuple[str, ...] = (),
    dim: Callable[[dict], bool] | None = None,
) -> bytes:
    """Returns PNG bytes of a styled player table, best projection first —
    or in the order given with `keep_order`, for a table already grouped.
    `group_by` names a row key: each run of the same value opens with a
    header row carrying it, so blocks read apart without a colour.
    `hide_cols` drops base columns by header (`/top` drops `Juega`; the
    status marker in the first column still flags who is out).
    `dim` greys out every row it answers True for, the marker aside: a row
    not worth reading, which is not the same news as red's "does not play".

    `show_total_value` adds the summed cf-base price of the rows to the
    header. Off by default because the same renderer draws the market, where
    the total would be the price of other people's players.

    Blends the Oráculo projection into `Proyección` here, per table: rows
    already carry `oraculo_matched`/`oraculo_points`/`oraculo_lists` from
    `logic/rows.py` if the caller passed an `oraculo_index` through, and an
    empty read (or one below `ORACULO_MIN_COVERAGE`) falls back to plain JP
    — marked in both the column header and the title, never silently.
    """
    extra_cols = extra_cols or []
    rows, blend_ran = _blended_rows(rows)
    title = _titled(title, blend_ran)
    base_headers = [h for h, _ in _BASE_COLUMNS]
    base_widths = [w for _, w in _BASE_COLUMNS]
    proj_col = base_headers.index("Proyección")
    display_headers = list(base_headers)
    if not blend_ran:
        display_headers[proj_col] = _projection_header(blend_ran)
    headers = display_headers + extra_cols

    sorted_rows = (
        list(rows) if keep_order else sorted(rows, key=sort_key_sf_desc, reverse=True)
    )
    name_col = base_headers.index("Jugador")
    display_rows = (
        _with_group_headers(sorted_rows, group_by) if group_by else sorted_rows
    )

    def _cells(row: dict) -> list[str]:
        if _GROUP_HEADER in row:
            cells = [""] * (len(base_headers) + len(extra_cols))
            cells[name_col] = _plain(row[_GROUP_HEADER])
            return cells
        return _row_data(row, extra_cols)

    # Columns kept, by their position in the full layout; every index below
    # is remapped through it, so a hidden column is simply never styled.
    keep = [j for j, h in enumerate(base_headers + extra_cols) if h not in hide_cols]
    at = {orig: new for new, orig in enumerate(keep)}
    headers = [headers[j] for j in keep]
    cell_data = [[cells[j] for j in keep] for cells in map(_cells, display_rows)]
    cell_colors = [
        [_HEADER_BG if _GROUP_HEADER in row else _row_bg(row.get("jp_player"))]
        * len(headers)
        for row in display_rows
    ]

    n_rows = len(cell_data)
    n_cols = len(headers)
    # Widen the figure by exactly what the extra columns weigh.
    #
    # Column widths are normalised over their total, so every column added
    # shrinks all the others. The figure used to grow a flat 0.2 in per extra
    # column, which nowhere near covered it: the clause view carries two
    # extras worth 0.36 against the base's 0.86, so the base columns lost 30%
    # of their width while the canvas gained 4%. A fifteen-player squad came
    # out 1122 px wide — narrower per column than the seven-column view — and
    # unreadable as soon as anyone zoomed in.
    base_weight = sum(base_widths)
    total_weight = base_weight + sum(_extra_width(h) for h in extra_cols)
    fig_w = _BASE_FIG_WIDTH_IN * total_weight / base_weight
    # Slow height growth so all images stay in the ~750–975 px range at 150 dpi.
    # This keeps Telegram's display-scale consistent across small and large squads.
    fig_h = min(6.5, max(3.5, 4.5 + 0.06 * n_rows))
    # The type is never shrunk (below), so the rows need room for it: past a
    # squad's worth of rows, as in `/top`'s seven blocks of five, the canvas
    # grows rather than letting the lines run into each other.
    fig_h = max(fig_h, 1.2 + (n_rows + 1) * _ROW_MIN_IN)
    # Title plus two legend lines need a fixed number of inches, not a fixed
    # fraction: the figure is 3.5in tall for three players and 6.5in for
    # thirty, so a constant fraction let the table climb into the legend.
    _HEADROOM_IN = 1.2
    table_top = 1 - _HEADROOM_IN / fig_h

    fig, ax = plt.subplots(figsize=(fig_w, fig_h))
    fig.patch.set_facecolor(_SURFACE)
    ax.set_facecolor(_SURFACE)
    ax.axis("off")

    ax.text(
        0.5,
        1.0,
        _strip_emoji(title),
        transform=ax.transAxes,
        fontsize=14,
        fontweight="bold",
        ha="center",
        va="top",
        color=_TITLE_FG,
    )
    _draw_status_summary(ax, sorted_rows, show_total_value)

    col_widths = base_widths + [_extra_width(h) for h in extra_cols]
    col_widths = [col_widths[j] for j in keep]
    total = sum(col_widths)
    col_widths = [w / total for w in col_widths]

    if not cell_data:
        # matplotlib's ax.table raises IndexError on an empty cellText, so
        # an empty squad/market renders a placeholder instead of a table.
        ax.text(
            0.5,
            0.45,
            "Sin jugadores",
            transform=ax.transAxes,
            fontsize=12,
            ha="center",
            va="center",
            color=_INK_SOFT,
        )
    else:
        table = ax.table(
            cellText=cell_data,
            colLabels=headers,
            cellColours=cell_colors,
            cellLoc="left",
            loc="center",
            bbox=Bbox.from_bounds(0, 0, 1, table_top),
        )
        # matplotlib shrinks every cell to fit the widest text by default: one
        # long Oráculo cell took a rival's whole squad down to 3.5 pt. The
        # sizes set below are the sizes drawn; the column widths make room.
        table.auto_set_font_size(False)

        for j in range(n_cols):
            cell = table[0, j]
            cell.set_facecolor(_HEADER_BG)
            cell.get_text().set_color(_HEADER_FG)
            cell.get_text().set_fontweight("bold")
            cell.get_text().set_fontsize(10)
            cell.set_edgecolor(_EDGE)

        # The marker and the name are never hidden; the rest may be.
        mark_col = at[0]
        row_name_col = at[name_col]
        sf_col = at.get(proj_col)
        plays_col = at.get(base_headers.index("Juega"))
        # Squad size is a per-league setting, commonly up to 25, so that is the
        # density this has to stay legible at. Below ~18 rows the figure still
        # grows; past that it is capped, so the type gives back the room.
        body_size = 9.5 if n_rows <= 18 else 8.5
        group_rows: list[int] = []
        for i in range(1, n_rows + 1):
            source_row = display_rows[i - 1]
            if _GROUP_HEADER in source_row:
                # The label runs across the whole row: the cells after it are
                # drawn later and would cover a long manager's name, so the
                # row is one band and only the label cell is drawn on it.
                for j in range(n_cols):
                    table[i, j].set_edgecolor(_EDGE)
                    if j > row_name_col:
                        table[i, j].set_visible(False)
                group_rows.append(i)
                text = table[i, row_name_col].get_text()
                text.set_color(_TITLE_FG)
                text.set_fontweight("bold")
                text.set_fontsize(body_size + 0.5)
                continue
            jp = source_row.get("jp_player")
            for j in range(n_cols):
                cell = table[i, j]
                cell.get_text().set_fontsize(body_size)
                cell.set_edgecolor(_EDGE)
                # Every cell gets an explicit ink. matplotlib's default is
                # black, which was invisible on the dark surface for the four
                # columns nothing else recolours (Pos, Precio, Juega).
                cell.get_text().set_color(_INK_SOFT)
            # Three independent signals, three independent colours.
            if sf_col is not None:
                table[i, sf_col].get_text().set_color(
                    _BAND_FG[band_for_score(shown_score(source_row))]
                )
            table[i, row_name_col].get_text().set_color(_INK)
            table[i, mark_col].get_text().set_color(_MARK_QUIET)
            if is_bench(jp):
                # Marker, name and reason together: one glance down the
                # marker column finds every substitute, and the reader who
                # stops on the row gets the word rather than a colour to
                # decode.
                table[i, mark_col].get_text().set_color(_BENCH)
                table[i, row_name_col].get_text().set_color(_BENCH)
                if plays_col is not None:
                    bench_cell = table[i, plays_col].get_text()
                    bench_cell.set_color(_BENCH)
                    bench_cell.set_fontweight("bold")
            if availability(jp) == "out":
                table[i, mark_col].get_text().set_color(_CRITICAL)
                if plays_col is not None:
                    out_cell = table[i, plays_col].get_text()
                    out_cell.set_color(_CRITICAL)
                    out_cell.set_fontweight("bold")

            if dim is not None and dim(source_row):
                for j in range(n_cols):
                    if j != mark_col:
                        table[i, j].get_text().set_color(_DIM_INK)

        for j, width in enumerate(col_widths):
            for i in range(n_rows + 1):
                table[i, j].set_width(width)
        if group_rows:
            fig.canvas.draw()  # lays the cells out, so their places are known
            for i in group_rows:
                first, label = table[i, 0], table[i, row_name_col]
                band = Rectangle(
                    (first.get_x(), first.get_y()),
                    1 - first.get_x(),
                    first.get_height(),
                    transform=ax.transAxes,
                    facecolor=_HEADER_BG,
                    edgecolor=_EDGE,
                    zorder=table.get_zorder() - 0.1,
                )
                ax.add_patch(band)
                for j in range(row_name_col + 1):
                    table[i, j].set_fill(False)
                    table[i, j].visible_edges = ""
                label.get_text().set_clip_on(False)

    _draw_generated_stamp(ax)

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=_DPI, bbox_inches="tight", facecolor=_SURFACE)
    plt.close(fig)
    buf.seek(0)
    return buf.read()


def _eur(amount: int) -> str:
    return f"{amount:,} €".replace(",", ".")


def _plain(text: str) -> str:
    """`_strip_emoji`, plus the pictographs inside the BMP (⭐, ✅, ⚠) that
    DejaVu Sans draws as empty boxes — manager names carry them. `$` is
    escaped: matplotlib reads `$...$` as mathtext, and a team named
    `$$ x $$` would make the whole table raise."""
    kept = "".join(c for c in _strip_emoji(text) if unicodedata.category(c) != "So")
    return kept.strip().replace("$", r"\$")


def _draw_cash_table(ax, headers, cells, widths, bottom, top, bold):
    """One dark table between `bottom` and `top` (axes fraction); column 0
    left-aligned, the rest right-aligned; `bold(i, j)` picks bold body cells."""
    table = ax.table(
        cellText=cells,
        colLabels=headers,
        cellLoc="right",
        colWidths=widths,
        loc="center",
        bbox=[0, bottom, 1, top - bottom],
    )
    # The type is drawn at the sizes set below, never shrunk to fit.
    table.auto_set_font_size(False)
    for (i, j), cell in table.get_celld().items():
        cell.set_edgecolor(_EDGE)
        text = cell.get_text()
        if j == 0:
            cell._loc = "left"
            text.set_horizontalalignment("left")
        if i == 0:
            cell.set_facecolor(_HEADER_BG)
            text.set_color(_HEADER_FG)
            text.set_fontweight("bold")
            text.set_fontsize(9)
            continue
        cell.set_facecolor(_ROW_BG["plays"])
        text.set_color(_INK)
        text.set_fontsize(9.5)
        if bold(i - 1, j):
            text.set_fontweight("bold")


# The cash canvas, and the characters of an 8.5 pt note that fit it.
_CASH_WIDTH_IN = 8.6
_NOTE_WRAP_CHARS = 105


def build_cash_image(
    rows: list[dict],
    title: str,
    notes: list[str],
    exposure: list[dict] | None = None,
) -> bytes:
    """PNG of `/saldos`: manager, cash, money in clauses and maximum bid, in
    the order given.

    `rows` carry `name`, `cash`, `max_bid`, an optional `in_clauses` and an
    optional `is_me`, drawn in bold. `notes` go underneath; a line opening
    with ⚠️ is a warning and is drawn in the critical colour, spelled out in
    words since the font has no emoji. `exposure` (see
    `league_cash.exposure_rows`) adds a second table: the owner's best
    players, their clause and how many rivals reach it.
    """
    exposure = exposure or []
    # Wrapped to the canvas: an unwrapped line runs past it, and the tight
    # crop widens the whole image to fit, pushing the tables off centre.
    note_lines = [
        (wrapped, note.startswith("⚠️"))
        for note in notes
        for wrapped in textwrap.wrap(
            f"Atención: {_plain(note)}" if note.startswith("⚠️") else _plain(note),
            _NOTE_WRAP_CHARS,
        )
    ]
    line_in = 0.42
    main_in = 0.75 + line_in * (len(rows) + 1) + 0.25 * len(note_lines) + 0.25
    expo_in = (0.55 + line_in * (len(exposure) + 1)) if exposure else 0
    fig_h = main_in + expo_in + 0.2
    fig, ax = plt.subplots(figsize=(_CASH_WIDTH_IN, fig_h))
    fig.patch.set_facecolor(_SURFACE)
    ax.set_facecolor(_SURFACE)
    ax.axis("off")

    def y(inches_from_top: float) -> float:
        return 1 - inches_from_top / fig_h

    ax.text(
        0.5,
        1.0,
        _strip_emoji(title),
        transform=ax.transAxes,
        fontsize=14,
        fontweight="bold",
        ha="center",
        va="top",
        color=_TITLE_FG,
    )
    main_top = 0.75
    main_bottom = main_top + line_in * (len(rows) + 1)
    _draw_cash_table(
        ax,
        ["Manager", "Saldo", "En cláusulas", "Puja máx."],
        [
            [
                _plain(r["name"]),
                _eur(r["cash"]),
                _eur(r["in_clauses"]) if r.get("in_clauses") else "—",
                _eur(r["max_bid"]),
            ]
            for r in rows
        ],
        [0.40, 0.20, 0.20, 0.20],
        y(main_bottom),
        y(main_top),
        lambda i, j: rows[i].get("is_me") or j == 3,
    )
    for k, (line, warning) in enumerate(note_lines):
        ax.text(
            0,
            y(main_bottom + 0.1 + 0.25 * k),
            line,
            transform=ax.transAxes,
            fontsize=8.5,
            ha="left",
            va="top",
            color=_CRITICAL if warning else _INK_SOFT,
        )

    if exposure:
        now = time.time()
        expo_title = main_in + 0.1
        ax.text(
            0,
            y(expo_title),
            "Tus mejores por proyección: ¿quién llega a su cláusula?",
            transform=ax.transAxes,
            fontsize=11,
            fontweight="bold",
            ha="left",
            va="top",
            color=_TITLE_FG,
        )
        cells = []
        for e in exposure:
            locked = e["locked_until"] is not None and e["locked_until"] > now
            cells.append(
                [
                    _plain(e["name"]),
                    "—" if e.get("projection") is None else str(e["projection"]),
                    _eur(e["value"]) if e.get("value") else "—",
                    _eur(e["clause"]) if e["clause"] else "—",
                    str(e["by_cash"]),
                    str(e["by_max_bid"]),
                    clausulable_str(e["locked_until"]) if locked else "Sí",
                ]
            )
        _draw_cash_table(
            ax,
            [
                "Jugador",
                "Proyección",
                "Valor",
                "Cláusula",
                "Con saldo",
                "En negativo",
                "Clausulable",
            ],
            cells,
            [0.16, 0.12, 0.16, 0.16, 0.12, 0.14, 0.14],
            y(expo_title + 0.45 + line_in * (len(exposure) + 1)),
            y(expo_title + 0.45),
            lambda i, j: False,
        )

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=_DPI, bbox_inches="tight", facecolor=_SURFACE)
    plt.close(fig)
    buf.seek(0)
    return buf.read()
