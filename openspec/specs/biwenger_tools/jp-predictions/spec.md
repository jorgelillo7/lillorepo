# Capability: jp-predictions

Reads the full LaLiga player list with next-matchday projections from Jornada
Perfecta's private mobile API. It is the only source a decision reads for
availability and projected points.

- **Source:** `packages/biwenger_tools/sdk/jp.py`
- **Verified by:** `packages/biwenger_tools/sdk/tests/test_jp.py`

---

### Requirement: A masked auth failure is an error, not an empty league

`fetch_all_players` SHALL raise `RuntimeError` when JP answers 200 with no
`players`. The message SHALL say the token has probably rotated and how to
extract a new one from the app's bundle. A non-2xx status SHALL escape from it
as `requests.HTTPError`. `check_api_health` SHALL raise `RuntimeError` in every
failure case: a non-200, an empty payload, or JP being unreachable.

JP answers a rotated or invalid token with HTTP 200 and `{"error": "auth"}`.
Checking the status alone would parse that as an empty league, and the digest
would run on no data. The token lives in the mobile app's JS bundle, so the
fix is always the same extraction, and the error carries it. The health probe
wraps everything in `RuntimeError` so the orchestrator's top-level handler has
one well-known type to catch.

#### Scenario: auth error, empty payload, HTTP error, network error
- **WHEN** JP returns 200 with `{"error": "auth"}` **THEN** `fetch_all_players`
  raises "token posiblemente rotado"
- **WHEN** the health probe sees an empty `players` or an HTTP 403 **THEN** it
  raises `RuntimeError`
- **WHEN** the health probe cannot reach JP **THEN** it raises "JP API
  unreachable"
- **WHEN** JP answers with players **THEN** the health probe passes
- *Verifies:* `test_fetch_all_players_raises_on_auth_error_masked_as_200`,
  `test_check_api_health_raises_on_empty_players`,
  `test_check_api_health_raises_on_http_error`,
  `test_check_api_health_wraps_connection_error`,
  `test_check_api_health_passes_on_success`

#### Scenario: a server error is not a rotated token
- **WHEN** JP answers 500 to the full fetch **THEN** `fetch_all_players`
  raises `requests.HTTPError`, not the token-rotation `RuntimeError`. An
  outage is loud on its own terms and does not send anyone to re-extract a
  token that still works. In production `check_api_health` runs first and
  wraps it in `RuntimeError`.
- *Verifies:* `test_fetch_all_players_lets_a_server_error_escape_as_http_error`

### Requirement: Re-fetch only when JP has refreshed

A cold call SHALL fetch the whole list, page by page. A warm call SHALL first
send a `limit=5` probe and return the cached list when the highest
`updated_at` in the probe sample matches the cached fingerprint. It SHALL
re-fetch when the fingerprint moves. Players in the sample with no
`updated_at` SHALL be ignored when computing the fingerprint. The cache is per
process and keyed by competition and scoring type.

JP rewrites all ~549 players over a batch window of a few minutes, so each
player carries its own timestamp. The maximum across a sample is a stable
fingerprint of the snapshot. Reading a single player was not: its position in
`priceIncrement DESC` shifts between requests. The probe costs about 200 ms,
while a full fetch costs seconds.

JP answers at most 100 players a request, whatever `limit` asks for (since
December 2026; before, one `limit=600` read held the league). The full fetch
SHALL read pages of 100 from `offset` 0 until a page comes back short, keep each
player once, and log an error when the league comes back under 300 players: a
player missing from the list reads as "no projection" everywhere, and the
morning lineup fielded nine of a squad's sixteen as zeros before the paging
was noticed.

#### Scenario: every page is read
- **WHEN** JP caps each answer at 100 **THEN** the fetch reads offsets 0, 100,
  200… and returns all 552 players, each once
- **WHEN** a page comes back short **THEN** no further page is read
- *Verifies:* `test_fetch_all_players_walks_every_page_of_a_capped_answer`,
  `test_fetch_all_players_stops_at_the_first_short_page`

#### Scenario: cold fetch, warm hit, refresh, gap in sample
- **WHEN** the cache is cold **THEN** one full request is sent, carrying the
  token and `showPredict=true`
- **WHEN** the probe's fingerprint is unchanged **THEN** the cached list is
  returned after one `limit=5` call
- **WHEN** any player in the sample has a newer `updated_at` **THEN** the full
  list is fetched again
- **WHEN** one sampled player has no projection **THEN** the fingerprint uses
  the others and the cache still hits
- *Verifies:* `test_fetch_all_players_returns_list`,
  `test_fetch_all_players_uses_cache_when_fingerprint_unchanged`,
  `test_fetch_all_players_invalidates_when_any_top_player_refreshes`,
  `test_fetch_all_players_probe_resilient_to_player_without_timestamp`

#### Scenario: a failed probe never serves the cache
- **WHEN** the probe fails with a warm cache **THEN** the full list is fetched
  again (`100`, `5`, `100`)
- **WHEN** the cached list has no timestamps and the probe fails **THEN** two
  absent fingerprints are not a match, and the full list is fetched
- *Verifies:* `test_a_failed_probe_with_a_warm_cache_falls_through_to_a_full_fetch`,
  `test_a_failed_probe_never_matches_a_cache_without_timestamps`

### Requirement: No projection is one state, read in one place

`get_predict_rate(player, score_type)` SHALL return the `rate` for the
requested scoring type. It SHALL return `None` when the player is `None`, when
the player has no `predict` entries, or when the requested type is absent.

A Biwenger player JP has not listed yet reaches this function as `None`. That
is a normal state, not a caller error, and it means the same as a player with
no scheduled match: no projection. Nine of the ten call sites guarded for it
and the tenth did not, which took the league ranking down. The guard lives
here, once.

#### Scenario: rate found, missing, no player
- **WHEN** the player has the requested type **THEN** its rate is returned
- **WHEN** `predict` is empty, missing or lacks the type **THEN** `None`
- **WHEN** the player itself is `None` **THEN** `None`
- *Verifies:* `test_get_predict_rate_returns_value`,
  `test_get_predict_rate_returns_none_when_missing`,
  `test_get_predict_rate_treats_a_missing_player_as_no_projection`
