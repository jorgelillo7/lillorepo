# Pending work

The index of what is still open. **One line per item.** If it needs more than
that, the reasoning lives where it belongs and this file links to it:

- behaviour and decisions → `openspec/`
- technical evaluations and parked work → `docs/technical/parked-work.md`
- anything else → the PR that closed it, and `git log`

What each `biwenger_tools` measurement asks, what it has found and what would
change the code: [`docs/technical/backend/measurements.md`](docs/technical/backend/measurements.md).

Never deleted; lines are pruned as items ship. Grouped by area. Parked infra and `core` work lives only in
[`docs/technical/parked-work.md`](docs/technical/parked-work.md). What has **shipped** lives in
`packages/biwenger_tools/release-notes.md`, and the current state of the repo
in `STATUS.md` — neither belongs here.

**👤 needs you** · **⏳ waiting on a trigger or on data** · **🔨 ready to pick up** ·
**🚧 blocked on you, and parked by your call** — not up for planning until you unblock it

---

## biwenger_tools

| | What is missing | Waiting on |
|---|---|---|
| ⏳ | Monthly review of the open measurements (squad floor, absence sales, captain upgrade, Oráculo blend, squad composition, captain by win chance, defenders against Barcelona or Madrid, rival-aware bid sizing) — **next: late December** | The questions, their data so far and how to read each: [measurements.md § Monthly review](docs/technical/backend/measurements.md#monthly-review) |
| 👤 | Hands-off switches start in `dry_run` (`TRADER_KEEPER_SALE`, `OFFERS_AUTO_ACCEPT`): watch two rounds of reports, then set each repository variable to `live` | You · [OPERATIONS § Hands-off switches](packages/biwenger_tools/OPERATIONS.md) |
| ⏳ | Split rounds: grade the stand-in weight (`LINEUP_STAND_IN_WEIGHT` 0.85, set by hand) once Jornada 23 pays, and re-check the Oráculo blend (30 %, LaLiga Fantasy route) with about eight rounds of `league_jp`, around Jornada 21 | February 2027 · [README § How a player is valued](packages/biwenger_tools/README.md) |
| 👤 | Clause raise and lower are not in the SDK: one browser capture with DevTools before a narrow clause defence can be built | You · the request shape, then `packages/biwenger_tools/sdk/biwenger.py` and the API spec |
| 🔨 | Next hands-off steps (rivals' squads with clause, cost and lock are now kept daily in `league_snapshots.squads`): trend-aware selling and declining refused offers; buy on events; break and season-phase dials; squad target 17–18; the monthly review as a job | The stored bid outcomes and league snapshots for the first ones · a bid premium from the daily rise was dropped: resale barely pays ([measurements.md](docs/technical/backend/measurements.md), the ideal-bid row) |
| ⏳ | Round ledger backfill for J8 (4906): run `scripts/projections/backfill_league.py` again once its postponed game (5202) is played, then `coverage.py` | 10 Dec 2026 · [projection-ledger.md § What each round holds](docs/technical/backend/projection-ledger.md#what-each-round-holds) |
| ⏳ | Re-read the market measurements: two-day fallers by points a game as of the fall and by JP's eleven (the `TRADER_KEEP_PPG` 5.5 line), the optimizer's curse with 8 graded rounds, a listed riser bought at the winning bid and sold 7–10 days later, the win-chance backtest with rivals' cash as caps, and Analítica's ideal bid | Late January 2027 · `scripts/auto_bid/price_streaks.py`, `win_chance_backtest.py`, `ideal_bid_backtest.py`, `scripts/projections/selection_effect.py`; the rows in [measurements.md](docs/technical/backend/measurements.md) |
| 🔨 | Scraper dedupe of clausulazos matches on price and the fold window only (`_same_clausulazo`): a run landing between two same-price clausulazos of one burst (Pubill and Luka Sucic, 10/12) would drop the second for good. Not seen in 26-27; match on player and buyer too, or on the entry's item count | `packages/biwenger_tools/scraper_job/main.py` |
| ⏳ | Draft rehearsal before the next draft: `reset.py`, then a few simulated picks in the draft group, gate off. The pick changes (private situation, candidates, pick-bound buttons, `/estado` table, keyboard) were never run live, since this year's draft was closed | Next pre-season · [OPERATIONS § Annual draft](packages/biwenger_tools/OPERATIONS.md), [parked-work § Telegram bots](docs/technical/parked-work.md#telegram-bots--review-leftovers) for the stuck-slot script to build first |
| 👤 | Rotate the bots' Telegram tokens in BotFather and update their secrets, then send `/start` to Chuck | You · the `biwenger-telegram` and `chucknorris-secrets` secrets |
| ⏳ | Should the starts penalty be the draft's default? | Next pre-season, with both fifteens side by side · `--starts-penalty` exists and is off; on the Aspas case it drops him from 1st to 3rd (143 → 75) |

## my_photos

| | What is missing | Waiting on |
|---|---|---|
| 👤 | Photos: **(1)** copy, never move, the ten-year-old disk onto the 5 TB one and verify it — urgent, no code; **(2)** iCloud to 2 TB, Camera sharing to the Shared Library, Google Photos backup on both phones, messaging auto-save rules; **(3)** a trial session of the Claude Code + `osxphotos` album agent on one month, answering the plan's open questions; **(4)** then the skill and the import of the old disk as albums | You for 1 and 2 · the plan and its open questions are in `packages/my_photos/README.md` |

## interactive_fiction

Next session starts here; the story-specific detail is in the local plan (`.claude/plans/interactive-fiction.md`, gitignored).

| | What is missing | Waiting on |
|---|---|---|
| 👤 | **Chapter 3's rooms**: the author approves the ten empty rooms painted from his canon (main door, consulting room, hall, Marta's corridor, fence), then each is grown with our generator (`tools/worlds/own/room.py`). His first review (5 Dec) found them fine and two inconsistent; reception and courtyard were painted again on 6 Dec | The author · [#873](https://github.com/jorgelillo7/lillorepo/pull/873), pictures in the Drive worlds folder, `chapter3-art/` |
| 👤 | **Our room generator**: the verdict on room 207 on a phone, published as `?rooms=preview` | You and the author · [what it showed](packages/interactive_fiction/tools/worlds/own/README.md#what-room-207-showed) |
| ⏳ | Chapter 3 into the reader: its `web/` setup is AlbertoMercado/project-silent-hill#14 (he merges it before or with integration → master); the reader runs and explores it whole (#950). Before the draft flag comes off: its scenes and art, and the author's answer on Game Over (never reached: sanity enters at 3 or more and drops 2 at most). Chained codes: the author is asked to make each chapter's code a summary of state rather than a growing chain, before chapter 4 | The author; then us |
| 🚧 | A library page listing every series (today the root opens the first one; a second series is reachable only by its link) | A second series · the "Historias" mark on the cover is where its door goes |
| 🚧 | Phones held upright: the game is landscape-only; the title screen shows upright, and past it a screen asks to turn (and mentions the rotation lock) | A portrait layout, if readers ask |
| 🚧 | A custom domain and a save export code, then the Android app (a Trusted Web Activity of the site; Google Play US$25 once, content rating for horror) | Your decision: the domain costs money, and saves live per origin, so it comes before any promotion |
