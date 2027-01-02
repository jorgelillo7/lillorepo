# Capability: label-ocr

Reading a bottle's label from a photograph: the photo the contributor takes
becomes a prefilled form, and stays as the proof behind the numbers.

- **Source:** `packages/be_water/web/static/label/` (the reader, in the browser),
  `packages/be_water/web/label_reading.py`,
  `packages/be_water/web/routes/add.py` (`add_water_photo`, `add_water_origin`)
- **Verified by:** `packages/be_water/web/tests/test_label_reading.py`,
  `packages/be_water/web/tests/test_routes.py`, and
  `packages/be_water/web/tests/label.test.mjs` for the browser's side

---

### Requirement: Labels are read in the visitor's browser

The text SHALL be found and read by models that run in the contributor's own
browser, in a Web Worker. No photo or text SHALL be sent to any outside
service, and reading a label SHALL cost the project nothing beyond the one
download of the reader's files.

Each of those files SHALL carry a hash the browser checks, and the security
policy SHALL let the page connect only to the folder that holds them.

Without JavaScript, or when the reader cannot run, the photos SHALL still be
sent and the form filled by hand.

#### Scenario: nothing was read
- **WHEN** the photo arrives with no reading, or with a malformed one **THEN**
  both photos are kept and the form opens to be filled by hand
- *Verifies:* `test_a_photo_nothing_was_read_on_is_kept`

### Requirement: A reading is a proposal, and it is never trusted

`fields_of` SHALL accept only a JSON reading under its size limit, and from it
only known mineral fields whose value is a number between 0 and
`MAX_MINERAL_VALUE`. Anything else SHALL be left out without an error: the
reading comes from a browser, so from anybody. No text SHALL take more than a
moment to go through, since the site serves one request at a time.

#### Scenario: malformed readings and impossible values
- **WHEN** the reading is not JSON, not an object or too long **THEN** no field
  comes out
- **WHEN** a value is text, negative, not finite or out of range, or the
  mineral is unknown **THEN** it is left out and the rest stays
- *Verifies:* `test_a_reading_that_is_not_one_gives_nothing`,
  `test_minerals_keep_their_value_and_their_doubt`,
  `test_an_impossible_mineral_is_left_out`,
  `test_an_unknown_mineral_is_left_out`,
  `test_half_a_character_is_dropped`,
  `test_a_hostile_text_does_not_hold_the_site`

### Requirement: What is in doubt says so

The browser SHALL read the table more than once and mark as doubtful a value
the readings do not agree on, or one that looks like a lost decimal comma.
Everything taken from the running text SHALL be doubtful always. The review
form SHALL show each doubtful field in the warning colour and with the word
"Revísalo".

The contributor has the bottle in hand: pointing at the three values worth
checking is what makes a reader that errs now and then useful.

#### Scenario: sure and doubtful
- **WHEN** a mineral is sure and another is not **THEN** only the second is marked
- **WHEN** a province is found in the text **THEN** it is marked
- *Verifies:* `test_what_the_browser_read_prefills_the_form`,
  `test_only_the_doubtful_values_are_marked`

### Requirement: The rest of the label is looked for in its text

From the lines of text, `fields_of` SHALL propose the spring, the province and
its community, the date of the analysis, the sanitary registry number, the
bottler and whether it says it has gas; and, when the text names a water of the
recognised list, that water's name. What is not found SHALL be absent, never
guessed.

The province SHALL be the one that follows the spring: another one on the label
is usually the bottler's address. A date SHALL be taken only beside the
analysis or its laboratory, never the best-before date or the batch. "Sin gas"
SHALL NOT be recorded as an answer.

#### Scenario: origin, date, registry
- **WHEN** the text names the spring, its province and a laboratory with a date
  **THEN** all of them are proposed
- **WHEN** the bottler is in another province **THEN** the spring's stands
- **WHEN** a year belongs to the best-before date or to a trademark **THEN** it
  is not taken
- *Verifies:* `test_the_text_gives_the_identity_and_all_of_it_is_in_doubt`,
  `test_the_province_is_the_spring_s_and_not_the_bottler_s`,
  `test_only_the_date_of_the_analysis_is_taken`,
  `test_a_registry_number_broken_by_spaces_is_put_together`,
  `test_gas_is_said_and_never_denied`,
  `test_ocr_prefill_completes_provenance_from_aesan`

### Requirement: The composition shot is kept as proof, the pretty shot is optional

The uploaded composition photo SHALL be processed and stored as the label
photo, as it was taken. The display photo SHALL be the optional front shot, or
the composition shot when there is none; and, when the contributor keeps the box
ticked, the bottle the browser cut out of it and stood on white.

The contributor SHALL see the cut-out before sending it. It is offered to
everyone, as it costs nothing.

#### Scenario: one photo, two, and the cut-out
- **WHEN** only the composition photo is uploaded **THEN** it is both proof and
  display
- **WHEN** a front shot is uploaded too **THEN** it becomes the display photo
- **WHEN** a cut-out comes with them **THEN** it is the display photo, and the
  proof does not change
- **WHEN** what comes as a cut-out is not one **THEN** it is not used
- *Verifies:* `test_the_front_shot_or_the_cut_out_bottle_is_the_display_photo`,
  `test_a_cut_out_that_is_not_ours_is_not_used`

### Requirement: Both photographed faces are read, and only one carries the ✓

When an optional front photo is uploaded its text SHALL be read too. It is a
second face of the same bottle: the composition
shot frames the mineral table, while spring, municipality and province usually
live elsewhere. Reading one face is how a ficha reached `verified` with no
origin at all.

`merge_label_reads` SHALL let the **composition** shot win every field it
declares, the second face filling only gaps. A gap is `None` or `""` — the
reader returns both for a field it could not find. `False` SHALL NOT be a gap:
`sparkling: False` is an answer, and treating it as missing would let the other
face turn a still water sparkling.

`ocr_fields` — which become `verified_fields` — SHALL be taken from the
composition read **before** the merge. That photo is what is stored as
`label_photo_url`, so a ✓ earned by a value only the other face declared would
point at a photograph that does not show it. Such a value still prefills the
form; it simply arrives unverified.

A failure of the second read SHALL be ignored: it is a bonus.

#### Scenario: two faces, one prefill
- **WHEN** the composition read has no spring or province and the front read
  has both **THEN** the merged prefill carries them
- **WHEN** both declare `tds` **THEN** the composition value wins
- **WHEN** the composition read says `sparkling: False` **THEN** it stands
- **WHEN** only the front read declares a mineral **THEN** it prefills the form
  but is absent from `ocr_fields`
- **WHEN** no front photo was uploaded **THEN** nothing changes
- *Verifies:* `test_the_second_face_fills_gaps_the_first_left`,
  `test_the_composition_shot_wins_every_field_it_declares`,
  `test_a_false_is_a_value_and_not_a_gap`,
  `test_an_empty_string_is_a_gap`,
  `test_no_second_face_changes_nothing`,
  `test_the_front_shot_is_read_too_and_only_fills_gaps`,
  `test_the_tick_belongs_to_the_photo_that_is_stored_as_proof`

### Requirement: A third face is offered only when the origin is still missing

When the read leaves `spring` or `province` empty, the review form SHALL offer
one more upload for the face that carries the origin — typically the small
print beside the bottler's address. It SHALL NOT appear otherwise: 2 fichas in
51 need it, and the form must not get heavier for the other 49.

That photo SHALL be read in the browser and **never sent**: `POST /anadir/origen`
takes only its text. It never becomes `label_photo_url`: the composition shot stays
the verification proof, and `ocr_fields` is carried through untouched, so
nothing this face declares can earn a ✓.

The posted form state SHALL win over the new read — the contributor may have
corrected the reader before reaching for another photo — and SHALL survive the
round trip whole, including the temporary photo keys and typed minerals.

A failed read SHALL return the form with its state intact and say the origin
can be typed by hand.

#### Scenario: the face that answers the question the first two did not
- **WHEN** the read has no spring or province **THEN** the upload is offered
- **WHEN** it found both **THEN** it is not
- **WHEN** the origin face is read **THEN** the gaps fill, typed values stand,
  and `ocr_fields` is unchanged
- **WHEN** nothing is found in it **THEN** the form keeps its state
- *Verifies:* `test_the_origin_upload_appears_only_when_the_origin_is_missing`,
  `test_the_origin_photo_fills_the_gaps_and_keeps_what_was_typed`,
  `test_an_origin_nothing_was_read_on_keeps_the_form`,
  `test_the_origin_readings_are_rate_limited`
