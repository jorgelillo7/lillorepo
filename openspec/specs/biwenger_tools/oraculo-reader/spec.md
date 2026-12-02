# Capability: oraculo-reader

Reads Analítica Fantasy's Oráculo, the second opinion next to Jornada
Perfecta: its recommendation lists and its per-player projections. It reports
what Oráculo says and decides nothing itself.

- **Source:** `packages/biwenger_tools/sdk/oraculo.py`
- **Verified by:** `packages/biwenger_tools/sdk/tests/test_oraculo.py` (fixtures in `packages/biwenger_tools/sdk/tests/data/`),
  `packages/biwenger_tools/api/tests/test_orchestration.py`

---

### Requirement: The scoring system is verified, never assumed

`fetch_picks` SHALL request the recommendation lists for an explicit scoring
system (Biwenger's by default). It SHALL raise `OraculoError` when the
`sistema` the API echoes back differs from the one requested.

The same player projects 7.38 under LaLiga Fantasy and 3.60 under Biwenger. A
read against the wrong scoring system looks healthy while halving every
projection, and nothing downstream could tell. The API route is used precisely
because it is the only one that can be asked for a scoring system and that
reports which one it served. An unverified answer is worth less than no answer.

#### Scenario: lists read, scoring system checked
- **WHEN** the API serves the requested `sistema` **THEN** the result carries
  the matchday, `generated_at`, the model tag, the eight recommendation lists
  and the fixtures
- **WHEN** the API serves a different `sistema` **THEN** `OraculoError` is
  raised, naming it
- *Verifies:* `test_picks_returns_the_lists_and_the_matchday`,
  `test_the_scoring_system_is_verified_not_assumed`

### Requirement: A failed read raises, it never returns empty

An HTTP error, a timeout or a page with no parseable data SHALL raise
`OraculoError`. It SHALL NOT come back as an empty list.

"Oráculo has no opinion on anybody" and "the read broke" call for opposite
responses. An empty list would make them look the same.

#### Scenario: HTTP failure, timeout, unparseable page
- **WHEN** the picks API answers 500 or times out **THEN** `OraculoError` is
  raised
- **WHEN** the predictions page carries no RSC flight payload **THEN**
  `OraculoError` is raised
- *Verifies:* `test_an_http_failure_raises_rather_than_returning_nothing`,
  `test_a_timeout_raises_too`, `test_an_unparseable_page_raises`

### Requirement: Whole-squad projections come from the predictions page

`fetch_predictions` SHALL return every player row embedded in the
`/biwenger/predicciones` page's Next.js flight payload, de-duplicated by
`playerId`. A row with `predictedPoints == 0` SHALL be kept.

Those points are **Diario AS**, not SofaScore. The site fixes the page's
provider to `biwenger-diario-as` (Güler 5.74 on the page, 5.86 from the API
with `biwenger-diario-as`, 8.41 with `biwenger-sofascore`, 9/11), and no
path, query or cookie selects another; no public route gives SofaScore points
for the whole matchday (`docs/external/analitica-fantasy-api.yaml`). The
blend's percentile map aligns the magnitudes, not the order the two scoring
systems put players in.

So the page's points SHALL NOT reach the blend. `with_points_from` SHALL give
each page row the `predictedPoints` of the same player and fixture in another
source, and `None` to every other row, keeping the row — its identity and
`chance` are scale-free. `in_sofascore` is that over the API's SofaScore
lists; `fetch_fantasy_points` SHALL read the one route with a number for every
player of a round (LaLiga Fantasy scale, cached an hour, an empty answer is an
error), which the blend reads as a ranking through its percentile map.

The context (`orchestration._read_oraculo`, the draft's ranking included)
SHALL take every row's points from one source: the all-player route when
`ORACULO_POINTS` is `all` (the default), the lists otherwise or when that read
fails. With the lists the blend reads Oráculo for the ~40 listed players only. Coverage counts players with points, not players
matched by name, and is judged once per request over the league
(`custom_prediction.global_scale`): with the lists, about one player in twelve
has points, the request stays under `ORACULO_MIN_COVERAGE` and reads Jornada
Perfecta alone.

#### Scenario: only SofaScore points reach the blend
- **WHEN** a page row's player and fixture are on the SofaScore lists **THEN**
  he takes that number
- **WHEN** they are not, or the list has him for another fixture **THEN** his
  row stays, with `chance`, and `predictedPoints` is `None`
- **WHEN** the context is built **THEN** the index carries those rows
- **WHEN** `ORACULO_POINTS` is `all` **THEN** every row takes the all-player
  route's number for its fixture, a listed player included, and the lists
  still name who is on them
- **WHEN** that route fails **THEN** the lists lend their points and the read
  still succeeds
- *Verifies:* `test_page_points_are_replaced_by_the_sofascore_lists_or_dropped`,
  `test_page_rows_take_points_for_the_same_player_and_fixture_only`,
  `test_fantasy_points_asks_for_one_round_and_is_cached`,
  `test_fantasy_points_with_no_players_is_an_error_not_an_empty_list`,
  `test_fantasy_points_without_a_round_is_an_error_and_no_request`,
  `test_every_player_takes_points_from_the_all_player_route`,
  `test_a_failed_all_player_read_falls_back_to_the_lists`,
  `test_a_pick_for_another_fixture_does_not_lend_its_points`,
  `test_the_blend_reads_sofascore_points_never_the_pages_diario_as`

The API's recommendation lists only cover highlights. The page is the only
source for the rest of the squad, and it carries its data inside the HTML
rather than behind an endpoint. Parsing that payload is the fragile part of
the reader, so a change in the site's framework has to break a test and not
the service. A zero is a real answer: the site shows `Esperado 0.00` for a
player it expects not to play. Dropping the row would make that player
indistinguishable from one Oráculo does not carry.

#### Scenario: rows read out of the page, zero kept
- **WHEN** the page is served **THEN** every `playerId` in its flight payload
  is returned once
- **WHEN** a player projects 0 **THEN** the row is present with
  `predictedPoints == 0`
- *Verifies:* `test_predictions_are_read_out_of_the_flight_payload`,
  `test_a_row_without_a_projection_is_kept_and_marked`

### Requirement: One matchday at a time

`matchday_dates` SHALL return the `YYYY-MM-DD` dates of the picks' fixtures,
and `rows_for_dates` SHALL keep only the prediction rows whose fixture falls on
one of them. `lists_for` SHALL name, in sorted order, the recommendation lists
a player appears in.

The predictions page carries one row per player, for his next fixture, so it
can span two matchdays at once. The fixture dates from the API are what tells
them apart where one matchday is wanted (the ledger's `oraculo_scales`).

The context (`orchestration._read_oraculo`) SHALL NOT filter by date: it keeps
every row, and a row takes points only when the lists carry the same player
for the same fixture. Filtering to the current matchday's dates dropped every
player of a club whose next game was an advanced or postponed fixture.

#### Scenario: filter to one matchday, resolve a player's lists
- **WHEN** the picks name fixtures on two dates **THEN** `matchday_dates`
  returns exactly those dates, and `rows_for_dates` drops rows played on any
  other day
- **WHEN** a player appears in several lists **THEN** `lists_for` returns them
  sorted, and returns `[]` for a player in none
- **WHEN** the context is built and a player's next fixture is off the
  matchday's dates **THEN** his row stays, with `chance` and no points
- *Verifies:* `test_matchday_dates_come_from_the_api_fixtures`,
  `test_a_successful_read_keeps_every_players_next_fixture`,
  `test_rows_are_filtered_to_one_matchday`,
  `test_lists_a_player_belongs_to_are_resolvable`

### Requirement: A matchday is read from its own page

`fetch_round_predictions(season, number)` SHALL return the player rows of
`/biwenger/predicciones/la-liga/temporada-{season}/jornada-{number}`, one per
`playerId`, cached an hour; without a season or a number it SHALL raise and
send nothing. `with_missing_from` SHALL complete those rows with the round-less
page's row for every player the matchday's page lacks; such a row keeps its
own fixture, so it takes points only when that fixture is one of the
matchday's.

The matchday's page is rebuilt less often than the round-less one: on 2
December 2026 the Jornada 15 page dated from 30 November and lacked two clubs
that played that evening. It also lacks every club with an earlier game still
to play, and for those the all-player route holds a placeholder (chance 50 for
all 114 players of the four clubs, Mbappé on 3.19 against 13.6 for the game
he was about to play), so they SHALL keep their row and `chance` and take no
points until the site projects that matchday for them.

The context SHALL read Oráculo by Biwenger's rounds
(`round_fixtures.read_open`): `oraculo_index` over the matchday Jornada
Perfecta's fixtures belong to, so the blend compares the same game, and
`oraculo_target_index` over the round the lineup lands on when that is
another matchday. Points come from the all-player route for that matchday, for
the same player and fixture. When the calendar or the matchday's page cannot
be read, the index is over each player's next fixture from the round-less
page, as before. What each source is for is summarised in
`packages/biwenger_tools/README.md`, "How a player is valued".

#### Scenario: Oráculo by matchday
- **WHEN** a matchday's page is asked for **THEN** the request names the season
  and the number, and a second call within the TTL is served from the cache
- **WHEN** the number is missing **THEN** it is an error and no request is sent
- **WHEN** the page lacks a player **THEN** his round-less row completes it,
  and takes no points when its fixture is in another matchday
- **WHEN** a matchday is brought forward while Jornada Perfecta projects the
  weekend **THEN** the blend's index is the weekend's and the lineup's index
  the advanced matchday's
- **WHEN** a club's next fixture is the advanced game **THEN** its players take
  no placeholder for the weekend
- **WHEN** the matchday's page fails, or the calendar cannot be read **THEN**
  the index is each player's next fixture
- *Verifies:* `test_a_matchdays_page_is_asked_by_season_and_number_and_cached`,
  `test_a_matchdays_page_without_a_matchday_is_an_error_and_no_request`,
  `test_a_matchdays_page_is_completed_with_the_players_it_lacks`,
  `test_oraculo_is_read_for_the_round_jp_projects_and_for_the_target_round`,
  `test_a_player_not_yet_projected_for_a_matchday_takes_no_placeholder`,
  `test_an_unreadable_matchday_page_falls_back_to_each_players_next_fixture`,
  `test_without_the_calendar_oraculo_is_read_as_each_players_next_fixture`

### Requirement: Polite by construction

Every request SHALL identify itself with a `lillorepo` user agent and never
imitate a browser. Results SHALL be cached per process for an hour.

The site keeps the ability to see this reader, rate-limit it or block it,
which is what separates reading from hiding. The model retrains hourly, so a
shorter cache would spend someone else's bandwidth and gain nothing.

#### Scenario: identified, cached
- **WHEN** a request is sent **THEN** its `User-Agent` contains `lillorepo`
  and not `Mozilla`
- **WHEN** `fetch_picks` is called twice within the TTL **THEN** the network
  is hit once
- *Verifies:* `test_the_reader_identifies_itself`,
  `test_the_second_call_is_served_from_cache`

#### Scenario: the cache expires
- **WHEN** a second read comes one second inside the TTL **THEN** it is served
  from the cache
- **WHEN** a read comes past the TTL **THEN** it reaches the network again
- *Verifies:* `test_the_cache_expires_after_its_ttl`
