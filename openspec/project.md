# Project — lillorepo

> The canonical, tool-agnostic map of this repository's *behaviour*, for any
> reader (human or AI agent) landing here cold. Structure and build details
> live in `CLAUDE.md`; this describes **what the system does and must keep
> doing**. Specs live in `openspec/specs/{package}/{capability}/spec.md` —
> grouped by the package they belong to, since a capability is meaningful only
> within its project.

## What this is

A Bazel monorepo of small Python services targeting Google Cloud, built around
a Biwenger (fantasy football) toolkit and a couple of independent side
projects. Every service is a Cloud Run app or Job; there is no shared runtime
state beyond Firestore and Google Secret Manager.

## Packages and their capabilities

| Package | Module | Capability spec (`specs/{package}/…`) |
|---|---|---|
| `biwenger_tools` | `api` | [`auto-bid`](specs/biwenger_tools/auto-bid/spec.md), [`clausulazo-emergency`](specs/biwenger_tools/clausulazo-emergency/spec.md), [`clausulazo-recommendations`](specs/biwenger_tools/clausulazo-recommendations/spec.md), [`daily-digest`](specs/biwenger_tools/daily-digest/spec.md), [`offers-inbox`](specs/biwenger_tools/offers-inbox/spec.md), [`auto-pick-lineup`](specs/biwenger_tools/auto-pick-lineup/spec.md), [`team-analysis`](specs/biwenger_tools/team-analysis/spec.md), [`league-cash`](specs/biwenger_tools/league-cash/spec.md), [`periodico-portadas`](specs/biwenger_tools/periodico-portadas/spec.md), [`market-trader`](specs/biwenger_tools/market-trader/spec.md), [`projection-ledger`](specs/biwenger_tools/projection-ledger/spec.md) |
| `biwenger_tools` | `bot` | [`telegram-commands`](specs/biwenger_tools/telegram-commands/spec.md) → calls `api` |
| `biwenger_tools` | `scraper_job` | [`league-scraper`](specs/biwenger_tools/league-scraper/spec.md) (messages → Firestore, tabla justicia, clausulazos never deleted, board archive) |
| `biwenger_tools` | `web` | [`web-dataviz`](specs/biwenger_tools/web-dataviz/spec.md) on Cloud Run |
| `biwenger_tools` | `sdk`, `domain` | [`biwenger-session`](specs/biwenger_tools/biwenger-session/spec.md), [`biwenger-reads`](specs/biwenger_tools/biwenger-reads/spec.md), [`biwenger-writes`](specs/biwenger_tools/biwenger-writes/spec.md), [`jp-predictions`](specs/biwenger_tools/jp-predictions/spec.md), [`oraculo-reader`](specs/biwenger_tools/oraculo-reader/spec.md), [`league-records`](specs/biwenger_tools/league-records/spec.md) |
| `interactive_fiction` | static site | [`reader`](specs/interactive_fiction/reader/spec.md) (Twine import, validator, runtime, explorer, saves, code carry, drafts), [`rooms3d`](specs/interactive_fiction/rooms3d/spec.md) (each scene a 3D room, the still-picture fallback, light-then-full loading, keyboard, worlds checked and baked at build), [`scenes`](specs/interactive_fiction/scenes/spec.md) (scene files and hotspots, pictures, art bible), [`game`](specs/interactive_fiction/game/spec.md) (sound, documents, condition, inventory, subtitles, settings, title, discoveries), [`costs`](specs/interactive_fiction/costs/spec.md) (every paid call in one ledger, one price table, totals by story and chapter, reconciled against Google's usage meter) |
| `wishlist` | Worker + D1 | [`list`](specs/wishlist/list/spec.md) (one claim per gift, only the claimer changes it, private names, admin, forged-write and framing defences), [`gifts`](specs/wishlist/gifts/spec.md) (the list in D1, adding a gift with a photo from the phone, metadata-free photos, hide and delete) |
| `penultima` | Worker + D1 + Durable Object | [`table`](specs/penultima/table/spec.md) (the link as the only key, one seat per browser, one round open at a time, writes that are neither lost nor counted twice, orders for anyone, forged-write defences, a table's name, tables that expire by whether somebody owes and the daily cap, who carries a round, one bill when the bar charges at the end, how the table shares its rounds, the start page's list of tables and its order), [`bill`](specs/penultima/bill/spec.md) (a round shared in equal parts or by what each one drank, one bill shared over its rounds, prices as weights, balances that add up to zero, the payments that settle, the list for the bar), [`ticket`](specs/penultima/ticket/spec.md) (the photo of the bar's ticket read on the phone and never sent, its sums used to put right what was read badly, only what is certain taken as an order, nothing dropped), [`notifications`](specs/penultima/notifications/spec.md) (an empty, signed Web Push to whoever has to answer a round, only push services as addresses, addresses never sent to a page), [`live`](specs/penultima/live/spec.md) (each change sent at once to the table's open pages over a socket, nothing private on it, writes that do not depend on it, who may listen, late news that never wins), [`daily`](specs/penultima/daily/spec.md) (expired tables deleted every day, the owner's figures as counts only, the warning when a day fills up) |
| `be_water` | `web` | [`catalog-reads`](specs/be_water/catalog-reads/spec.md), [`water-similarity`](specs/be_water/water-similarity/spec.md), [`provenance`](specs/be_water/provenance/spec.md), [`aesan-registry`](specs/be_water/aesan-registry/spec.md), [`community`](specs/be_water/community/spec.md), [`data-curation`](specs/be_water/data-curation/spec.md), [`photos`](specs/be_water/photos/spec.md), [`seo`](specs/be_water/seo/spec.md), [`identity-and-moderation`](specs/be_water/identity-and-moderation/spec.md), [`add-water`](specs/be_water/add-water/spec.md), [`label-ocr`](specs/be_water/label-ocr/spec.md), [`installable-app`](specs/be_water/installable-app/spec.md), [`web-frame`](specs/be_water/web-frame/spec.md) |
| `chucknorris_bot` | `bot` | [`chuck-jokes`](specs/chucknorris_bot/chuck-jokes/spec.md) Telegram bot |
| `core` | — | [`http-retry`](specs/core/http-retry/spec.md), [`structured-logging`](specs/core/structured-logging/spec.md), [`gemini-client`](specs/core/gemini-client/spec.md), [`telegram-sdk`](specs/core/telegram-sdk/spec.md), [`firestore-store`](specs/core/firestore-store/spec.md), [`cloud-storage`](specs/core/cloud-storage/spec.md), [`sheets-workbook`](specs/core/sheets-workbook/spec.md), [`cloud-run-job-trigger`](specs/core/cloud-run-job-trigger/spec.md), [`web-request-guards`](specs/core/web-request-guards/spec.md), [`service-launcher`](specs/core/service-launcher/spec.md) |

## How behaviour is pinned

- **Specs** (`openspec/specs/{package}/{capability}/spec.md`) state the
  contract in prose + `Requirement`/`Scenario` form: the single source of
  *what must be true*.
- **Tests** (`packages/*/tests/`, `core/tests/`) are the executable
  verification of those specs. A scenario without a test is a gap; a test
  without a scenario is undocumented behaviour. Test docstrings link back to
  the spec section they verify.
- The relationship is complementary, not duplicated: the spec says **what**,
  the test proves **that it holds**.

## The rules the platform runs inside

The Lloros League reglamento and Biwenger's own limits are **environment, not
behaviour** — nothing here implements them, but several capabilities are only
correct because of them. Recorded once so they are not rediscovered per module.

Biwenger's own rules, transcribed from the app's `REGLAS` screen rather than
remembered, are in
[`docs/technical/backend/biwenger-official-rules.md`](../docs/technical/backend/biwenger-official-rules.md).
**Read it before asserting how the game scores or when it locks.** It also
marks which rules a league configures — including the scoring system, which
ours customises — so nothing in it is a fact about the Lloros League until it
is read from our own screen.

| Rule | Where it bites |
|---|---|
| **Squad size is a per-league Biwenger setting**, not a platform constant — commonly 16–25 depending on how many managers play, and Premium can cap it per position. Ours is not exposed by the API | The squad and market renderers must stay legible well past the draft's fifteen; verified at 25 rows, which is the top of the usual range |
| **Jornada única** — *"entregar puntos y abonos tras disputarse todos los partidos"* (reglamento 2.5.8) | A matchday is not final until every match in it is played. 2026/27 opened with a round spanning **twelve days**, so standings, prizes and points are provisional until it closes — and no lineup set on day one is right for the whole round |
| **Per-matchday prize money** (2.5.7): 75k per point, 500k per Once Ideal player, 100k for the MVP, paid automatically by Biwenger | Cash grows every matchday without anyone selling, which is the budget auto-bid and the clausulazo recommender read |
| **Captain must cost < 3M** (Biwenger hard cap) | Enforced in `lineup.py`; the draft ranks the best sub-3M starter accordingly |
| **The lineup is registered before the matchday begins** — *"antes del comienzo de cada jornada, el sistema registrará la alineación y estrategia de equipo"*. Every later edit lands on the following matchday, or on a postponed fixture | The daily 07:15 run is building **next** round's eleven from Saturday on. A fixture already played is stale input, not a slot to reclaim — `auto-pick-lineup` leaves those players alone, and says so |
| **−4 points per unoccupied position**, except a completely empty lineup, which scores 0 | `lineup.py`'s ladder of last resorts is not tidiness: an empty slot has a price, so a player projecting zero is still worth fielding |
| **A negative balance at the matchday's start scores nothing** — no points and no payout for that round, even if it returns to positive during it | The ceiling every bidding path runs under. Auto-bid never offers more than the cash it has read; the market trader may end a day up to `TRADER_NEGATIVE_LIMIT` (1M) below zero, but never on a round's eve, the one day its bids settle before a kickoff |
| **15 players: some legal XI plus a bench of one keeper, one defender, one midfielder and one forward**; snake draft; prices frozen to the export day; after the draft the bench may be sold or reshaped freely | The draft capability, `specs/biwenger_tools/draft/spec.md` |
| **Clauses freeze 24 h before a matchday's first kickoff** (Biwenger platform rule). Nobody can be claused in that window, in either direction, and it reopens once the round is under way | Cash has to be positive *before* the freeze, not during the round: the auto-bid and the clausulazo recommender both have a deadline nothing in the code knows about. Stated by the league owner from Biwenger's own behaviour — **not** read from the API, so it belongs with the assumptions in `STATUS.md` until something verifies it |
| **A "next matchday" is not the next number.** 2026/27 interleaves postponed rounds: with Jornada 3 active, the next round to be played is **Jornada 6**, and Jornada 4 follows it | Anything reasoning about "the next round" must take Biwenger's own `next`, never the round number or the array order. `season.rounds[]` is not chronological |

The full text lives in the league's reglamento document, not in this repo. When
an article changes, the row above changes with it — and so does whatever it
bites.

## Service-level objective

One SLO covers the user-facing surface — the 07:15 Madrid daily digest,
end-to-end ≤ 5 min. It is stated as a requirement in
`specs/biwenger_tools/daily-digest/spec.md`; the rationale and accepted gaps
stay in `CLAUDE.md` / `STATUS.md`.

## Convention note

This folder follows the [OpenSpec](https://github.com/Fission-AI/OpenSpec)
filesystem convention (`specs/` = current behaviour, `changes/` = in-flight
proposals with `proposal.md` / `design.md` / `tasks.md` / spec deltas). We
adopt the **convention only** — the folder layout and the
`Requirement`/`Scenario` markdown format — without the global `npm` CLI, in
line with this repo's preference for vendored/scripted tooling over wrapper
installers. The `/opsx:*` slash commands are optional and not wired.
