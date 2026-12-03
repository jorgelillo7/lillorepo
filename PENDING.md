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
| ⏳ | Monthly review of the open measurements (squad floor, absence sales, captain upgrade, Oráculo blend, squad composition, captain by win chance, defenders against Barcelona or Madrid) — **next: late December** | The questions, their data so far and how to read each: [measurements.md § Monthly review](docs/technical/backend/measurements.md#monthly-review) |
| 👤 | Hands-off switches start in `dry_run` (`TRADER_KEEPER_SALE`, `OFFERS_AUTO_ACCEPT`): watch two rounds of reports, then set each repository variable to `live` · `infra/` is applied (alarm, 07:00 tick, TTL); set the CI secret `TF_ALERT_EMAIL` to the alarm address so the weekly drift plan matches | You · [OPERATIONS § Hands-off switches](packages/biwenger_tools/OPERATIONS.md) |
| ⏳ | Split rounds: grade the stand-in weight (`LINEUP_STAND_IN_WEIGHT` 0.85, set by hand) once Jornada 23 pays, and re-check the Oráculo blend (30 %, LaLiga Fantasy route) with about eight rounds of `league_jp`, around Jornada 21 | February 2027 · [README § How a player is valued](packages/biwenger_tools/README.md) |
| 👤 | Clause raise and lower are not in the SDK: one browser capture with DevTools before a narrow clause defence can be built | You · the request shape, then `packages/biwenger_tools/sdk/biwenger.py` and the API spec |
| 🔨 | Next hands-off steps: rivals' squads with clause, cost and lock in `league_snapshots` (one read per manager); trend-aware selling and declining refused offers; bid premium from the daily rise; buy on events; break and season-phase dials; squad target 17–18; the monthly review as a job | The stored bid outcomes and league snapshots for the first ones |
| ⏳ | Should the starts penalty be the draft's default? | Next pre-season, with both fifteens side by side · `--starts-penalty` exists and is off; on the Aspas case it drops him from 1st to 3rd (143 → 75) |

## my_photos

| | What is missing | Waiting on |
|---|---|---|
| 👤 | Photos: **(1)** copy, never move, the ten-year-old disk onto the 5 TB one and verify it — urgent, no code; **(2)** iCloud to 2 TB, Camera sharing to the Shared Library, Google Photos backup on both phones, messaging auto-save rules; **(3)** a trial session of the Claude Code + `osxphotos` album agent on one month, answering the plan's open questions; **(4)** then the skill and the import of the old disk as albums | You for 1 and 2 · the plan and its open questions are in `packages/my_photos/README.md` |

## interactive_fiction

Next session starts here; the story-specific detail is in the local plan (`.claude/plans/interactive-fiction.md`, gitignored).

| | What is missing | Waiting on |
|---|---|---|
| 👤 | **Marble shuts down**: generate every settled chapter-3 room with Marble before the API stops, then test Echo-2 (free) and Atlas (draft) on room 207 and adapt the generator to the best | **Credits until 08/12, API off 08/01/2027** · you and the author: which chapter-3 scenes are settled, and whether Historias will ever be commercial (Echo-2 free vs Pro) · [parked-work](docs/technical/parked-work.md#marble-shuts-down) |
| 👤 | **Our own room generator** (`tools/worlds/own`): room 207 is built as a mesh; try it on a phone (`IF_WORLDS_PREVIEW=own`, `?rooms=preview`) and decide whether rooms are made with it once Marble is off | You and the author looking at it · [what it showed](packages/interactive_fiction/tools/worlds/own/README.md#what-room-207-showed) |
| 👤 | **Costs against the bill**: enable the Cloud Billing export to BigQuery (console, once), then `npm run costs -- --reconcile`; and give each repository its own Gemini key or project, so a bill reconciles by itself | **Before 31/12/2026**, or November's spend is not in the export · [the steps](packages/interactive_fiction/OPERATIONS.md#reconciling-with-google) |
| ⏳ | Chapter 3 into the reader: art, scenes, SCARE among its valid codes, the condition/inventory setup | The author finishing it in `Capitulo 3/fuente/` on his `master` |
| ⏳ | Chapter 3's rules into the author's `web/`: `gameOver`, `condition` and `inventory` in `game.json`, and `shared/aviso` among chapter 3's sources in `series.json` | A PR to his repository once his chapter 3 keeps sanity in `$estado` and `shared/aviso/` exists · [reader spec](openspec/specs/interactive_fiction/reader/spec.md) |
| 🚧 | Phones held upright: the game is landscape-only, with a screen asking to turn | A portrait layout, if readers ask |
| 🚧 | Android app: wrap the site as a Trusted Web Activity (Bubblewrap; Google Play account US$25 once, content rating for horror/violence) — reuses the web as is | The 3D reader deployed to the main URL (row above) |
| 🚧 | A custom domain and a save export code | Before the Android app or any promotion: saves live in the browser per origin, so a new URL loses them |
