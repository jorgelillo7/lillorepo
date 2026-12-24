"""Unit tests for `submission.py` — the add-water logic extracted from the
route so the slug/duplicate/merge/verification rules are testable without a
request. Route wiring (CSRF, limits, form re-render) stays in test_routes.py.
"""

from datetime import datetime
from unittest.mock import patch

from packages.be_water.web import submission
from packages.be_water.web.domain import Water


def _water(**kw) -> Water:
    base = dict(id="w", name="W", brand="", spring="", province="", community="")
    base.update(kw)
    return Water(**base)


# --- slug / duplicate guards ------------------------------------------------


def test_slugify_folds_accents():
    assert submission.slugify("Lanjarón") == "lanjaron"
    assert submission.slugify("Solán de Cabras!") == "solan-de-cabras"


def test_springs_differ_only_for_genuinely_different_sources():
    assert submission.springs_differ("Sacalm", "Sigüenza") is True
    assert (
        submission.springs_differ("Fuente Alta", "Fuente Alta Norte") is False
    )  # subset
    assert submission.springs_differ("", "Bezoya") is False  # one side blank


def test_similar_water_matches_on_token_subset():
    catalog = [_water(id="naturis-lidl", name="Naturis (Lidl)", brand="Naturis")]
    assert submission.similar_water("Naturis", catalog).id == "naturis-lidl"
    assert submission.similar_water("Bezoya", catalog) is None


def test_disambiguated_id_appends_new_spring_tokens_only():
    assert (
        submission.disambiguated_id("font-vella", "Sigüenza") == "font-vella-siguenza"
    )
    # A spring already reflected in the id adds nothing.
    assert submission.disambiguated_id("fuente-liviana", "Liviana") == "fuente-liviana"


# --- form parsing -----------------------------------------------------------


def test_parse_minerals_normalises_comma_and_guards_range():
    form = {"tds": "261,5", "calcium": "60", "sodium": "-3", "ph": "abc"}
    minerals = submission.parse_minerals(form)
    assert minerals["tds"] == 261.5  # European decimal comma → dot
    assert minerals["calcium"] == 60
    assert "sodium" not in minerals  # negative dropped
    assert "ph" not in minerals  # unparseable dropped


def test_verified_fields_only_keeps_declared_minerals():
    minerals = {"tds": 100, "calcium": 50}
    assert submission.verified_fields_from_ocr("tds,sodium,calcium", minerals) == [
        "calcium",
        "tds",
    ]


def test_build_water_defaults_brand_to_name():
    water = submission.build_water(
        {"brand": ""},
        water_id="w",
        name="Bezoya",
        minerals={"tds": 27},
        verified_fields=[],
        photo_url=None,
        label_photo_url=None,
        analysis_date=None,
        added_by="jorge",
    )
    assert water.brand == "Bezoya"
    assert water.added_by == "jorge"
    assert water.added_at  # timestamp set


def _submitted(form):
    return submission.build_water(
        form,
        water_id="w",
        name="Agua",
        minerals={},
        verified_fields=[],
        photo_url=None,
        label_photo_url=None,
        analysis_date=None,
        added_by="jorge",
    )


def test_build_water_derives_the_community_from_the_province():
    """A ficha with a province and no community is invisible to a
    community-level place search — derive it rather than store the gap."""
    water = _submitted({"province": "Valencia"})
    assert water.community == "Comunidad Valenciana"


def test_a_known_province_decides_its_own_community():
    """A province's community is a fact, not the contributor's to choose.
    "Valencia · Cataluña" used to save exactly as typed."""
    water = _submitted({"province": "Valencia", "community": "Cataluña"})
    assert water.community == "Comunidad Valenciana"


def test_a_community_that_is_really_a_province_means_the_fields_are_shifted():
    """`tramuntana`, in production: `province="Talarrubias"` — a town — with
    `community="Badajoz"`, a province. One slot out, and the water vanished
    from every province and community view without a word."""
    water = _submitted({"province": "Talarrubias", "community": "Badajoz"})
    assert (water.province, water.community) == ("Badajoz", "Extremadura")


def test_a_place_nobody_has_mapped_is_kept_as_typed():
    """It is still what the contributor read on the label; `data_audit` is
    where a human decides. Only a provable mistake is repaired."""
    water = _submitted({"province": "Talarrubias", "community": "Comarca X"})
    assert (water.province, water.community) == ("Talarrubias", "Comarca X")


def test_build_water_leaves_an_unknown_province_without_a_community():
    """Nonsense in, empty out — never a raise, and never a guess."""
    water = _submitted({"province": "Tatooine"})
    assert water.community == ""


# --- merge semantics --------------------------------------------------------


def test_the_disambiguated_id_follows_the_spring_s_own_order():
    """The same label sent to another process has to find the same water."""
    assert (
        submission.disambiguated_id("font-vella", "Fuente del Val Sigüenza")
        == "font-vella-fuente-del-val-siguenza"
    )


def test_an_analysis_date_still_to_come_is_no_date():
    """A misread 2052 would keep every real label out of the ficha."""
    with patch("packages.be_water.web.submission.datetime") as clock:
        clock.now.return_value = datetime(2026, 12, 24)
        assert submission.normalize_analysis_date("2052") is None
        assert submission.normalize_analysis_date("2027-01") is None
        assert submission.normalize_analysis_date("2026-12") == "2026-12"
        assert submission.normalize_analysis_date("2026") == "2026"


def test_apply_existing_keeps_the_retailer_and_a_photo_still_waiting():
    existing = _water(
        photo_url="https://s/b/uploads/a.jpg",
        retailer="Lidl",
        photo_promotion_failed=True,
    )

    def submitted(photo_url):
        water = _water(photo_url=photo_url)
        submission.apply_existing(
            water, existing, merge_into=False, form_has_brand=False
        )
        return water

    assert submitted(None).retailer == "Lidl"
    assert submitted(None).photo_promotion_failed is True
    assert submitted("https://s/b/w.jpg").photo_promotion_failed is False


def test_apply_existing_form_wins_but_preserves_uncarried_fields():
    existing = _water(
        minerals={"tds": 99, "calcium": 50},
        photo_url="gs://x/photo.jpg",
        added_by="maria",
        added_at="2026-01-01T00:00:00+00:00",
        brand="OldBrand",
    )
    water = submission.build_water(
        {"brand": ""},  # no brand on the form
        water_id="w",
        name="W",
        minerals={"tds": 27},  # form's tds wins
        verified_fields=[],
        photo_url=None,  # no new photo
        label_photo_url=None,
        analysis_date=None,
        added_by="jorge",
    )
    submission.apply_existing(water, existing, merge_into=False, form_has_brand=False)
    assert water.minerals == {"calcium": 50, "tds": 27}  # merged, form's tds wins
    assert water.photo_url == "gs://x/photo.jpg"  # survived
    assert water.brand == "OldBrand"  # no form brand → existing kept
    assert water.added_by == "maria"  # real author preserved
    assert water.added_at == "2026-01-01T00:00:00+00:00"


def test_apply_existing_adopts_seed_water_for_the_new_contributor():
    existing = _water(added_by="seed", added_at=None)
    water = submission.build_water(
        {},
        water_id="w",
        name="W",
        minerals={},
        verified_fields=[],
        photo_url=None,
        label_photo_url=None,
        analysis_date=None,
        added_by="jorge",
    )
    submission.apply_existing(water, existing, merge_into=False, form_has_brand=False)
    assert water.added_by == "jorge"  # seed is adopted, not preserved


def test_apply_existing_merge_into_keeps_canonical_name():
    existing = _water(name="Font Vella", retailer="Danone")
    water = submission.build_water(
        {},
        water_id="fv",
        name="fontvella typo",
        minerals={},
        verified_fields=[],
        photo_url=None,
        label_photo_url=None,
        analysis_date=None,
        added_by="jorge",
    )
    submission.apply_existing(water, existing, merge_into=True, form_has_brand=False)
    assert water.name == "Font Vella"
    assert water.retailer == "Danone"


# --- provenance + auto-verification -----------------------------------------


def test_finalize_auto_verifies_when_label_backs_every_mineral():
    water = _water(
        minerals={"tds": 100},
        verified_fields=["tds"],
        label_photo_url="gs://x/label.jpg",
    )
    submission.finalize_provenance(water, existing=None, submitted={"tds"})
    assert water.verified is True


def test_finalize_does_not_verify_without_full_label_backing():
    water = _water(
        minerals={"tds": 100, "calcium": 50},
        verified_fields=["tds"],  # calcium not label-backed
        label_photo_url="gs://x/label.jpg",
    )
    submission.finalize_provenance(water, existing=None, submitted={"tds", "calcium"})
    assert water.verified is False
    assert water.sources["calcium"] == "manual"


def test_a_saved_ficha_is_sourced_from_aesan_when_the_registry_agrees():
    """The save path is where a ficha is born, so the registry check runs
    there; leaving it to a backfill left most fichas without it."""
    from unittest.mock import patch

    water = _water(
        name="Solán",
        province="Cuenca",
        community="Castilla-La Mancha",
        minerals={"tds": 100},
    )
    with (
        patch(
            "packages.be_water.web.provenance.aesan.registry_matches",
            return_value=[{"province": "Cuenca"}],
        ),
        patch(
            "packages.be_water.web.provenance.geo.community_of",
            return_value="Castilla-La Mancha",
        ),
    ):
        submission.finalize_provenance(water, existing=None, submitted={"tds"})
    assert water.sources == {
        "tds": "manual",
        "province": "aesan",
        "community": "aesan",
    }


def test_a_saved_ficha_gets_no_aesan_source_when_the_registry_disagrees():
    from unittest.mock import patch

    water = _water(name="X", province="Cuenca", minerals={"tds": 100})
    with patch(
        "packages.be_water.web.provenance.aesan.registry_matches",
        return_value=[{"province": "Segovia"}],
    ):
        submission.finalize_provenance(water, existing=None, submitted={"tds"})
    assert water.sources == {"tds": "manual"}


# --- analysis date ----------------------------------------------------------


def test_normalize_analysis_date_accepts_what_labels_and_ocr_produce():
    assert submission.normalize_analysis_date("2025-02") == "2025-02"
    assert submission.normalize_analysis_date("2025-2") == "2025-02"
    assert submission.normalize_analysis_date("2023") == "2023"
    assert submission.normalize_analysis_date("Febrero 2025") == "2025-02"
    assert submission.normalize_analysis_date("febrero de 2025") == "2025-02"


def test_normalize_analysis_date_rejects_rather_than_guesses():
    # A malformed date is worse than none: it would order wrongly.
    assert submission.normalize_analysis_date("") is None
    assert submission.normalize_analysis_date(None) is None
    assert submission.normalize_analysis_date("L6209-01") is None
    assert submission.normalize_analysis_date("2025-13") == "2025"


def test_older_or_undated_analysis_warns_newer_one_does_not():
    existing = _water(analysis_date="2025-02")
    assert submission.stale_analysis_warning("2024-01", existing)
    assert submission.stale_analysis_warning(None, existing)
    assert submission.stale_analysis_warning("2025-06", existing) is None
    assert submission.stale_analysis_warning("2025-02", existing) is None


def test_no_warning_when_there_is_nothing_to_protect():
    assert submission.stale_analysis_warning("2024-01", None) is None
    assert submission.stale_analysis_warning("2024-01", _water()) is None


def test_a_dateless_submission_inherits_the_date_on_file():
    water = _water(analysis_date=None)
    submission.apply_existing(
        water, _water(analysis_date="2025-02"), merge_into=False, form_has_brand=True
    )
    assert water.analysis_date == "2025-02"


def test_a_dated_submission_keeps_its_own_date():
    water = _water(analysis_date="2026-01")
    submission.apply_existing(
        water, _water(analysis_date="2025-02"), merge_into=False, form_has_brand=True
    )
    assert water.analysis_date == "2026-01"


# --- country decides whether a community is expected at all ----------------


def test_a_foreign_water_keeps_its_region_and_gets_no_community():
    """`FONTÉBIL` is bottled in Fafe, Portugal. Run through the Spanish rules
    it reached Firestore as `province='portugal', community='portugal'` —
    asserting Portugal is at once a Spanish province and a Spanish autonomous
    community. Outside Spain there is no community to derive, so none is
    invented."""
    province, community = submission.resolve_place("Fafe", "", country="PT")
    assert province == "Fafe"
    assert community == ""


def test_a_foreign_water_never_shifts_its_fields():
    """The province/community shift repair is a Spanish-geography rule. Applied
    abroad it would move a foreign region into the wrong slot on a name that
    merely happens to collide."""
    province, community = submission.resolve_place("Braga", "Portugal", country="PT")
    assert (province, community) == ("Braga", "")


def test_a_spanish_water_still_derives_its_community():
    province, community = submission.resolve_place("Badajoz", "", country="ES")
    assert (province, community) == ("Badajoz", "Extremadura")


def test_the_field_shift_repair_still_works_for_spain():
    """`tramuntana` reached Firestore with a municipality in `province` and a
    province in `community`. That repair must survive the country split."""
    province, community = submission.resolve_place(
        "Talarrubias", "Badajoz", country="ES"
    )
    assert (province, community) == ("Badajoz", "Extremadura")


def test_country_defaults_to_spain_when_the_form_says_nothing():
    """Every existing ficha and every unchanged form post is Spanish."""
    assert submission.form_country({}) == "ES"


def test_an_unknown_country_code_falls_back_to_spain():
    """The form is public. An unrecognised code must not create a water in a
    country that does not exist, and silently owning it as Spanish is the
    behaviour every other free-text field here already has."""
    assert submission.form_country({"country": "ZZ"}) == "ES"
    assert submission.form_country({"country": ""}) == "ES"


def test_a_recognised_country_is_kept():
    assert submission.form_country({"country": "PT"}) == "PT"


# --- two photographed faces, one prefill ----------------------------------


def test_the_second_face_fills_gaps_the_first_left():
    """The composition shot frames the mineral table; the origin is usually on
    another face. `fuente-dehesa` was saved with no origin because only one of
    them was ever read."""
    merged = submission.merge_label_reads(
        {"name": "Fuente Dehesa", "tds": 48, "spring": None, "province": None},
        {"name": "Fuente Dehesa", "spring": "Encinas", "province": "Badajoz"},
    )
    assert merged["tds"] == 48
    assert merged["spring"] == "Encinas"
    assert merged["province"] == "Badajoz"


def test_the_composition_shot_wins_every_field_it_declares():
    """It is the photo kept as verification proof, so a value it read is the
    one the ✓ will refer to. The other face never overrides it."""
    merged = submission.merge_label_reads(
        {"tds": 48, "province": "Badajoz"},
        {"tds": 999, "province": "Cuenca"},
    )
    assert merged == {"tds": 48, "province": "Badajoz"}


def test_a_false_is_a_value_and_not_a_gap():
    """`sparkling: False` is an answer. Treating it as missing would let the
    other face turn a still water sparkling."""
    merged = submission.merge_label_reads({"sparkling": False}, {"sparkling": True})
    assert merged["sparkling"] is False


def test_an_empty_string_is_a_gap():
    """The reader returns '' as readily as null for a field it could not
    find, and an empty spring is exactly the gap this exists to fill."""
    merged = submission.merge_label_reads({"spring": ""}, {"spring": "Encinas"})
    assert merged["spring"] == "Encinas"


def test_no_second_face_changes_nothing():
    primary = {"name": "X", "tds": 10}
    assert submission.merge_label_reads(primary, None) == primary
    assert submission.merge_label_reads(primary, {}) == primary


# --- the registry number, normalised but never invented --------------------


def test_a_registry_number_is_kept_uppercase_and_trimmed():
    assert submission.normalize_registry_id("  27.02231/ba  ") == "27.02231/BA"


def test_text_that_is_not_a_registry_number_is_dropped():
    """The reader is asked for it and will sometimes answer with prose. A
    malformed number is worse than none: it looks like an official key."""
    for junk in ("", None, "no consta", "RGSEAA", "12345"):
        assert submission.normalize_registry_id(junk) == ""


def test_the_registry_prefix_is_accepted_and_stripped():
    assert submission.normalize_registry_id("RGSEAA 27.02231/BA") == "27.02231/BA"
    assert submission.normalize_registry_id("R.G.S.E.A.A. 26.1234/M") == "26.1234/M"
