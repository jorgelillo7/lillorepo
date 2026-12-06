# The projection ledger — how to read it

`packages/biwenger_tools/scripts/projections/report.py` compares the eleven
the Oráculo blend picked against the eleven Jornada Perfecta alone would have
picked, using what the players really scored.

Every open measurement, this one among them, is mapped in
[`measurements.md`](measurements.md).

**Read this before acting on its output.** The numbers are easy to produce and
easy to misread, and every way of misreading them ends the same way: changing
a dial for a reason that was not there.

## The question it answers, and the one it does not

It answers **"does our blend beat Jornada Perfecta alone?"** That is a question
about our own code, and it has an action attached — if the answer is no,
`ORACULO_W=0` and the system gets simpler at no cost.

It does **not** answer "is Jornada Perfecta accurate" or "is Oráculo accurate".
Grading a provider is auditing somebody else's work and nothing here can act on
the result. A player sent off after ten minutes is noise, not a finding.

## What counts as evidence

Only a round where **the two elevens actually differed**.

Most rounds they agree, and an agreeing round contributes a zero. Averaging
those zeros in moves the answer towards "no effect" by arithmetic rather than
by observation — the more rounds you store, the more confidently wrong that
average becomes. `rounds_compared` is the number that matters; `rounds_stored`
is not.

Backfilled rounds never count. They carry `has_projection: false` because the
projection was gone before the ledger existed, and that is recorded explicitly
so it can never be mistaken for a projection of zero.

## Three ways to misread it

**One round is not a result.** A blend that won a matchday by 12 points won it
because one player had a good afternoon. The script refuses to print a verdict
below `MIN_ROUNDS_FOR_VERDICT` differing rounds for exactly this reason. That
threshold is in `logic/projection_ledger.py` under test, not in the script,
so it cannot be quietly lowered by whoever is impatient.

**A direction is not a proof.** Past the threshold the script prints how often
the blend came out ahead. That is a direction. Football's week-to-week spread
is wide enough that a real edge and a lucky streak look alike for a long time.

**Tuning on this data invalidates it.** Both projections are stored per player,
so any weight can be replayed retrospectively — sweep `ORACULO_W` from 0 to 1
and one value will come out best. With four dials and a dozen observations,
one always does, and it will not repeat next season.

If a weight is going to be chosen from this data, choose it on the early rounds
and judge it on later ones that had no part in choosing it. Anything else
measures how well a number was fitted to the past.

## What a null result means

The most likely outcome is **"no distinguishable difference"**, and that is a
result rather than a failure. `ORACULO_MAX_MOVE` caps how far Oráculo can move
anyone at 25%, so the effect being looked for is small by construction.

If it is indistinguishable, the honest reading is that the blend is not paying
for its complexity, and `ORACULO_W=0` is the conclusion. Knowing that is worth
more than a number that flatters the work.

## What happens without anybody running anything

Both halves are automatic, and both hang off the lineup pick — the daily
digest chains it, and forcing `/alinear` triggers it too:

- **The projection** is captured while the round has not kicked off,
  overwriting on each run.
- **The outcome** of **one** finished round that has none yet is collected
  per run, oldest first. One at a time so a backlog drains a round a day
  rather than spending a morning's request budget at once — the player
  endpoint's rate limit is shared with the phone app.

A round is only collected once Biwenger reports it **finished**. Under
*jornada única* it is not final until every match in it is played, so reading
it early would store a partial total as though it were the result.

If any fielded player's report is missing, the whole round is **refused**
rather than stored short. An absent report scores zero, which is the same
number as a dreadful afternoon, so a partial read would become a result
nobody ever questioned. Leaving it pending costs a day and cannot lie.

**A matchday can span several round ids.** Biwenger files a postponed match
under a new round named after its matchday ("Jornada 6 (aplazada)" — twice,
for J6: 5125 and 5176). The ledger treats every id with the same matchday name
as one matchday:

- a round is collected only once **every** part of its matchday is finished,
  so a game replayed weeks later neither shortens the round nor gets it
  refused;
- each player is scored from his reports under **any** of those ids — read
  from one id alone, Iván Romero's postponed J6 game stored him as a zero;
- the first id collected holds the matchday; a later one is stored as
  `covered_by` it, with no read and no points, and is never graded. That
  matters for 5176: its eleven was captured on 21/10 but never applied —
  Biwenger kept J6's September lineup;
- every outcome records the ids it was read over (`actual.matchday`). When
  Biwenger adds an "(aplazada)" id after the holder was collected, the holder
  is read again over the whole matchday before the new id is covered, which is
  what `repair_matchday.py` did by hand for J1 and J6.

J1 (4899 + 4937) and J6 (5125 + 5176), collected before this, were rewritten
with `scripts/projections/repair_matchday.py`: J1 38 → 49 (Catena and Dani
Olmo), J6 38 → 46 (Iván Romero). Biwenger's own figures are 55 and 48. The
gap is not missing data: when a starter does not play, the league brings on a
reserve, and the ledger scores the eleven as fielded (Yuri, captain in J1, did
not play).

A refusal that still stands is retried each morning for a week after the
first refusal (`refused_since`), long enough for a late report. The week does
not count from the capture: a split matchday such as J8 finishes weeks after
it was captured. A fielded player who has since left the catalogue is read by
the Biwenger slug stored with the projection. After that it is stored as
final — the reason and who had no report, no points — and the round is not
read again. Each run logs what the capture and the collection did
(`Projection ledger ran.`).

## Running the script

The script remains for reading the comparison, and for backfilling rounds
that finished before the ledger existed. Dry run by default: it prints and
writes nothing until `--apply`.

Per-player points come from Biwenger's public player-detail endpoint, read
**sequentially with a delay** and cached on disk. Parallel reads return 429,
and the budget is shared with the phone app. It is smaller than it looks: one
sequential run of about 200 reads, 1.2 s apart, was answered 429, and from
then on the whole public host refused that machine, the competition data
included. This is why it is a script run by
hand rather than anything scheduled.

Needs ADC for Firestore (`gcloud auth application-default login`) and Biwenger
credentials in `.env`.

## What is stored

One document per round in `proyecciones`, written by the daily digest **while
the round has not yet kicked off**, overwriting on each run. What survives is
therefore the last projection before Biwenger freezes the eleven — which it
does at the round's first kick-off (`settings.lineupRoundChanges = 0`, see
`biwenger-official-rules.md`). Forcing a digest before kick-off just refreshes
it; running one afterwards writes nothing.

Each document holds both elevens, the per-player projections behind them, and
once graded, the real outcome. 38 documents a season.

Per player: JP's number, Oráculo's points, chance and **the Oráculo lists he
was on** (`oraculo_lists` — the ⭐ in the lineup message), and the blend. The
outcome's `player_points` covers **the whole squad**, not only the eleven
fielded: until 25/10 only the eleven were scored, so Yuri's 21 from the bench
— on two Oráculo lists, projected 321 — left no trace, and the ledger could
never learn from who was left out. Bench reads cost one request per extra
player, once per finished round. `applied_total` is still the eleven's score.
How much a list should move the projection is decided from this record, once
it holds a few rounds.

**Where the two totals come from.** `report.py --apply` stores
`blended_total` and `jp_only_total`; the daily collection stores
`player_points` and no totals, so `projection_ledger.outcome_totals` scores
both elevens from those points, and only when every player of both has them.
Until it did, grading skipped every automatically collected round without a
word, and the script crashed on them.

**The league, both halves.** Each projection also stores
`league_projection`: every squad's projected eleven (`total_sf`) from the same
morning, read through `league_compare` (eight squad reads, cached five
minutes; a failed read leaves our own projection stored without it). Each
outcome stores `league_points`: what every squad scored, from the round read
the collection already makes, at no extra cost. `projection_ledger.league_ranking`
sets the two side by side and the script prints it per round. It answers a
different question from the blend's: whether the projection ranks our squad
near the top in rounds it finishes at the bottom. It is a question about the
projection and the shape of a squad, so it is not graded against a threshold
here. Read it over several rounds, not one.


**Jornada Perfecta for everyone.** Each projection also stores `league_jp`:
Jornada Perfecta's SF for every player it projects in the competition, keyed
by the Biwenger id as a string, from round 13 on. It costs no request — the
morning already holds both the player list and the JP read — and about 8 KB a
document, exempt from Firestore indexing (`infra/firestore.tf`). It is what
the opponent effect below compares against.

**Each team's outlook.** Each projection also stores `team_outlook`: for every
fixture of the round, each side's win, draw and loss chances, expected goals
for and against, and clean-sheet chance, from Analítica Fantasy's calendar
predictor (one page read an hour, cached; a Poisson model,
`poisson-team-strength-v2`). The page gives a clean-sheet factor only where it
stands out, so it is derived for every row as `exp(-goals_against)`, which
matches it where given (Real Madrid against Celta: 0.458 against the page's
0.4605). Team names are the site's ("Celta de Vigo"), not Biwenger's. It is
there to grade one question before anything acts on it: whether picking the
captain, or a defender, by his team's chance to win or keep a clean sheet
would have scored more than the projection alone. The league's bonuses are
worth about 2 points a round, so expect a small answer.

**Both Oráculo scales.** Each projection also stores `oraculo_scales`: for the
~40 players Oráculo carries both on its predictions page and in its API lists
for the same fixture, both numbers. They disagree by more than a constant
(Arda Güler 5.39 on the page against 8.41 in the API on 8/11), and the blend
reads the page. Graded against real points over a few rounds, they say which
one tracks Biwenger's scale. No request is added: both reads are the hour's
cached ones.

**Oráculo for everyone.** Each projection also stores `league_oraculo`: the
predictions page's points (Diario AS scale), the all-player route's number,
`chance` and fixture day for every Biwenger player it carries. Oráculo
regenerates a past round's numbers and zeroes `chance` after the match, so
this capture is the only clean record for grading the blend over the whole
competition, or a lineup gate on `chance`.

Oráculo fills in as the kick-off approaches, and the document is replaced on
every capture, so the read's hour is kept: `oraculo_reads` has one line per
capture (time, hours to the first kick-off, how many players had points and a
chance) and `first_read` keeps the round's earliest capture whole, Jornada
Perfecta's numbers included. The last capture is the kick-off tick's, 15–30
minutes before the first match; the first is usually a morning digest days
earlier. Grade a decision against the read nearest to when it was taken.

`oraculo_fixtures` keeps what the lists response says of each fixture: odds,
predicted score and each side's top players. No decision reads it.

The site's other pages were looked at and left out: the power ranking has no
starter information (it ranked Espanyol's benched keeper first), and the
saves and rating leaderboards are season averages the projections already
contain.

## The opponent effect

`scripts/projections/opponent_effect.py` asks whether facing Barcelona or Real
Madrid sinks a player's points, and whether Jornada Perfecta already prices it
in. It writes nothing to Biwenger or Firestore.

Each appearance is measured against **the same player's mean in his other
games**, Barcelona and Madrid left out of that mean. A weak defender is
therefore never mistaken for a bad fixture.

**Where the points come from.** The competition catalogue's `fitness`
(`score=2`, SofaScore): each player's last five results, newest first, one
entry per game of his club. The round route (`/rounds/la-liga/{id}`) says who
played each game and nothing more. **Its `reports[].points` must not be used
as a score**: with `score=2` it differed from the real one for 278 of the 309
players of round 14 (a keeper on 4 read 0). The first measurements here, up to
round 12, were taken from it and are withdrawn. The catalogue lines up with
the reports exactly (1,566 reports over rounds 10 to 14, every one with a
score), and the script prints that check on every run.

So one run sees five games per club and costs ten public reads (the round
list, eight rounds, the catalogue). `--history FILE` keeps every appearance
seen and merges the next run into it: run at least every five rounds, the
file holds the season from round 10 on. Rounds 1 to 9 would take one
player-detail read per player, some 550 on a route that is rate-limited hard,
and are not fetched.

Measured on rounds 10 to 14 (2 December 2026; a defender or keeper averages
about 4 a game):

| Against | Defenders | Keepers |
|---|---|---|
| Barcelona | −4.8, 19 of 19 below their own mean; 5 of 5 games negative | −3.7 (n = 4) |
| Real Madrid | −2.1, 13 of 18 below; 4 of 5 games negative | +1.6 (n = 5) |
| Next worst (Deportivo, Sevilla) | about −1 | — |

Five games each is a small sample; the direction matches what the withdrawn
figures said.

How to read it:

- **The per-game count comes first.** One heavy defeat sinks a whole back
  line, so five defenders in one game are one observation, not five.
- **Appearances include substitutes.** The round payload has no minutes.
- **The league's own scoring would widen the gap.** It adds play, win and
  clean-sheet bonuses, which rarely come against these two.
- **Jornada Perfecta did not move for the fixture** in the five cases our
  own squad holds (Tenaglia 442 against Barcelona, his highest; Juan
  Iglesias, Rioja and Joan García flat against Madrid). Five cases are an
  anecdote; `league_jp` turns them into a sample, printed in the script's
  last block once graded rounds carry it.

There is no threshold and no verdict here, as with the blend: a rule that
benches a defender against these sides goes to `openspec/changes/` first,
with this output as its evidence.

## Where the gap comes from

`scripts/projections/squad_gap.py` splits every manager's round into the
SofaScore base (`rawStats.score2`) and each of the league's bonuses: playing
past 65 minutes, win minus loss, the clean sheet, and the rest (cards,
penalties, assists). It also gives the share of the round its two best players
carried. Read-only. It is the evidence for
`openspec/changes/squad-composition/`, whose three candidate answers (ceiling,
team strength, the rest of the eleven) it tells apart.

Each manager's round is rebuilt from his applied lineup: a starter who did not
play is replaced by the reserve of his line, the captain counts twice. The
rebuild is close, not exact: 24 of 70 manager-rounds match the league to the
point, with a mean error of 1.8. `personalizado` is verified on two players'
seasons, not on every rule of the annex. Read the per-round averages, never
one round.

Rounds 1–11, all 70 manager-rounds, per round:

| | Points | Base | Play | Win − loss | Clean sheet | Top two |
|---|---|---|---|---|---|---|
| Leader | 74.8 | 64.0 | 9.6 | +1.3 | 1.9 | 31 (41 %) |
| Us | 52.6 | 44.7 | 8.6 | −0.7 | 2.0 | 25 (47 %) |

How to read it:

- **Base against bonuses.** The gap to the leader is 22 points a round; the
  base explains 19 of them.
- **Top two in points, not only as a share.** A high share can mean strong
  stars or a weak rest. Here the leader's best two outscore ours by 6 a round,
  the other nine by 16.
- **Set it against money.** Points a round per million of team value put the
  squad in the league's middle; the gap is the size of the budget.
- **A left-out round is not random.** A manager-round is dropped when any of
  its players is unread, and the unread ones are the most recent signings.
  The player endpoint on the authenticated host (`biwenger.as.com`) answered
  while the public one refused, and carries the same `rawStats`.
- **Two scales called SofaScore.** The public round endpoint with `score=2`
  returns a number that differs from the player-detail `rawStats.score2` by up
  to 3 points a match. Only the second is the base of the league's scoring;
  the first gave a decomposition that put most of the gap in the bonuses, and
  it was wrong.

## What each round holds

`scripts/projections/coverage.py` prints one row per stored round and one
column per part, from `projection_ledger.coverage`: captured, not captured,
pending (the round is not collected yet), covered (a sibling round of its
matchday holds it) or refused. A part a round never captured is absent from
the document and reads *not captured*; nothing is written to say so, because a
placeholder inside `actual` would stop the daily collection from ever choosing
the round, and the capture replaces the whole document on every run.

Rounds 1 to 11 never captured the league's extras: they began at round 12
or 13, or later. Every manager's points and lineups, though, are Biwenger's
to give for any closed round, so `scripts/projections/backfill_league.py`
filled them in for every round that holds an outcome. Every id of a split
matchday answers the same matchday totals, so only the round holding it is
read. A round whose matchday still has a game to play (J8 until 5202 is
played) waits, like the daily collection.

Both `coverage.py` and `report.py` read one season, the current one unless
`--season` says otherwise (`all` mixes them). Grading never mixes seasons by
default: the dials may have changed between them. The season rollover
(`season-rollover` skill) closes the ending season's ledger before the bump,
since nothing collects a round once Biwenger has stopped listing it.

`actual.applied.points` is our **season** total at that round, not the round's
score: it is read from the standing, beside the lineup. The round's score is
`applied_total` or our row in `league_points`.

## When the numbers look wrong

The script caches player reads on disk. A cached player that has no report
for the round being asked about is fetched again, because a copy read before
the round was played would otherwise pass for "no data" — that once made a
finished round look empty. If numbers still look wrong, clear
`packages/biwenger_tools/scripts/projections/.cache/`: it once kept serving
broken responses long after the cause had been fixed, eight rounds of
`0 pts reales` that looked like a terrible squad rather than an empty read.

The daily collection does not use this cache: it reads each player live.
