#!/usr/bin/env python3
"""Store each clausulazo's own second (`instante`) where it can still be told.

Reads the season's stored clausulazos that have none, and the squads' current
ownerships from Biwenger, and gives `instante` to each one whose ownership is
still its clausulazo's, under the same rules as the scraper
(`exact_instants`). Only the `instante` field is written; nothing else in a
clausulazo changes, and its doc id stays.

Needs `BIWENGER_CREDENTIALS_JSON` (the scraper's secret) or
`BIWENGER_EMAIL`/`BIWENGER_PASSWORD`. Default is dry-run; pass ``--apply`` to
write, after which every written doc is read back.

Usage::

    BIWENGER_CREDENTIALS_JSON="$(gcloud secrets versions access latest \\
        --secret=biwenger-credentials --project biwenger-tools)" \\
    python3 packages/biwenger_tools/scripts/scraper/backfill_instants.py 26-27 [--apply]
"""

import argparse
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from core.constants import MADRID_TZ  # noqa: E402
from core.sdk.firestore import get_client  # noqa: E402
from packages.biwenger_tools.domain.models import Clausulazo  # noqa: E402
from packages.biwenger_tools.scraper_job import config  # noqa: E402
from packages.biwenger_tools.scraper_job.logic.processing import (  # noqa: E402
    exact_instants,
)
from packages.biwenger_tools.scraper_job.main import _owners  # noqa: E402
from packages.biwenger_tools.sdk.biwenger import BiwengerClient  # noqa: E402


def _clock(epoch: int) -> str:
    return datetime.fromtimestamp(epoch, MADRID_TZ).strftime("%d/%m %H:%M:%S")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("season", help="Season key, e.g. 26-27")
    parser.add_argument("--apply", action="store_true", help="Write Firestore.")
    args = parser.parse_args()
    print(f"[{'APPLY' if args.apply else 'DRY-RUN'}] instante for {args.season}\n")

    coll = get_client().collection(f"clausulazos/{args.season}/transfers")
    snaps = [s for s in coll.stream() if "instante" not in (s.to_dict() or {})]
    stored = [Clausulazo.from_firestore(s.id, s.to_dict() or {}) for s in snaps]

    biwenger = BiwengerClient(
        config.BIWENGER_EMAIL,
        config.BIWENGER_PASSWORD,
        config.LOGIN_URL,
        config.ACCOUNT_URL,
        config.LEAGUE_ID,
    )
    players_map = biwenger.get_all_players_data_map(config.ALL_PLAYERS_DATA_URL)
    owners = _owners(biwenger, config, players_map)
    if not owners:
        sys.exit("No squads read; nothing to do.")

    found = [
        (snap, c.instante)
        for snap, c in zip(snaps, exact_instants(stored, owners))
        if c.instante is not None
    ]
    print(f"{len(found)} of {len(stored)} without instante can get one.")
    for snap, instante in sorted(found, key=lambda f: f[1]):
        data = snap.to_dict() or {}
        print(f"  {_clock(instante)}  {data.get('jugador', ''):20s}  {snap.id[:12]}")

    if not args.apply:
        print("\n(dry-run) nothing written.")
        return
    for snap, instante in found:
        snap.reference.update({"instante": instante})
    wrong = [
        snap.id
        for snap, instante in found
        if (coll.document(snap.id).get().to_dict() or {}).get("instante") != instante
    ]
    if wrong:
        sys.exit(f"Read back differs for {len(wrong)} docs: {wrong}")
    print(f"\nWrote and read back {len(found)} docs.")


if __name__ == "__main__":
    main()
