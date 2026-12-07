"""Are Jornada Perfecta's win chances as good as the bookmakers' closing odds?

    PYTHONPATH=. python3 \\
        packages/biwenger_tools/scripts/projections/outlook_vs_odds.py SP1.csv

Read-only: the ledger's `team_outlook` and a football-data.co.uk season file
(download `https://www.football-data.co.uk/mmz4281/<yyyy>/SP1.csv` by hand,
e.g. 2627). For every home side the two share, it prints the Brier score of
the home-win chance from each, and of `team_outlook`'s clean-sheet chance.
Closing odds are the average market's (`AvgC*`), their margin removed. Team
names are matched loosely; unmatched games are left out. The reading is in
`docs/technical/backend/measurements.md`.
"""

import csv
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from core.sdk import firestore as fs  # noqa: E402

ODDS_PREFIXES = ("AvgC", "PSC", "Avg", "B365")
DROP = ("de ", "club", "cf", "fc", "rcd", "real ", "ud ", "ca ", "deportivo ")
ALIAS = {
    "ath madrid": "atletico madrid",
    "ath bilbao": "athletic",
    "vallecano": "rayo vallecano",
    "espanol": "espanyol",
    "celta": "celta vigo",
    "sp gijon": "sporting gijon",
}


def _key(name: str) -> str:
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    text = text.lower()
    for word in DROP:
        text = text.replace(word, " ")
    text = " ".join(text.split())
    return ALIAS.get(text, text)


def _odds(path: str) -> dict[tuple[str, str], tuple[float, str, int]]:
    rows = list(csv.DictReader(open(path, encoding="utf-8-sig")))
    prefix = next(p for p in ODDS_PREFIXES if f"{p}H" in rows[0])
    out = {}
    for row in rows:
        try:
            home, draw, away = (1 / float(row[f"{prefix}{s}"]) for s in "HDA")
        except (ValueError, KeyError):
            continue
        out[(_key(row["HomeTeam"]), _key(row["AwayTeam"]))] = (
            home / (home + draw + away),
            row["FTR"],
            int(row["FTAG"] or 0),
        )
    return out


def _match(odds: dict, home: str, away: str):
    if (home, away) in odds:
        return odds[(home, away)]
    return next(
        (
            v
            for (h, a), v in odds.items()
            if (home in h or h in home) and (away in a or a in away)
        ),
        None,
    )


def main() -> None:
    odds = _odds(sys.argv[1])
    pairs = []
    for _, ledger in fs.list_documents("proyecciones"):
        for side in ledger.get("team_outlook") or []:
            if not side.get("home"):
                continue
            game = _match(odds, _key(side["team"]), _key(side["opponent"]))
            if game is None:
                continue
            market, result, away_goals = game
            pairs.append(
                (
                    side["win"],
                    market,
                    float(result == "H"),
                    side.get("clean_sheet"),
                    float(away_goals == 0),
                )
            )
    if not pairs:
        print("No game matched")
        return
    n = len(pairs)
    ours = sum((w - y) ** 2 for w, _, y, _, _ in pairs) / n
    market = sum((m - y) ** 2 for _, m, y, _, _ in pairs) / n
    print(f"Home sides matched: {n}")
    print(f"Home-win Brier: team_outlook {ours:.4f}, closing odds {market:.4f}")
    sheets = [(c, y) for *_, c, y in pairs if c is not None]
    if sheets:
        brier = sum((c - y) ** 2 for c, y in sheets) / len(sheets)
        rate = sum(y for _, y in sheets) / len(sheets)
        print(f"Clean-sheet Brier: team_outlook {brier:.4f} (base rate {rate:.2f})")


if __name__ == "__main__":
    main()
