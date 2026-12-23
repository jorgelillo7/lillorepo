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
| ⏳ | Draft rehearsal before the next draft: `reset.py`, then a few simulated picks in the draft group, gate off. The pick changes (private situation, candidates, pick-bound buttons, `/estado` table, keyboard) were never run live, since this year's draft was closed | Next pre-season · [OPERATIONS § Annual draft](packages/biwenger_tools/OPERATIONS.md), [parked-work § Telegram bots](docs/technical/parked-work.md#telegram-bots--review-leftovers) for the stuck-slot script to build first |
| 👤 | Rotate the bots' Telegram tokens in BotFather and update their secrets, then send `/start` to Chuck | You · the `biwenger-telegram` and `chucknorris-secrets` secrets |
| ⏳ | Should the starts penalty be the draft's default? | Next pre-season, with both fifteens side by side · `--starts-penalty` exists and is off; on the Aspas case it drops him from 1st to 3rd (143 → 75) |

## my_photos

| | What is missing | Waiting on |
|---|---|---|
| 👤 | Photos: **(1)** copy, never move, the ten-year-old disk onto the 5 TB one and verify it — urgent, no code; **(2)** iCloud to 2 TB, Camera sharing to the Shared Library, Google Photos backup on both phones, messaging auto-save rules; **(3)** a trial session of the Claude Code + `osxphotos` album agent on one month, answering the plan's open questions; **(4)** then the skill and the import of the old disk as albums | You for 1 and 2 · the plan and its open questions are in `packages/my_photos/README.md` |

## interactive_fiction

Where a chapter stands: `npm run chapter`; the order of work is the package's [`chapter` skill](packages/interactive_fiction/.claude/skills/chapter/SKILL.md).

| | What is missing | Waiting on |
|---|---|---|
| 👤 | **Our room generator**: the verdict on room 207 on a phone, published as `?rooms=preview` | You and the author · [what it showed](packages/interactive_fiction/tools/worlds/own/README.md#what-room-207-showed) |
| 👤 | Chapter 3 played on a phone, from the live site | You |
| 🚧 | Chapter 4's gate tries every end code of chapter 3: 20,094, about 3 h by `--quick`, and its places count their visits, which multiplies the states on top. Reduce it before the gate runs on the final text | Us, before step 8 of the skill |
| ⏳ | Chapter 4's first draft arrived on 21/12 and the reader runs it. Listed as a draft, with chapter 3's `resources`, in [a PR to the author's `integration`](https://github.com/AlbertoMercado/project-silent-hill/pull/20); it goes out together with chapter 3's new picture. Pictures and rooms wait for the text to settle | The author merges that PR · his word that the text is final |
| 🚧 | A library page listing every series (today the root opens the first one; a second series is reachable only by its link) | A second series · the "Historias" mark on the cover is where its door goes |
| 🚧 | Phones held upright: the game is landscape-only; the title screen shows upright, and past it a screen asks to turn (and mentions the rotation lock) | A portrait layout, if readers ask |
| 🚧 | A custom domain and a save export code, then the Android app (a Trusted Web Activity of the site; Google Play US$25 once, content rating for horror) | Your decision: the domain costs money, and saves live per origin, so it comes before any promotion |

## penultima

| | What is missing | Waiting on |
|---|---|---|
| 👤 | The `Penultima` job in `ci.yml` runs on every PR and is not a required check: add it to `master`'s branch protection, then drop the "not required yet" notes | You · the notes are in `CLAUDE.md`, `README.md`, `STATUS.md`, `.github/workflows/README.md`, `ci.yml`'s header and the `merge-deploy` skill |
| 👤 | A real table: several phones, iPhone and Android, a whole evening with rounds, late orders, somebody without a phone and the bill at the end. No evening has been measured, with sockets or without | You · [OPERATIONS § What an evening spends](packages/penultima/OPERATIONS.md#what-an-evening-spends) |
| 👤 | Two real phones losing signal, on the deployed live connection: one locked and unlocked, one in aeroplane mode and back, one walking out of coverage with a round called meanwhile. Each must catch up without a reload, within seconds. Only desktop browsers and a local Worker have shown it; hibernation and Cloudflare's edge cannot be tried locally | You · [OPERATIONS § First deploy of the live connection](packages/penultima/OPERATIONS.md#first-deploy-of-the-live-connection), step 5, with `wrangler tail` open |
| 👤 | Decide on 28 December whether `LIVE_SWITCH` stays `"on"` for the 31st, from what the two phones showed. If it goes off, lower `TABS_PER_DAY`: it is sized for sockets | You · [OPERATIONS § The way back](packages/penultima/OPERATIONS.md#the-way-back) |
| 👤 | The real figures of the 31st in place of the estimates: Worker requests, the `Live` object's requests and above all its duration in GB-s, D1 rows, and that day's Telegram message | You · the Cloudflare dashboard on 1 January; the tables to replace are in [OPERATIONS § What an evening spends](packages/penultima/OPERATIONS.md#what-an-evening-spends) |
| 👤 | What to watch at that first real table: whether people take their phones out at the shout or one orders for all; whether anybody types the amount at the bar; whether they pay by person or by family; what they do about food; rounds called by mistake | You · a note of each after the evening. What the page offers for each today: ordering for others, the amount left empty, one person per seat, "Otra cosa" as free text, taking the round back |
| 👤 | Notifications on real phones: an Android phone with the page closed and with it locked, and an iPhone from the home screen; that the tap opens the table and answering clears it. Only a desktop Chromium has shown one | You · [OPERATIONS § Notifications](packages/penultima/OPERATIONS.md#notifications) |
| 🔨 | The page reviewed against Modern Web Guidance, with its Lighthouse row, as the other sites were: it was built to the guides but never reviewed, and `docs/technical/web-guidance.md` has no entry for it | Us · the live address; `scripts/web_console_sweep.py --site penultima` and `scripts/web_shots.py --check` on `npm run dev` first |
| 👤 | The Android app's fingerprint: once the app exists in Play Console, its app signing key's SHA-256 goes into `packages/penultima/web/.well-known/assetlinks.json`, and the page is deployed. Until then the app shows the page with the browser's address bar | You · [README § Android](packages/penultima/README.md#android); the app is `apps/penultima` in `lillo-android-apps` |
| 🔨 | A queue for taps made without coverage: today only the latest unsent action is kept, sent again by itself when the server answers, and lost if the page is closed | Us · `web/app.js` (`unsent`); every action already carries an id, so a queued one sent twice counts once |
| 🚧 | No code shared between the Node packages: `penultima` repeats `wishlist`'s response helpers, `sha256`, same-site check and D1-over-SQLite test harness, about 60 lines. The piece to extract then is those `http` and `d1` helpers | A third Worker, or a fix to the same-site check needed in both · [parked-work § Shared code for the Node packages](docs/technical/parked-work.md#shared-code-for-the-node-packages) |

## wishlist

| | What is missing | Waiting on |
|---|---|---|
| 👤 | Deploy the static files (`npm run deploy`; no migration) and check the live site: the admin page under every spelling of its path, the headers, and that a visit no longer counts one Worker request per file. The production edge's reading of odd paths could only be tried on a local Worker | You · [OPERATIONS § After a deploy](packages/wishlist/OPERATIONS.md#after-a-deploy), with the way back |
| 🔨 | The list page opens empty, with no message, when the account's daily requests are spent: `web/list.js` awaits `/api/list` with nothing to catch a refusal. Say that the list is back at 00:00 UTC, as `penultima` does | Us · `packages/wishlist/web/list.js`; the refusal is a 429 on the free plan ([penultima's OPERATIONS](packages/penultima/OPERATIONS.md#the-free-plan-budget)) |

## Dependencies

| | What is missing | Waiting on |
|---|---|---|
| ⏳ | Pillow past 13.0.0, for CVE-2026-137940 (medium: a crafted TIFF crashes an `ImageMath` division). Not reachable here: nothing uses `ImageMath`, and `be_water` opens only JPEG, PNG and WebP. Bump `requirements_lock.txt` and `docker/Dockerfile.base` together and rebuild the base image | A Pillow release that the [Dependabot alert](https://github.com/jorgelillo7/lillorepo/security/dependabot/59) lists as patched |
