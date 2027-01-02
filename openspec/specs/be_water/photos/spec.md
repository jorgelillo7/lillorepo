# Capability: photos

Photo handling for water entries: the pipeline (process, watermark, upload) and the audit engine that diagnoses and repairs the catalog's shots.

- **Source:** `packages/be_water/web/photos.py`, `photo_audit.py`
- **Verified by:** `packages/be_water/web/tests/test_photo_audit.py`, `packages/be_water/web/tests/test_photos.py`

---

### Requirement: Studio-canvas detection

`looks_like_studio` SHALL recognise a processed studio image by its square
`_STUDIO_SIDE` dimensions and light canvas, rejecting wrong sizes and
dark-cornered images.

#### Scenario: shape and canvas checks
- **WHEN** the image is a square white canvas of the studio side
- **THEN** it is detected as studio
- **WHEN** the size is wrong, or the corners are dark
- **THEN** it is not
- *Verifies:* `test_looks_like_studio_true_for_square_white_canvas`,
  `test_looks_like_studio_false_for_wrong_size`

### Requirement: Catalog scan and verdict

`scan_catalog` SHALL classify each water with a photo (skipping photo-less
ones), marking `studio_ok` true/false, and `None` (undetermined) when the image
can't be read — never crashing. `suggest_verdict` SHALL map a status to `OK` or
`MAIN_NOT_STUDIO`.

#### Scenario: classification and resilience
- **WHEN** a studio and a raw photo (and a photo-less water) are scanned
- **THEN** the photo-less one is excluded; the studio is `OK`, the raw is
  `MAIN_NOT_STUDIO`
- **WHEN** a photo is unreadable
- **THEN** its `studio_ok` is `None`, no crash
- *Verifies:* `test_scan_catalog_flags_non_studio_main`,
  `test_scan_catalog_survives_unreadable_photo`

### Requirement: Repair operations

`set_main_photo` SHALL overwrite the main photo at its object path, with the
watermark when the new one is a cut-out on the white square.
`replace_label` SHALL store the processed raw at the `originals/` path.
`delete_water` SHALL remove both objects (main then `originals/`) before the doc.

#### Scenario: new main photo, replace, delete
- **WHEN** a main photo is replaced
- **THEN** the processed image overwrites the main object and the doc is saved
- **WHEN** replacing the label **THEN** it lands under `originals/`
- **WHEN** deleting **THEN** every object the water owns goes before the doc
  — the current pair and one pair per analysis, since a dated submission
  promotes its photos to `{water_id}__{date}.jpg`
- *Verifies:* `test_a_new_main_photo_overwrites_the_old_one`,
  `test_replace_label_targets_originals_path`,
  `test_delete_water_removes_every_object_it_owns_then_the_doc`

### Requirement: Image-processing pipeline

`process_image`, `studio_photo` and `_stamp_watermark` (`photos.py`) SHALL
normalise an uploaded shot and stamp the watermark on a cut-out bottle,
producing the bytes uploaded to storage. `studio_photo` SHALL answer `None` for
anything but the white `STUDIO_SIZE` square the browser makes: the caller then
keeps the photo as it was taken.

#### Scenario: real bytes through the pipeline
- **WHEN** a large photo is processed **THEN** it is downscaled within
  `MAX_SIDE` keeping its aspect ratio, re-encoded as RGB JPEG, and its EXIF is
  dropped; a small one keeps its size
- **WHEN** a cut-out on the white square arrives **THEN** it keeps the bottle and
  gets the watermark, bottom-right only
- **WHEN** it has another size or a dark corner **THEN** it is not a cut-out
- **WHEN** the upload is not an image, or is a JPEG cut off mid-upload
  **THEN** processing raises `NotAnImage` instead of producing bytes to store
- *Verifies:* `test_process_image_downscales_within_max_side_keeping_aspect`,
  `test_process_image_leaves_small_images_untouched_in_size`,
  `test_process_image_strips_exif`,
  `test_a_cut_out_bottle_on_white_gets_the_watermark`,
  `test_stamp_watermark_marks_bottom_right_only`,
  `test_a_photo_that_is_not_the_white_square_is_no_cut_out`,
  `test_process_image_refuses_bytes_that_are_not_an_image`,
  `test_a_truncated_jpeg_is_not_an_image_either`

### Requirement: Only the accepted formats are decoded

Uploads SHALL be opened only as JPEG, PNG or WebP, and refused as `NotAnImage`
before any pixel is decoded when they are anything else; an image whose header
declares more than `MAX_PIXELS` SHALL be refused unread, and a PNG, a WebP or a
progressive JPEG past its lower limit in `MAX_PIXELS_FULL_DECODE` too: only a
baseline JPEG decodes at a reduced scale, and a flat WebP of 28 KB can unpack
past the instance's memory. A phone's JPEG with a second image inside counts as
a JPEG. A cut-out
is opened only as a JPEG of the exact size, and dropped otherwise.

Pillow ships a decoder for dozens of formats and each is more code reading
untrusted bytes; the product only needs three, so the rest are never reached.

#### Scenario: formats and size
- **WHEN** a GIF, TIFF or BMP is uploaded **THEN** `NotAnImage`, with no decode attempted
- **WHEN** a JPEG, PNG or WebP is uploaded **THEN** it is processed as before
- **WHEN** the header declares too many pixels **THEN** `NotAnImage`
- *Verifies:* `test_a_format_the_product_does_not_accept_is_refused_before_decoding`,
  `test_the_accepted_formats_still_go_through`,
  `test_an_image_declaring_too_many_pixels_is_refused_unread`,
  `test_a_format_decoded_whole_has_a_lower_limit`,
  `test_a_phone_jpeg_with_a_second_image_inside_is_a_jpeg`

### Requirement: Only an upload is promoted

`promote_photo` SHALL accept as its source only a name `upload_name` can produce,
and as its destination only a permanent photo name (`<id>.jpg` or
`originals/<id>.jpg`, optionally dated); anything else SHALL raise `ValueError`
before any request is sent. The source is removed after the copy, so no caller
may name an arbitrary object.

#### Scenario: sources and destinations
- **WHEN** the source is not an upload name, or the destination is not a permanent name
  **THEN** `ValueError` and no request is sent
- **WHEN** both are valid **THEN** the object is copied, the temporary removed, and the permanent URL returned
- *Verifies:* `test_only_an_upload_can_be_promoted`,
  `test_a_promotion_cannot_land_outside_the_permanent_names`,
  `test_an_upload_is_promoted_to_a_permanent_name`,
  `test_upload_names_round_trip_through_the_check`

### Requirement: A file that is not a photo gets a sentence, not a 500

An undecodable file among the photos of the add form (the label shot, the
optional front shot) SHALL re-render the form with "Ese archivo no
parece una foto". Every photo SHALL be decoded before any is uploaded.

The picker asks for `image/*`, but nothing stops a PDF or a truncated file
reaching the route, and the app has no error page. Decoding all of them first
means a bad front shot does not leave the label shot orphaned under `uploads/`.

#### Scenario: label shot, front shot
- **WHEN** either is not an image **THEN** the form comes back with the
  sentence, and nothing is uploaded
- *Verifies:* `test_a_non_image_photo_gets_a_message_not_a_500`,
  `test_a_non_image_front_shot_gets_a_message_not_a_500`

### Requirement: A replaced photo replaces what visitors see

Every object the photo pipeline writes SHALL carry a `Cache-Control` of at most
five minutes, set as object metadata rather than as an upload request header.
A photo whose bytes are replaced at a path a ficha already points at SHALL be
given a URL the caches cannot already hold — a new object name, or the stored
URL suffixed with the new generation — when the ficha must show it immediately.

Motive: a public object defaults to an hour at the edge, and every path here is
overwritten in place — a new main photo, a replaced composition label. The
ficha points at new bytes while the edge keeps serving the old ones, which
reads as the site having ignored the upload; it cannot be purged, and it
outlives a private window. A `Cache-Control` header on an `uploadType=media`
request is accepted and silently dropped, so it has to travel as metadata.

#### Scenario: uploading a photo
- **WHEN** any photo is uploaded **THEN** it carries `public, max-age=300` as
  object metadata
- **WHEN** a temporary upload is promoted **THEN** the copy inherits it
- *Verifies:* `test_upload_photo_asks_for_a_short_cache_on_every_object`,
  `test_upload_object_sends_cache_control_as_object_metadata`
