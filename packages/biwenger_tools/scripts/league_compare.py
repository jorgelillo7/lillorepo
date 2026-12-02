"""Rank every squad in the league by value and by projection, then by what each
has really scored, to your own chat.

    PYTHONPATH=. python3 packages/biwenger_tools/scripts/league_compare.py \\
        [--write] [--no-season]

Read-only by default. `--write` sends.

After the two rankings it sends the season view: each squad's best eleven by
SofaScore points per game (catalogue, `score=2`) over the formations Biwenger
offers, its weakest line, each starter's clause over his market value and how
many rivals could pay it from cash, and the best unowned players by points per
game (at least six games). `--no-season` leaves it out.

Rival cash is rebuilt from the board archive in Firestore, never from a Biwenger
read, so it can trail the live board; when the archive cannot be read the
payer counts are left out and the message says so.

Deliberately **not** the draft group: this is the message you read to decide
whether to buy, and broadcasting the projection of every rival's squad to the
rivals themselves gives away the only edge the tooling provides.

Not under `scripts/draft/` for the same reason it is useful at all — it asks
about the squads people own today, which after the first clausulazo has nothing
to do with what anybody drafted. The post-draft report answers the same two
questions about the draft, and shares this module's renderer.

Costs one squad read per manager plus the competition payload and one Jornada
Perfecta fetch — about nine requests, the same as the bot's `/analizar TODOS`;
the season view is built from those same reads (plus Firestore for the archive).
"""

import argparse
import sys
from datetime import datetime

from core.constants import MADRID_TZ
from core.sdk.telegram import send_telegram_message
from packages.biwenger_tools.api import config
from packages.biwenger_tools.api.logic import league_compare
from packages.biwenger_tools.api.logic.orchestration import build_context


def main() -> int:
    ap = argparse.ArgumentParser(description="League squads ranked, to your chat")
    ap.add_argument("--write", action="store_true", help="enviar (por defecto: ensayo)")
    ap.add_argument(
        "--no-season", action="store_true", help="omitir el resumen de la temporada"
    )
    args = ap.parse_args()

    ctx = build_context()
    summary, squads = league_compare.collect_with_squads(ctx)
    if not summary:
        print("La liga no devolvió ninguna plantilla.", file=sys.stderr)
        return 1

    today = datetime.now(MADRID_TZ).strftime("%d/%m")
    message = league_compare.render(
        summary,
        title=f"📊 <b>La liga hoy</b> · {today}",
        note=(
            "Valor de mercado actual y SF del mejor once que puede alinear "
            "cada uno (JP + Oráculo); entre paréntesis, la plantilla entera. "
            "Son dos preguntas distintas y por eso van sin combinar: un "
            "equipo caro no es un equipo que puntúe."
        ),
    )
    messages = [message]
    if not args.no_season:
        cash = league_compare.archived_cash(
            config.CURRENT_SEASON, [s["manager_id"] for s in squads.values()]
        )
        report = league_compare.season_report(squads, ctx.biwenger_players, cash)
        messages += league_compare.render_season(
            report,
            title=f"📅 <b>La temporada hasta hoy</b> · {today}",
            note=(
                "Puntos por partido de SofaScore según el catálogo; sin partidos "
                "cuenta 0. «La pagan»: rivales con caja (más el 75 % de lo metido en "
                "sus cláusulas) para pagar la cláusula; la caja sale del archivo "
                "del tablón y puede ir por detrás."
            ),
        )
    print("\n\n".join(messages))

    if not args.write:
        print("\nEnsayo — nada enviado. Repite con --write.")
        return 0

    token, chat = config.TELEGRAM_BOT_TOKEN, config.TELEGRAM_CHAT_ID
    if not (token and chat):
        print("Sin credenciales de Telegram.", file=sys.stderr)
        return 1
    ok = all([send_telegram_message(token, chat, m) for m in messages])
    print("Enviado." if ok else "FALLO al enviar.")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
