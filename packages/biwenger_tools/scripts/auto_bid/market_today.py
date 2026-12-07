"""The day's market as auto-bid saw it: each listing with its rivals and fate.

    PYTHONPATH=. python3 packages/biwenger_tools/scripts/auto_bid/market_today.py \\
        [YYYY-MM-DD]

Read-only: `market_snapshots/{day}` (today by default, Madrid time) and the
public catalogue for names. Prints every listing best projected first, with
its price, seller, the rivals with the cash and a short line for him
(`contenders`), and what auto-bid did with the ones it decided on.
"""

import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from core.constants import MADRID_TZ  # noqa: E402
from core.sdk import firestore as fs  # noqa: E402
from packages.biwenger_tools.api import config  # noqa: E402
from packages.biwenger_tools.sdk.biwenger import BiwengerClient  # noqa: E402

POSITIONS = {1: "POR", 2: "DEF", 3: "MED", 4: "DEL"}


def main() -> None:
    day = (
        sys.argv[1] if len(sys.argv) > 1 else datetime.now(MADRID_TZ).date().isoformat()
    )
    snapshot = fs.get_document("market_snapshots", day)
    if not snapshot:
        print(f"No market snapshot for {day}")
        return
    players, _ = BiwengerClient.get_competition_maps(config.ALL_PLAYERS_DATA_URL)

    def player(pid: str) -> dict:
        return players.get(int(pid)) or players.get(pid) or {}

    listings = snapshot.get("listings") or {}
    outcomes = snapshot.get("outcomes") or {}
    print(f"Market of {day}: {len(listings)} listings\n")
    for pid, row in sorted(listings.items(), key=lambda kv: -(kv[1].get("sf") or -1)):
        p = player(pid)
        fate = (outcomes.get(pid) or {}).get("kind", "")
        print(
            f"{p.get('name', pid):20} {POSITIONS.get(p.get('position'), '?')}"
            f" SF {row.get('sf') or 0:4}  {(row.get('price') or 0) / 1e6:5.2f}M"
            f"  seller {row.get('seller_id') or 'Biwenger':>10}"
            f"  contenders {row.get('contenders') or []}  {fate}"
        )


if __name__ == "__main__":
    main()
