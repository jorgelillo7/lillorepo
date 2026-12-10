# Capability: web-dataviz

The public Flask site on Cloud Run that visualises league data: season-scoped
content pages, palmarés, the market/justice table, the competitions page, a
season-agnostic calendar, and a CSRF- and rate-limit-protected admin surface.

- **Source:** `packages/biwenger_tools/web/routes/` (`main.py`, `admin.py`,
  `season.py`), `app.py`, `repository.py`, plus the pure readers `h2h.py`,
  `competiciones.py`, and `packages/biwenger_tools/cascades.py` (shared with
  the scraper's summary)
- **Verified by:** `packages/biwenger_tools/web/tests/test_web_app.py`,
  `test_h2h.py`, `test_competiciones.py`, `test_cascades.py`,
  `core/tests/test_gcp_services.py`

---

### Requirement: Season routing

The root SHALL redirect to the current season, and a `before_request` hook
SHALL resolve the active season from the URL, ignoring malformed season
segments rather than erroring. A first path segment that is not shaped like a
season (`NN-NN`) SHALL be a 404 with the site's own page, and SHALL read no
data: `/<season>/` matches any word, and a mistyped address must not show an
empty tablón for a season nobody played.

#### Scenario: redirect and resolution
- **WHEN** `/` is requested **THEN** it redirects to the current season
- **WHEN** the URL season segment is invalid **THEN** it is ignored, not fatal
- **WHEN** the first path segment is not a season **THEN** the site's 404 page
  renders and the repository is not read
- *Verifies:* `test_home_redirects_to_current_season`,
  `test_before_request_manages_season`, `test_before_request_ignores_invalid_url`,
  `test_an_address_that_is_not_a_season_is_a_404_page`

### Requirement: Every section is reachable without script

Every page SHALL carry one navigation with the eight sections, the current one
marked with `aria-current="page"`. On a phone it is a tab bar whose last four
links, and the list of seasons, open as native popovers, so no section depends
on JavaScript to be reached: a menu that opens from a script leaves a phone
with scripts off on the page it landed on. The links SHALL tell
the season's pages from the league-wide ones. The section once called Salseo is
Prensa, at `/{season}/prensa`; `/{season}/salseo` SHALL redirect to it
permanently, query string included, because links to it are out and installed
apps may open on it.

#### Scenario: navigation
- **WHEN** any page renders **THEN** its one `<nav>` holds the eight links, one
  of them current, and the "Más" and season lists are popovers of their buttons
- **WHEN** the links are listed **THEN** Participación sits under the season's
  label and Palmarés, Reglamento and Calendario under "La liga"
- **WHEN** `/{season}/salseo?tab=datos` is requested **THEN** it is a 301 to
  `/{season}/prensa?tab=datos`
- *Verifies:* `test_the_navigation_reaches_every_section_without_script`,
  `test_nav_separates_what_the_season_selector_governs`,
  `test_nav_names_the_rulebook_by_its_name`,
  `test_the_old_salseo_address_redirects_to_prensa_for_good`

### Requirement: Sections of one page are tabs

Where a page shows one of several sections (Crónicas and Datos on Prensa, one
competition on Competiciones), the switcher SHALL be a tab interface: a named
`role="tablist"` of `role="tab"` buttons with `aria-selected`, and one
`role="tabpanel"` per tab, named by its tab with `aria-labelledby`. The
selected tab and `hidden="until-found"` on every other panel SHALL be in the
HTML the server sends, so the browser's find-in-page still reaches a panel
that is not shown; a match there SHALL select its tab. The tablist SHALL be one stop in the Tab order, the
selected tab: the script gives the others `tabindex="-1"`, the Left and Right
arrows, Home and End move focus between tabs, and the focused tab is selected.
Tabs carry no `aria-controls` (Modern Web Guidance, `tabs`: no screen reader
uses it). With scripts off the page SHALL show every panel, each under its
heading, and no tab strip.

#### Scenario: tabs
- **WHEN** Prensa renders **THEN** Crónicas is the selected tab, its panel is
  shown and the Datos panel carries `hidden="until-found"`
- **WHEN** Competiciones renders **THEN** the first competition is the
  selected tab and every other panel carries `hidden="until-found"`
- **WHEN** find-in-page matches text in a panel that is not shown **THEN** the
  script selects that panel's tab
- **WHEN** either page renders **THEN** no tab carries a `tabindex` from the
  server, so each one stays reachable where the script does not run
- **WHEN** a tab has focus and an arrow key, Home or End is pressed **THEN**
  the script moves focus to that tab, selects it and shows its panel
- *Verifies:* `test_prensa_sections_are_tabs_with_their_state_in_the_html`,
  `test_competiciones_sections_are_tabs_with_their_state_in_the_html`,
  `test_the_tab_script_moves_between_tabs_with_the_keyboard`

### Requirement: Content views degrade, never 500 blindly

Content pages (comunicados, prensa, participación, mercado) SHALL render from
Firestore/repository data, computing derived counts, and SHALL handle upstream
failures gracefully (a data-source exception renders an error state, not a raw
stack trace). The mercado page SHALL render a valid empty state when there is
no data.

#### Scenario: success and failure paths
- **WHEN** data is present **THEN** counts render (participación, comunicados,
  mercado)
- **WHEN** the data source raises **THEN** an error state renders
- **WHEN** the mercado has no data **THEN** an empty state renders
- *Verifies:* `test_comunicados_success`, `test_comunicados_general_exception`,
  `test_participacion_renders_calculated_counts`, `test_mercado_success`,
  `test_mercado_no_data`

### Requirement: Comunicados pages move by cursor, not by offset

The comunicados page SHALL read one page at a time from a cursor — `after`
the last message of the newer page, `before` the first of the older one —
and SHALL link "Más recientes" / "Más antiguos" with "Página N de M" between
them. A page without a cursor, or whose cursor message no longer exists, SHALL
be the first page.

Firestore bills an offset's skipped documents as reads, so page 14 cost 98
reads; a cursor page costs the same on any page. The price is that a page can
no longer be jumped to by number.

#### Scenario: moving through the pages
- **WHEN** the first page is shown **THEN** "Más antiguos" carries its last
  message as the cursor, and there is no newer link
- **WHEN** a middle page is read **THEN** it reads from its cursor and links
  both ways; going back to page 1 needs no cursor
- **WHEN** the cursor message is gone, or an old `?page=N` link has none
  **THEN** the first page renders
- **WHEN** the repository reads a page **THEN** it starts after the cursor
  document — downwards for older, upwards for newer — and never uses an offset
- *Verifies:* `test_the_older_link_carries_the_last_message_as_its_cursor`,
  `test_a_middle_page_reads_from_its_cursor_and_links_both_ways`,
  `test_going_back_to_page_one_needs_no_cursor`,
  `test_a_cursor_that_no_longer_exists_shows_the_first_page`,
  `test_an_old_numbered_link_without_a_cursor_is_page_one`,
  `test_an_older_page_starts_after_its_cursor`,
  `test_a_newer_page_reads_upwards_from_its_cursor_and_comes_back_newest_first`,
  `test_a_missing_cursor_is_none_not_a_page`

### Requirement: Palmarés rules

The palmarés SHALL render multas with the farolillo (last place) marker and
special-tournament slots, and SHALL only show special cups from season 25-26
onward (earlier seasons had none).

#### Scenario: markers and season gating
- **WHEN** rendering the palmarés
- **THEN** the farolillo marker and special slots appear; special cups are
  hidden for seasons before 25-26
- *Verifies:* `test_palmares_renders_multas_with_farolillo_marker`,
  `test_palmares_renders_special_tournament_slots`,
  `test_palmares_skips_special_cups_before_25_26`

### Requirement: the sheet describes the competitions, not the config

The competitions page SHALL build its tab strip from the tabs of the
spreadsheets a season points at, classifying each tab by its own shape: a
`Jornada | Partido` header row is the Liga H2H fixture block, a `Jornada |
Grupo` header row is a group stage's fixture list, and `Nombre de la liga` in
A1 is a table competition. A fixture list SHALL render inside the tab of the
table competition right before it in the same workbook — the standings it
feeds — below that table; with no such table it SHALL be a competition of its
own, labelled from the title above its header. Its matches SHALL read from the
first six columns only — the sheet's working sums to the right stay off the
page — and render grouped by jornada, one line per match (group, home, score,
away), the winner highlighted; played rounds and the next one to play show
unfolded, later rounds fold. A tab in none of these formats, or one with no data rows yet, SHALL be
named on the page — never dropped in silence.

Configuration SHALL hold one entry per season, listing spreadsheet ids
separated by `;`, so a season may span several workbooks without a code
change. The separator is not a comma because `gcloud run deploy
--set-env-vars` splits its own argument on commas, and one inside a value
fails the deploy before the app starts. Adding, renaming or
retiring a competition SHALL therefore require no code, no secret and no
deploy: a sheet id per competition per season is what left these pages empty
for a year.

On a phone, a table of six columns or fewer — a group's standings — SHALL
render as a table; a wider one folds each row into a card, since one column
per round would scroll sideways without end. Cards made the standings read
like a round of matches.

A season whose sheets hold nothing SHALL say so rather than render empty
panels, and the page's former `/{season}/lloros-awards` address SHALL redirect
to it permanently.

#### Scenario: tabs come from the workbook
- **WHEN** a workbook holds an H2H tab and a cup tab **THEN** both render as
  tabs, labelled from the sheet rather than the tab name
- **WHEN** a season lists two workbooks **THEN** their tabs concatenate
- **WHEN** a group stage's fixture list follows its standings tab **THEN** its
  matches render under the standings, in the same tab, and are not reported
- **WHEN** a fixture list has no table right before it in its workbook **THEN**
  it renders as a tab of its own
- **WHEN** a tab matches none of the formats, or has no rows **THEN** it is
  reported on the page
- **WHEN** the season has no workbook **THEN** the page states there are no
  competitions registered
- **WHEN** a section has six columns or fewer **THEN** a phone shows it as a
  table; a wider one shows a card per row
- *Verifies:* `test_competiciones_renders_every_tab_from_one_read`,
  `test_a_season_can_span_several_workbooks`,
  `test_a_season_only_shows_the_competitions_its_sheet_holds`,
  `test_the_h2h_tab_is_found_by_its_header_not_its_name`,
  `test_a_tab_in_neither_format_is_reported_not_dropped`,
  `test_a_table_tab_with_no_data_rows_yet_is_reported`,
  `test_the_tab_takes_its_label_from_the_sheet_not_the_tab_name`,
  `test_workbooks_concatenate_in_order`, `test_a_second_h2h_tab_is_refused`,
  `test_the_old_awards_url_still_resolves`,
  `test_sheet_ids_split_on_semicolons_and_commas`,
  `test_a_fixture_list_joins_the_standings_it_feeds`,
  `test_a_fixture_list_with_no_table_before_it_is_its_own_competition`,
  `test_a_fixture_list_never_joins_another_workbooks_table`,
  `test_a_fixture_list_only_joins_the_tab_right_before_it`,
  `test_fixtures_read_as_matches_and_ignore_the_working_columns`,
  `test_rounds_follow_the_sheet_and_only_the_next_one_opens`,
  `test_a_cup_shows_its_fixtures_inside_its_own_tab`,
  `test_a_narrow_standings_table_stays_a_table_on_a_phone`,
  `test_a_wide_table_still_folds_into_cards_on_a_phone`,
  `test_a_fixture_list_is_not_mistaken_for_the_h2h`

### Requirement: a group stage is several tables in one tab

A tab SHALL be split into sections wherever a row repeats the header's labels;
that row's column A is the section title. A tab with a single section SHALL
keep column A's label as a normal column header.

Reading only the first header rendered the second group's header row as if it
were a competitor — the 25-26 Copa Santa Claus stacks `GRUPO A` and `GRUPO B`
in one tab.

#### Scenario: groups and plain tables
- **WHEN** a tab repeats its header row **THEN** each repeat opens a titled
  section and no group name lands in a data row
- **WHEN** a tab has one table **THEN** it has no section title and keeps its
  first column header
- **WHEN** a data row is shorter than the header **THEN** it survives as sent
- *Verifies:* `test_a_group_stage_splits_into_one_section_per_group`,
  `test_a_group_stage_renders_one_table_per_group`,
  `test_a_single_table_keeps_its_first_column_header`,
  `test_ragged_rows_survive`

### Requirement: one read serves the whole page

A season's workbooks SHALL be read once per cache window and every tab
rendered server-side, so switching tabs costs no request. The read SHALL take
two API calls per workbook regardless of tab count. The admin panel SHALL be
able to flush the cache so a freshly typed score can be seen without waiting
for the TTL.

#### Scenario: one fetch, cached
- **WHEN** the page is requested **THEN** each workbook is read once and every
  tab is present in the response
- **WHEN** two visits fall inside the TTL **THEN** the workbook is read once,
  and the admin flush makes the next visit read again
- *Verifies:* `test_competiciones_renders_every_tab_from_one_read`,
  `test_competiciones_read_is_cached_between_requests`,
  `test_get_workbook_reads_every_tab_in_two_calls`,
  `test_get_workbook_returns_empty_tabs_as_empty`,
  `test_get_workbook_with_no_tabs_makes_no_values_call`,
  `test_refresh_competiciones_requires_login`

### Requirement: Liga H2H is derived, not transcribed

The Liga H2H tab SHALL render the competition from the reglamento's own rules
rather than from the organiser's spreadsheet totals. The 35-matchday calendar
SHALL come from `constants.H2H_ROUNDS` (art. 3.1); the spreadsheet SHALL
contribute only the two scores per duel. The site SHALL award 3 points for a
win and 1 for a draw, SHALL treat a gap of **five points or fewer as a draw**
(art. 3.3), and SHALL count a duel as played only when **both** scores are
present. The classification SHALL be ordered by points, then goal difference,
then wins (art. 3.4); a tie surviving those three SHALL be marked as
unresolved rather than given an invented rank, because the next criterion —
the season's total Liga Regular score — is not in the spreadsheet.

A spreadsheet row naming a pairing the calendar does not have SHALL have its
scores discarded and the mismatch reported, never silently applied to a
different duel.

#### Scenario: scoring and tiebreaks
- **WHEN** two presidents finish five points apart **THEN** it is a draw; six
  apart is a win
- **WHEN** only one score of a duel is filled in **THEN** the duel has not
  been played and neither president's record moves
- **WHEN** two presidents are level on points, difference and wins **THEN**
  both are flagged as an unresolved tie
- *Verifies:* `test_draw_at_exactly_five_points_difference`,
  `test_match_unplayed_when_one_score_missing`,
  `test_win_scores_three_and_draw_one`,
  `test_tiebreak_falls_back_to_victories`,
  `test_unbreakable_tie_is_flagged_not_invented`

#### Scenario: the sheet disagrees with the calendar
- **WHEN** a row names a pairing the calendar does not have, or repeats one
- **THEN** those scores are dropped and the page names the offending row
- *Verifies:* `test_unknown_fixture_in_sheet_is_reported_not_rendered`,
  `test_duplicate_row_is_reported`, `test_scores_follow_the_pairing_not_the_column_order`

### Requirement: Competiciones answers from its last read

A season's workbooks SHALL be read in parallel. Within the TTL the cached read
SHALL be served as is; past it, the page SHALL still answer at once with the
cached read and refresh it in the background, so a visitor never waits for
Sheets once a season has been read. Only a season never read waits.

#### Scenario: a visit after the TTL
- **WHEN** the cached read is older than the TTL **THEN** the page answers with
  it at once, a background read replaces it, and the next visit shows the new
  data
- **WHEN** a season has two workbooks **THEN** they are read at the same time
- *Verifies:* `test_a_stale_read_is_served_at_once_and_refreshed_behind`,
  `test_the_workbooks_of_a_season_are_read_in_parallel`,
  `test_competiciones_read_is_cached_between_requests`

### Requirement: a failed read serves the last good one

When a season's workbooks cannot be read, the page SHALL serve the last
successful read past its TTL, with a banner saying the figures may be behind.
It SHALL NOT synthesise content: building a calendar from `H2H_ROUNDS` on
failure gives an H2H tab to a season that never played the competition, and on
a past season it would be the current roster's fixtures. With nothing cached
the page SHALL say it cannot read the data rather than render an empty one —
the Sheets credential was dead for a whole season and every page it fed went
quietly blank.

#### Scenario: outage
- **WHEN** a read fails and a previous one succeeded **THEN** that data is
  served with a staleness banner
- **WHEN** a read fails for a season that never played the H2H **THEN** no H2H
  tab appears
- *Verifies:* `test_a_failed_refresh_serves_the_last_good_read`,
  `test_a_failed_read_never_invents_an_h2h_tab`

### Requirement: Admin surface is authenticated, rate-limited, CSRF-safe

Admin login SHALL accept correct credentials, reject wrong ones, rate-limit
after a burst of attempts, and reject POSTs without a valid CSRF token. The
admin panel SHALL require a session; logout SHALL clear it. The run-scraper
action SHALL trigger the Cloud Run Job, redirect on success, flash on failure,
require login, and require CSRF.

#### Scenario: login protections
- **WHEN** credentials are wrong / a burst is sent / CSRF is missing
- **THEN** login fails / is rate-limited / is rejected
- *Verifies:* `test_admin_login_post_success`, `test_admin_login_post_fail`,
  `test_admin_login_rate_limited_after_burst`,
  `test_admin_login_post_rejected_without_csrf`, `test_logout_clears_session`

#### Scenario: run-scraper guarded
- **WHEN** triggering the scraper job
- **THEN** it runs and redirects; failure flashes; login and CSRF are required
- **WHEN** the GCP project, region or job name is not configured **THEN** the
  admin is told which, and no job call is made
- *Verifies:* `test_run_scraper_triggers_job_and_redirects`,
  `test_the_scraper_trigger_says_what_config_is_missing`,
  `test_run_scraper_shows_error_flash_on_failure`,
  `test_run_scraper_requires_login`, `test_run_scraper_rejected_without_csrf`

### Requirement: Season-agnostic calendar

The calendar SHALL render events from a cached `.ics` feed, expanding recurring
events, support month navigation (404 on an invalid month), embed event detail
for a click modal, colour events by category, and hide the filter bar when only
one category is present. A network failure fetching the feed SHALL render an
empty grid, never crash.

#### Scenario: rendering, recurrence, resilience, filtering
- **WHEN** the feed loads **THEN** the current month's events (incl. expanded
  recurring) render, coloured by category, with detail embedded for the modal
- **WHEN** navigating months **THEN** the requested month renders; an invalid
  month is a 404
- **WHEN** the feed fetch fails **THEN** an empty grid renders
- **WHEN** only one category is present **THEN** the filter bar is hidden
- *Verifies:* `test_calendario_shows_current_month_event`,
  `test_calendario_expands_recurring_event`,
  `test_calendario_network_failure_renders_empty_grid`,
  `test_calendario_navigates_to_requested_month`,
  `test_calendario_invalid_month_returns_404`,
  `test_calendario_event_detail_data_is_embedded_for_the_click_modal`,
  `test_calendario_colours_events_by_category`,
  `test_calendario_hides_filter_bar_for_a_single_category`

### Requirement: The reglamento's names resolve to Biwenger's, or fail loudly

`H2H_ROUNDS` carries the spellings the reglamento and the organiser's
spreadsheet print; `LEAGUE_MEMBERS` carries Biwenger's. Three managers differ
(`Lillo`/`Jorge`, `Lucen`/`Lucena`, `Rubén`/`Ruben`), and both sets are correct
where they live.

`H2H_NAME_ALIASES` SHALL map between them, with `resolve_h2h_name` returning a
`LEAGUE_MEMBERS` name and `h2h_member_id` a manager id. Both SHALL return
`None` for a name they cannot place: returning the input unchanged would seat a
stranger in the standings and look like it worked.

It SHALL be a table, not a normalisation rule. `Rubén`/`Ruben` is an accent,
but `Lillo`/`Jorge` are different names — a rule that solves the first while
silently failing the second is worse than no rule.

A test SHALL assert every name in `H2H_ROUNDS` resolves, so a manager added to
the calendar without an alias fails the build instead of disappearing from the
standings.

#### Scenario: crossing between the two name universes
- **WHEN** every name in `H2H_ROUNDS` is resolved **THEN** none is left over
- **WHEN** `Lillo` / `Lucen` / `Rubén` are resolved
- **THEN** `Jorge` / `Lucena` / `Ruben`, and `Lillo` reaches id `1372802`
- **WHEN** a name both sides already agree on is resolved **THEN** itself
- **WHEN** an unknown name is resolved **THEN** `None`, never a guess
- *Verifies:* `test_every_h2h_name_resolves_to_a_league_member`,
  `test_the_three_known_spellings_map_across`,
  `test_a_name_both_universes_agree_on_needs_no_alias`,
  `test_an_unknown_name_resolves_to_nothing_rather_than_guessing`,
  `test_the_member_id_is_reachable_from_a_reglamento_name`

### Requirement: The H2H champion is proclaimed only when there is one

`h2h.champion` SHALL return the top `Standing` of a finished Liga H2H, and
`None` in the two cases where naming one would be a claim the data does not
support:

- **The season is unfinished.** Art. 3.5 proclaims a champion of a completed
  league. A leader in March is not a winner, and an entry written then reads as
  settled while being wrong for months.
- **The top row carries `tie_unresolved`.** `standings` already refuses to
  break a tie art. 3.4 cannot break here, since its third criterion is not in
  this spreadsheet. Taking the first of those rows would convert an honest
  marker into a coin toss presented as a title.

`SPECIAL_TOURNAMENTS` SHALL carry a `liga-h2h` slot so the palmarés can show a
graphic once one exists; until then it renders no image, exactly as it does for
seasons predating the cups.

The competitions page SHALL show the champion when there is one and nothing
when there is not.

#### Scenario: champion, and the two ways there is not one
- **WHEN** the calendar still has an unplayed duel **THEN** `None`
- **WHEN** the season is complete **THEN** the top of the table, `position` 1
- **WHEN** the top two are flagged `tie_unresolved` **THEN** `None`
- **WHEN** a champion is found **THEN** `h2h_member_id` crosses their
  reglamento name to a Biwenger manager id
- *Verifies:* `test_there_is_no_champion_until_the_season_is_over`,
  `test_the_champion_is_the_top_of_a_finished_table`,
  `test_an_unresolved_tie_at_the_top_yields_no_champion`,
  `test_the_champion_is_reachable_as_a_biwenger_manager`,
  `test_the_page_shows_no_champion_mid_season`

### Requirement: The site installs as an app

The site SHALL be installable on Android and iPhone home screens: every page
SHALL link a web app manifest (name, standalone display, start URL and scope
`/`, 192 px, 512 px and maskable icons that are all served) and register a
service worker served from the root, never cached. The worker SHALL only add an
offline page for navigations; it SHALL NOT cache anything else, so a deploy is
visible on the next load.

#### Scenario: manifest, worker and offline page
- **WHEN** `/manifest.webmanifest` is requested **THEN** it is
  `application/manifest+json` with every install field, and each icon resolves
- **WHEN** `/sw.js` is requested **THEN** it is JavaScript from the root with
  `Cache-Control: no-cache` and a `fetch` handler
- **WHEN** the worker installs **THEN** the offline page it precaches exists and
  runs no script
- **WHEN** any page renders **THEN** it links the manifest and registers the
  worker
- *Verifies:* `test_the_manifest_declares_an_installable_app`,
  `test_the_service_worker_is_served_from_the_root_and_never_cached`,
  `test_the_offline_page_the_worker_falls_back_to_exists_and_runs_no_script`,
  `test_pages_link_the_manifest_and_register_the_worker`

### Requirement: League text reaches the page as text

Titles, authors, dates and team names are written by league members. Markup built in
the browser SHALL pass each of them through the one `escapeHtml` defined in `base.html`
before it reaches `innerHTML`. The only such markup is the message card of the search
results, built by `messageCard` in `base.html`; a page SHALL NOT interpolate a league
value into a template of its own. A message's body is the exception: it SHALL arrive
already cleaned on the server by `safe_html` (bleach, a fixed tag list), and is inserted
as that cleaned HTML. The Tabla de Justicia SHALL be rendered on the server, where
Jinja escapes it, and only re-sorted in the browser, so `/mercado` reads the same with
JavaScript off.

#### Scenario: client-side templates
- **WHEN** the search results of `/comunicados` and `/prensa` are built in the browser
- **THEN** every league value in them goes through `escapeHtml`, never bare
- **WHEN** `/mercado` is served **THEN** the justice table's rows are in the HTML, and
  the page builds no markup in the browser
- *Verifies:* `test_web_app.py: test_league_values_reach_innerHTML_only_escaped`,
  `test_web_app.py: test_escape_html_is_defined_once_for_every_page`,
  `test_web_app.py: test_mercado_builds_no_markup_in_the_browser`,
  `test_web_app.py: test_mercado_success`

### Requirement: The site is not listed by search engines

The site is a private league's noticeboard reached by link. Every page SHALL carry
`<meta name="robots" content="noindex">`, and SHALL have exactly one `<h1>`, drawn from
the page title or from the page's own wording of it. The rulebook's
YouTube video SHALL load only when someone presses play, from `youtube-nocookie.com`.

#### Scenario: noindex
- **WHEN** a season page or the reglamento is served
- **THEN** it carries the `noindex` robots meta
- *Verifies:* `test_web_app.py: test_pages_ask_search_engines_not_to_index_them`

#### Scenario: one heading
- **WHEN** a season page or the reglamento is served
- **THEN** it has exactly one `<h1>`
- *Verifies:* `test_web_app.py: test_every_page_has_exactly_one_h1`

#### Scenario: video on demand
- **WHEN** the reglamento is served
- **THEN** it has no `<iframe>`, only the play button that builds one on `youtube-nocookie.com`
- *Verifies:* `test_web_app.py: test_reglamento_loads_youtube_only_on_demand`

### Requirement: The rulebook is one page of chapters that open in place

`/reglamento` SHALL render the five chapters and their forty articles in one
response, drawn with the components and tokens of the rest of the site, with
no style block of its own. Each chapter SHALL be a heading that holds the
button which opens it (`aria-expanded`), followed by its content. The first
chapter is open from the server; the others carry `hidden="until-found"`, so
the browser's find-in-page still reaches their text. Every chapter
(`#cap-N`), article (`#art-N-M`) and closing section (`#web-help`,
`#veredicto`) SHALL keep its anchor, because other pages link to them.

#### Scenario: chapters
- **WHEN** the reglamento is served **THEN** each of the five chapters has an
  `<h2>` with its button, the first expanded and the other four collapsed and
  hidden until found
- *Verifies:* `test_web_app.py: test_reglamento_chapters_open_from_a_button_in_their_heading`,
  `test_web_app.py: test_reglamento_renders_every_chapter`

#### Scenario: anchors
- **WHEN** the reglamento is served **THEN** the forty articles, the five
  chapters and the two closing sections carry their ids, and the index links
  every chapter
- *Verifies:* `test_web_app.py: test_reglamento_keeps_the_anchors_other_pages_link_to`

#### Scenario: site components
- **WHEN** the reglamento is served **THEN** its `<main>` has the site's page
  title and search field, no `<style>` and no palette colour class
- *Verifies:* `test_web_app.py: test_reglamento_draws_itself_with_the_site_components`

### Requirement: Clausulazo cascades get a table of their own on /mercado

`/mercado` SHALL show the season's clausulazo cascades in a "Clausulazo
Burst" table, newest first. A cascade is a day, from 06:00 to 05:59 the next
morning in Madrid, with 5 or more valid clausulazos that involve every team in
the season's valid clausulazos or all but two. A season's cascades SHALL be
built from that season's clausulazos alone. Each row SHALL
give the day and the hours of the first and last clausulazo, how many there
were, how many teams were involved, how many were responses (made by a team
that had lost one that day in the same minute or before), who started it
(the first buyer, with the player and the team he came from; every buyer of
the first minute when its clausulazos were stored without their board second
and place, which alone order a minute), who paid the most in total and who lost the
most clausulazos. Opening a row SHALL show every clausulazo of the day in
order, with its time, player, seller, buyer and price. Times SHALL be each
clausulazo's own (`instante`) when stored, else its board entry's minute, and
the start of the burst SHALL be its first clausulazo's. Clausulazos of the
burst's last five minutes SHALL show the second, because a burst crowds the
minutes before it closes and the minute alone does not tell who came first. A cancelled clausulazo
SHALL count for nothing. A season without a cascade SHALL show no table.

Six days in two seasons were cascades, from 6 to 34 clausulazos, most of them
responses, usually the day before clauses freeze 24 hours ahead of a round. The
managers asked to see them, who started each and who paid the most; the flat
list on the page buries them among the season's other clausulazos. The day ends
at six in the morning because the nights run late: a midnight cut split
16/02/26 into two.

#### Scenario: what is a cascade
- **WHEN** five clausulazos fall on one day and involve every team but two
  **THEN** that day is a cascade
- **WHEN** five fall on one day among few teams **THEN** it is not
- **WHEN** clausulazos fall at 23:50 and at 00:05 **THEN** they are the same day;
  one at 06:00 starts the next
- **WHEN** two seasons are shown **THEN** each lists only the cascades of its own
  clausulazos
- *Verifies:* `test_a_cascade_is_five_clausulazos_in_a_day_involving_all_but_two`,
  `test_five_clausulazos_among_few_managers_are_not_a_cascade`,
  `test_a_cascade_day_runs_from_six_in_the_morning_to_six_the_next`,
  `test_a_season_s_cascades_come_from_its_own_clausulazos_only`

#### Scenario: what a row says
- **WHEN** a team that lost a clausulazo that day, in the same minute or before,
  makes one **THEN** it counts as a response
- **WHEN** two clausulazos share the day's first minute **THEN** both buyers are
  named as having started it
- **WHEN** a cascade is shown **THEN** its row names the first buyers with the
  player and the team he came from, the team that paid most, and the team that
  lost most
- **WHEN** the admin cancelled one of the night's clausulazos **THEN** it is in
  neither the counts nor the baile
- **WHEN** they carry their board second and place **THEN** those order them,
  the first is the one starter, and a clausulazo made before its buyer was hit
  is no response
- *Verifies:* `test_responses_are_clausulazos_by_a_team_already_hit_that_day`,
  `test_with_the_board_order_stored_one_team_started_it`,
  `test_who_started_paid_most_and_was_hit_most`,
  `test_a_cancelled_clausulazo_is_left_out_of_a_cascade`

#### Scenario: on the page
- **WHEN** the season has cascades **THEN** `/mercado` lists them newest first,
  and each row opens its clausulazos in order with time, player, seller, buyer
  and price
- **WHEN** it has none **THEN** no cascade table is shown
- **WHEN** `/mercado` renders **THEN** the Tabla de Justicia comes first, the
  cascades second and the clausulazo history third, and the jump index at the
  top lists them in that order
- **WHEN** clausulazos folded into one board entry carry their own seconds
  **THEN** each reads its own time, the burst starts at the first one's minute,
  and those of its last five minutes (20:55 to 20:59) read HH:MM:SS (20:55:42);
  the rest, and any
  stored without its own second, read HH:MM
- *Verifies:* `test_mercado_shows_the_cascades_newest_first_with_their_baile`,
  `test_the_baile_runs_on_own_seconds_and_shows_them_in_its_last_five_minutes`,
  `test_a_folded_burst_starts_at_its_first_clausulazos_own_minute`,
  `test_mercado_without_a_cascade_shows_no_table`,
  `test_mercado_puts_the_justice_table_first_then_the_cascades_then_the_history`

#### Scenario: the history's order inside one minute
- **WHEN** two clausulazos share a minute and carry their board second and place
  **THEN** the history lists them by those, newest first, as the baile does
- *Verifies:* `test_the_history_lists_one_minute_in_board_order_newest_first`
