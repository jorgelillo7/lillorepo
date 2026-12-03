"""Render every Telegram image the Biwenger bot sends, locally, and say whether it reads.

    python3 scripts/biwenger_images.py OUT_DIR

Draws, from live data and without sending anything: every manager's squad (yours as
"Mi equipo", the rivals with their clause columns), the market, `/top` and `/saldos`.
Each PNG goes to OUT_DIR. For every table drawn it prints the smallest type size and
any visible cell whose text runs past either side of its cell or is taller than its
row. Exits 1 when a table is below 8.5 pt or a cell spills.

Read-only: it reads Biwenger, Jornada Perfecta and Oráculo like `/analizar` does and
writes nothing anywhere but OUT_DIR. It calls providers, so it runs on the lock, never
on the Mac's Python (`packages/biwenger_tools/.claude/CLAUDE.md`): a venv built from
`requirements_lock.txt` on Python 3.14, with the package's `.env` for the credentials,
run from the repo root with `PYTHONPATH=.`.
"""

import os
import sys

import matplotlib

matplotlib.use("Agg")

import matplotlib.table as mtable  # noqa: E402

MIN_POINTS = 8.5
_drawn: list[tuple[str, float, list[str]]] = []
_current = {"image": ""}
_original_draw = mtable.Table.draw


def _measuring_draw(self, renderer):
    _original_draw(self, renderer)
    spilled = []
    for cell in self._cells.values():
        if not cell.get_visible():
            continue
        text, box = cell.get_text(), cell.get_window_extent(renderer)
        extent = text.get_window_extent(renderer)
        sideways = extent.x0 < box.x0 or extent.x1 > box.x1
        if (sideways and text.get_clip_on()) or extent.height > box.height:
            spilled.append(text.get_text()[:30])
    smallest = min(c.get_fontsize() for c in self._cells.values())
    _drawn.append((_current["image"], smallest, spilled))


mtable.Table.draw = _measuring_draw

from packages.biwenger_tools.api import config  # noqa: E402
from packages.biwenger_tools.api.logic import actions, league_cash  # noqa: E402
from packages.biwenger_tools.api.logic.image_formatter import (  # noqa: E402
    build_cash_image,
)
from packages.biwenger_tools.api.logic.orchestration import build_context  # noqa: E402
from packages.biwenger_tools.api.logic.rows import (  # noqa: E402
    build_market_rows,
    build_squad_rows,
)


def _save(out: str, name: str, render) -> None:
    _current["image"] = name
    with open(os.path.join(out, f"{name.replace('/', '-')}.png"), "wb") as fh:
        fh.write(render())


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__.strip().splitlines()[2])
        return 2
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)

    ctx = build_context()
    biwenger = ctx.biwenger
    managers = biwenger.get_league_users(
        config.LEAGUE_DATA_URL, config.NON_PLAYING_MEMBER_IDS
    )
    for manager_id, name in managers.items():
        me = manager_id == biwenger.user_id
        rows = build_squad_rows(
            biwenger.get_manager_squad(config.USER_SQUAD_URL, manager_id),
            ctx.biwenger_players,
            ctx.jp_index,
            ctx.oraculo_index,
            include_clause=not me,
            oraculo_scale=ctx.oraculo_scale,
        )
        title = "Mi equipo" if me else name
        _save(out, title, lambda: actions._squad_image(rows, title, not me))

    market = build_market_rows(
        biwenger.get_market_players(config.MARKET_URL),
        ctx.biwenger_players,
        ctx.jp_index,
        ctx.oraculo_index,
        oraculo_scale=ctx.oraculo_scale,
    )
    _save(out, "Mercado", lambda: actions._market_image(market, "Mercado"))
    _save(out, "top", lambda: actions._read_top()["png"])

    figures, squads, money = actions._cash_figures(biwenger, ctx.biwenger_players)
    best = league_cash.exposed(
        actions._my_clause_rows(ctx, squads[biwenger.user_id]), 3
    )
    exposure = league_cash.exposure_rows(best, actions._rivals(money))
    _save(
        out,
        "saldos",
        lambda: build_cash_image(
            figures["rows"], "Saldos", figures["notes"], exposure=exposure
        ),
    )

    failed = False
    # Saving with a tight crop draws each table twice; report each once.
    for image, smallest, spilled in dict.fromkeys(
        (image, smallest, tuple(spilled)) for image, smallest, spilled in _drawn
    ):
        ok = smallest >= MIN_POINTS and not spilled
        failed |= not ok
        detail = f"  spills: {', '.join(spilled[:6])}" if spilled else ""
        print(f"{'✓' if ok else '✗'} {image}: {smallest:g} pt{detail}")
    print(f"PNGs in {out}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
