# Capability: add-water

The public add-a-water flow: a contributor photographs a bottle, reviews what
was read off the label, and saves. This capability owns **who may save, what
lands in the doc, and what happens when the water is already in the
catalogue** — the reading of the label is `label-ocr`, the per-field sourcing
and the dated series are `provenance`.

- **Source:** `packages/be_water/web/submission.py`,
  `packages/be_water/web/routes/add.py`, `packages/be_water/web/notifications.py`
- **Verified by:** `packages/be_water/web/tests/test_submission.py`,
  `packages/be_water/web/tests/test_notifications.py`,
  `packages/be_water/web/tests/test_routes.py`

---

### Requirement: Only a signed-in, unblocked contributor may save

`/anadir` SHALL redirect a visitor with no nickname, and SHALL refuse to write
anything for a blocked one.

#### Scenario: the gate
- **WHEN** a visitor with no session opens the form **THEN** they are redirected
- **WHEN** a blocked nickname posts a water **THEN** nothing is saved
- *Verifies:* `test_add_water_requires_login`,
  `test_blocked_nickname_cannot_login_or_add`

### Requirement: The id comes from the name, folded to ASCII

`slugify` SHALL fold accents before slugging, so `Lanjarón` becomes `lanjaron`.

The fold has to happen first or the duplicate guard misses: slugging the
accented text directly yields `lanjar-n`, which matches no existing doc and
creates a second ficha for a water already in the catalogue.

#### Scenario: accented names
- **WHEN** the name carries accents **THEN** the id is their ASCII fold
- *Verifies:* `test_slugify_folds_accents`

### Requirement: A near-duplicate is asked about, never merged silently

Before creating a new water, the flow SHALL look for a similar name by token
subset (`similar_water`) and re-render the form with the candidate for the
contributor to confirm. An **exact** name whose declared spring shares no token
with the stored one (`springs_differ`) SHALL also be asked about rather than
merged.

Two waters can share a commercial name and be different products — the Font
Vella case, Sacalm versus Sigüenza. Merging them silently destroys one
composition; refusing outright blocks a legitimate second source. Only the
contributor holding the bottle can tell, so they are asked.

When they answer "it is a new water", the id SHALL be disambiguated with the
spring tokens the name does not already carry (`disambiguated_id`).

#### Scenario: fuzzy match, differing spring, and the split
- **WHEN** a submitted name is a token subset of a catalogue name **THEN** the
  candidate comes back for confirmation
- **WHEN** the springs share no token **THEN** the same, even on an exact name
- **WHEN** the contributor forces a new water **THEN** the id gains the spring
  tokens
- *Verifies:* `test_similar_water_matches_on_token_subset`,
  `test_springs_differ_only_for_genuinely_different_sources`,
  `test_disambiguated_id_appends_new_spring_tokens_only`,
  `test_the_disambiguated_id_follows_the_spring_s_own_order`

### Requirement: Free text is capped, minerals are parsed and range-guarded

Text fields SHALL be trimmed and capped at `MAX_FIELD_LEN` (80). Mineral inputs
SHALL accept a decimal comma, ignore unparseable values, and keep only
`0 ≤ value ≤ MAX_MINERAL_VALUE` (100 000 mg/L). `brand` SHALL default to the
name when not given.

The cap is a public-form guard, not a domain rule — nobody's manantial needs 80
characters. The mineral ceiling is the point past which the reading is not
water, so it is a typo rather than a measurement.

#### Scenario: caps, commas and nonsense
- **WHEN** a value is `"1,5"` **THEN** it is stored as `1.5`
- **WHEN** a value is not a number, or out of range **THEN** it is dropped
- **WHEN** no brand is given **THEN** the brand is the name
- *Verifies:* `test_parse_minerals_normalises_comma_and_guards_range`,
  `test_build_water_defaults_brand_to_name`

### Requirement: Merging into an existing doc lets the form win, and loses nothing

When a submission targets an existing unverified water, the reviewed form
SHALL take precedence field by field, while everything the form cannot carry
survives from the stored doc: minerals merge, photos, spring, place, brand, retailer,
mentions, the mark of a photo still waiting in `uploads/` and `verified_fields` are kept when the form leaves them empty. A
confirmed fuzzy match SHALL keep the stored canonical display name.

Attribution SHALL follow the contributor who did the work: a **seeded** water
is adopted by whoever first backs it with a label, while a water contributed by
a real user keeps its original author and date.

The form is a partial view of a water — it has no field for mentions and may
legitimately leave the spring blank. Treating it as the whole truth would
delete data on every edit.

#### Scenario: precedence, survival and attribution
- **WHEN** the form fills some fields and leaves others empty **THEN** the
  filled ones win and the rest survive from the doc
- **WHEN** the existing water was seeded **THEN** the contributor becomes its
  author
- **WHEN** it was contributed by a user **THEN** the original author stays
- **WHEN** the merge was a confirmed fuzzy match **THEN** the canonical name
  stays
- *Verifies:* `test_apply_existing_form_wins_but_preserves_uncarried_fields`,
  `test_apply_existing_keeps_the_retailer_and_a_photo_still_waiting`,
  `test_apply_existing_adopts_seed_water_for_the_new_contributor`,
  `test_apply_existing_merge_into_keeps_canonical_name`,
  `test_merge_keeps_original_author_for_user_waters`

### Requirement: A verified water cannot be overwritten — but accepts its own past

A submission targeting a **verified** water SHALL be refused with an
explanation, except when the submitted analysis predates the one on file, which
SHALL be accepted into the history.

A verified water is bottle-checked and data-frozen against the catalog sync, so
nothing may quietly replace its numbers. But the guard once ran before the
submitted date was parsed and refused everything — blocking the one case the
history exists for, photographing an older label of a water already verified,
with a message that said "cannot be overwritten" while the submission was not
going to overwrite anything.

#### Scenario: refusal, and the accepted past
- **WHEN** a current-or-newer submission targets a verified water **THEN** it is
  refused with the explanation
- **WHEN** the submission is an older analysis **THEN** it is saved to the
  history
- *Verifies:* `test_add_water_refuses_verified_duplicates`,
  `test_a_verified_water_still_accepts_an_older_analysis`

### Requirement: A label photo backing every declared mineral promotes to verified

On save, mineral fields the OCR read off the label and a human reviewed SHALL
become `verified_fields`. When a label photo is stored **and** every declared
mineral is verified, the water SHALL become `verified`. A single hand-typed
mineral the label does not declare SHALL keep it unverified.

Verification means "these numbers are on a photograph anyone can check". One
typed value with no proof breaks that claim for the whole ficha, so the
promotion is all-or-nothing.

#### Scenario: full coverage, and one extra value
- **WHEN** the label declares every mineral and the photo is stored **THEN** the
  water is verified
- **WHEN** an extra mineral is typed by hand **THEN** it is not
- **WHEN** OCR fields are submitted **THEN** they land in `verified_fields`
- *Verifies:* `test_full_label_coverage_auto_promotes_to_verified`,
  `test_hand_typed_extra_mineral_blocks_auto_promotion`,
  `test_verified_fields_only_keeps_declared_minerals`,
  `test_add_marks_ocr_fields_as_verified`

### Requirement: An older label is confirmed, never silently applied

When the submitted analysis is older than the stored one — or undated against a
dated one — the flow SHALL warn and require an explicit confirmation before
saving, and SHALL snapshot the current values so the change is reversible.

The submission is never blocked: the contributor is holding the bottle and may
well be right. What must not happen is losing a newer measurement to a click.

#### Scenario: older, undated, and newer
- **WHEN** the submitted analysis is older, or undated against a dated ficha
- **THEN** a confirmation is required
- **WHEN** it is newer **THEN** it saves straight through, still snapshotted
- *Verifies:* `test_older_or_undated_analysis_warns_newer_one_does_not`,
  `test_no_warning_when_there_is_nothing_to_protect`,
  `test_an_undated_label_over_a_dated_one_still_needs_confirming`,
  `test_a_newer_label_saves_straight_through_but_still_snapshots`

### Requirement: Saving promotes both photos out of the upload prefix

On save, the display photo and the label photo SHALL be moved from `uploads/`
to their permanent paths and stored on the doc. A promotion that fails SHALL
flag the water rather than leave the photo where it is.

`uploads/` is swept by a lifecycle rule, so a ficha whose photo was never
promoted works for weeks and then shows nothing. The flag is what the admin
page reads.

#### Scenario: promotion on save
- **WHEN** a submission carries both temporary photos **THEN** both are promoted
  and their permanent URLs stored
- *Verifies:* `test_add_with_photo_tmp_promotes_both_and_stores_urls`,
  `test_add_water_saves_and_redirects`

#### Scenario: the same form sent twice
- **WHEN** a save is sent again (a double tap, or Back and save) and its uploads were
  already promoted **THEN** the ficha and its analysis keep the photos of the first save
- **WHEN** the first save had failed after moving them **THEN** the second finds them
  under their permanent name
- *Verifies:* `test_the_same_form_sent_twice_keeps_the_photos_of_the_first`,
  `test_a_save_that_failed_after_moving_its_photo_finds_it_when_sent_again`

### Requirement: A submission may only carry photo names the upload step made

`photo_tmp` and `label_tmp` SHALL each be empty or exactly a name the upload step
produced (`uploads/<32 hex>.jpg`, or `uploads/<32 hex>-label.jpg`). Any other
value SHALL answer 400 before anything is copied, deleted or saved, and the form
SHALL never echo such a value back. A `merge_into` SHALL be an id (what `slugify`
returns for itself), and a name whose id is empty SHALL answer 400 before any
read.

The save moves each temporary photo and then removes it, so the name decides which
stored object is touched; the form is the only place a client can influence it.
The name is built and checked by the same code (`photos.upload_name`,
`photos.is_upload_name`), so the two cannot drift apart.

#### Scenario: names, merge targets and empty ids
- **WHEN** a name points outside `uploads/`, uses `..`, an encoded slash, a leading
  slash, a URL, another extension, or another water's permanent photo
  **THEN** 400 and nothing is promoted, deleted or saved
- **WHEN** both are empty **THEN** the water saves without photos
- **WHEN** the photo flow mints its names **THEN** both pass the check
- **WHEN** the origin form is rendered with a foreign name **THEN** it is not echoed
- **WHEN** `merge_into` is not an id, or the name slugs to nothing **THEN** 400 and no read
- *Verifies:* `test_a_photo_name_the_upload_step_did_not_make_is_refused`,
  `test_a_submission_without_photos_is_still_accepted`,
  `test_the_names_the_photo_flow_mints_are_names_the_save_accepts`,
  `test_a_foreign_photo_name_is_never_echoed_back_into_the_form`,
  `test_a_merge_target_must_be_an_id`,
  `test_a_name_that_slugs_to_nothing_is_refused_before_any_read`

### Requirement: The country decides whether Spanish geography applies

`Water.country` SHALL be written on save from a closed vocabulary
(`geo.COUNTRIES`), defaulting to `ES` — for a form that says nothing, and for
an unrecognised code. The form is public, and `country` now switches the
geography rules, so a junk value must not switch them off silently.

For a non-`ES` water, `resolve_place` SHALL keep the region as typed and leave
`community` **empty**. It SHALL NOT derive a community and SHALL NOT apply the
province/community shift repair: both are Spanish-geography rules, and running
them on a Portuguese bottle is what stored `province='portugal',
community='portugal'` — the country asserted twice, as two things it is not.

The shift repair SHALL continue to work unchanged for `ES`.

#### Scenario: a foreign water keeps its region and gains no community
- **WHEN** `Fafe` / `PT` is submitted **THEN** province is `Fafe`, community `''`
- **WHEN** `Braga` / `Portugal` / `PT` is submitted **THEN** the fields are not
  shifted
- **WHEN** `Talarrubias` / `Badajoz` / `ES` is submitted **THEN** the shift is
  still repaired to `Badajoz` / `Extremadura`
- **WHEN** the form carries no country, or `ZZ` **THEN** `ES`
- *Verifies:* `test_a_foreign_water_keeps_its_region_and_gets_no_community`,
  `test_a_foreign_water_never_shifts_its_fields`,
  `test_the_field_shift_repair_still_works_for_spain`,
  `test_country_defaults_to_spain_when_the_form_says_nothing`,
  `test_an_unknown_country_code_falls_back_to_spain`

### Requirement: A foreign water is absent from Spanish-geography surfaces

Surfaces built on provinces and communities SHALL skip non-`ES` waters rather
than let them fall out silently:

- The **sitemap** SHALL list `?lugar=` pages only for Spanish waters' places.
- The **Cartógrafo** badge SHALL count Spanish provinces only; a foreign
  region is not a province and must not earn it.
- A **Trotamundos** badge SHALL be earned by adding a water bottled outside
  Spain.

The **ficha** SHALL still render an origin for a foreign water — region and
country name — and `country_name` SHALL fall back to the raw code, never blank.

#### Scenario: foreign waters in and out of the Spanish surfaces
- **WHEN** the catalog holds a Spanish and a Portuguese water
- **THEN** the sitemap carries the Spanish place and not the Portuguese region,
  while both fichas stay indexed
- **WHEN** a contributor has five Spanish provinces and one foreign region
- **THEN** the province count is 5 and Cartógrafo is not awarded, but Trotamundos is
- *Verifies:* `test_the_sitemap_lists_only_places_the_spanish_geography_covers`,
  `test_cartographer_does_not_count_a_foreign_locality_as_a_province`,
  `test_a_foreign_water_earns_the_globetrotter_badge`,
  `test_an_unknown_country_code_still_renders_something`

### Requirement: Other countries' registries recognise foreign waters

`eu_snapshot.EU_WATERS` SHALL hold every other EU and EEA country's table of the
Commission's list of recognised natural mineral waters (not the third-country
tables), each entry with the recognising country's code and the place as
printed, regenerated by `refresh_aesan_snapshot.py` beside Spain's snapshot.
Spain's coverage figures SHALL keep counting Spain's table only.

- A **name Spain's registry does not know** SHALL fill country, spring and
  region from another country's, gaps only, and only when every match is one
  country's and the form has not chosen a different country or a Spanish
  province; the notice SHALL name the list and the country.
- A **foreign ficha** whose name or brand its own country lists SHALL say so
  ("reconocida por Francia, en la lista de la UE").
- Such a water SHALL not count as off the registry for the community stats.
- The **home** SHALL offer a "De fuera" filter while the catalog holds a
  foreign water, and only then.

The foreign tables wrap downwards with no common end mark, so their parser
takes a line with all three cells filled as a row and any other line as its
continuation; a table of a country it has no code for stops the refresh.

#### Scenario: reading the foreign tables
- **WHEN** a country's cell wraps onto the next lines, Spain's and a
  third-country table share the pages, and a German source has no trade name
- **THEN** the wrapped cells join their row, only the member state's rows are
  kept, the nameless source is left out, and an unknown country stops the run
- *Verifies:* `test_foreign_tables_wrap_downwards_and_keep_their_place_as_printed`,
  `test_a_source_without_a_trade_name_is_left_out`,
  `test_an_unknown_country_table_stops_the_refresh`

#### Scenario: a foreign water on the site
- **WHEN** a label reads «Evian», listed only by France **THEN** country,
  spring and region are filled and the notice names France; «Luso», listed by
  two countries, fills nothing; a form already set to Spain with a province
  is left alone
- **WHEN** the ficha of a French water France lists is shown **THEN** it says
  "reconocida por Francia, en la lista de la UE"
- **WHEN** the catalog holds a foreign water **THEN** the home offers "De
  fuera"; without one it does not
- *Verifies:* `test_foreign_matches_by_name_and_by_country`,
  `test_an_eu_registry_name_fills_country_spring_and_region`,
  `test_a_foreign_ficha_says_its_country_recognises_it`,
  `test_the_home_offers_foreign_waters_only_when_there_are_some`

### Requirement: The label's own identity keys are kept

`Water` SHALL carry `registry_id` (Spain's sanitary registry number, as the
label prints it) and `bottler` (the company that fills the bottle), both
defaulting to `""` so every existing ficha reads unchanged. The reader SHALL
be asked for both, and the admin form SHALL edit them.

They are the two things on the label that identify a water unambiguously, and
neither had a field. Identity is otherwise matched by `aesan.registry_matches`
— fuzzy token overlap on a commercial name — which cannot separate two springs
of one brand and misses every white label, since those register under the
producer. The bottler is the only thing that reveals two supermarket
own-brands are the same water from the same spring.

`normalize_registry_id` SHALL accept the number with or without its `RGSEAA`
prefix, uppercase and strip it, and return `""` for anything that is not one.
A malformed value is worse than none: it looks like an official key and would
be trusted as one, and the reader will sometimes answer this field with prose.

The suffix SHALL NOT be used to derive the province. It appears to encode it on
the one bottle where it is legible, and one bottle is not evidence.

#### Scenario: read, normalised, shown
- **WHEN** the label reads `RGSEAA 27.02231/BA` **THEN** `27.02231/BA` is stored
- **WHEN** the field holds `"no consta"`, `"RGSEAA"` or `"12345"` **THEN** `""`
- **WHEN** a ficha carries either **THEN** the ficha renders them
- **WHEN** an older document has neither **THEN** both read `""`
- *Verifies:* `test_a_registry_number_is_kept_uppercase_and_trimmed`,
  `test_text_that_is_not_a_registry_number_is_dropped`,
  `test_the_registry_prefix_is_accepted_and_stripped`,
  `test_a_water_carries_its_registry_number_and_bottler`,
  `test_both_default_to_empty_for_every_existing_ficha`,
  `test_the_ficha_shows_the_registry_number_and_bottler`

### Requirement: Every save tells the be_water chat what changed, and who changed it

A successful save SHALL send one Telegram message to the be_water chat, naming
the water and the contributor's nickname, with a link to the ficha:
🆕 for a new water, ♻️ for an existing one whose current composition changed,
📚 for an older dated analysis that joined the history. A new or updated water
SHALL also say how many minerals were saved and how many were read off the
label. User text SHALL be HTML-escaped. Without a configured bot and chat
nothing SHALL be sent, and a failed delivery SHALL be logged, never raised.

The catalog now grows from contributors' photos, not from the seed dataset,
so the save is the event worth hearing about. The message is best-effort
because the save has already happened: a Telegram outage must not turn a
stored water into a 500. The escaping matters because Telegram rejects the
whole message over one unescaped `<` or `&` in a water's name.

#### Scenario: new, updated, history
- **WHEN** a new water is saved **THEN** a 🆕 notice names it, its author, the
  mineral count and how many came from the label, and links the ficha
- **WHEN** an existing water's composition is replaced **THEN** the notice is ♻️
- **WHEN** an older dated label joins the history **THEN** the notice is 📚 and
  names that analysis date
- *Verifies:* `test_saving_a_new_water_sends_a_notice`,
  `test_updating_an_existing_water_sends_an_update_notice`,
  `test_an_older_analysis_sends_a_history_notice`,
  `test_a_new_water_names_the_water_its_author_and_what_was_read`,
  `test_an_update_and_a_history_entry_say_which_they_are`

#### Scenario: escaped, optional, never fatal
- **WHEN** a name contains `<` or `&` **THEN** it reaches Telegram escaped
- **WHEN** no bot or chat is configured **THEN** nothing is sent
- **WHEN** delivery fails **THEN** it is logged and the save stands
- *Verifies:* `test_user_text_cannot_break_the_html_the_message_is_sent_as`,
  `test_nothing_is_sent_without_a_configured_chat`,
  `test_a_failed_delivery_is_logged_not_raised`
