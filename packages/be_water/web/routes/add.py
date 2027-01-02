"""The add-water flow: photos and what the browser read on them, then the reviewed
submission."""

import uuid
from dataclasses import replace
from typing import Optional

import requests
from flask import abort, redirect, render_template, request, session, url_for

from core.utils import get_logger
from core.web.csrf import verify_csrf_token
from core.web.ratelimit import client_ip
from packages.be_water.web import (
    aesan,
    config,
    geo,
    helpers,
    label_reading,
    notifications,
    photos,
    repository,
    submission,
)
from packages.be_water.web.domain import MINERAL_FIELDS

_NOT_AN_IMAGE = "Ese archivo no parece una foto — prueba con un JPG o PNG."
_NOT_STORED = "No se ha podido guardar la foto — prueba otra vez en un momento."

logger = get_logger(__name__)


def _tmp(key: str) -> Optional[str]:
    """An upload name the form carried back, or None when it is absent or not a
    name the upload step produced."""
    value = (request.form.get(key) or "").strip()
    return value if photos.is_upload_name(value) else None


def _render_add_form(
    prefill=None,
    photo_tmp=None,
    label_tmp=None,
    ocr_fields=None,
    error=None,
    notice=None,
    similar=None,
    stale_warning=None,
    merge_into=None,
    doubts=(),
):
    return render_template(
        "add.html",
        prefill=prefill or {},
        photo_tmp=photo_tmp,
        label_tmp=label_tmp,
        ocr_fields=ocr_fields,
        photo_tmp_url=photos.public_url(photo_tmp) if photo_tmp else None,
        error=error,
        notice=notice,
        similar=similar,
        stale_warning=stale_warning,
        merge_into=merge_into,
        doubts=set(doubts),
        reader_files=config.READER_FILES_URL,
        meta_description="Añade una nueva agua al catálogo con su etiqueta.",
    )


def _promote_photos(
    water_id: str, analysis_date: Optional[str] = None
) -> tuple[Optional[str], Optional[str], bool]:
    """Promote the form's tmp uploads to their permanent paths.

    A dated submission goes to `{water_id}__{date}.jpg`, one path per analysis,
    for the bottle shot and the label alike. The bare path is a single one per
    water, so the second analysis would overwrite the first one's photos —
    including on the history path, where the ficha is never saved and the
    replacement is therefore invisible: the url does not move, the image behind
    it does. Undated submissions keep the bare path, so every stored url stays
    valid and no object has to be moved.

    Returns `(photo_url, label_photo_url, stranded)`. On a storage hiccup the
    tmp URL is kept rather than losing the photo, and `stranded` says so:
    `uploads/` is swept on a schedule, and a water pointing there would work
    for weeks and then not.
    """
    suffix = f"__{analysis_date}" if analysis_date else ""
    photo_url, photo_stranded = _promote(
        water_id, _tmp("photo_tmp"), f"{water_id}{suffix}.jpg"
    )
    label_photo_url, label_stranded = _promote(
        water_id, _tmp("label_tmp"), f"originals/{water_id}{suffix}.jpg"
    )
    return photo_url, label_photo_url, photo_stranded or label_stranded


def _promote(
    water_id: str, tmp: Optional[str], final: str
) -> tuple[Optional[str], bool]:
    """One upload's `(url, stranded)`; no url when there was none to promote."""
    if not tmp:
        return None, False
    try:
        return photos.promote_photo(tmp, final), False
    except requests.RequestException as exc:
        if exc.response is not None and exc.response.status_code == 404:
            # Already promoted: the same form sent twice. This object's url is
            # dead, and the first save may have failed after moving it.
            logger.info("Upload already promoted.", extra={"water_id": water_id})
            return (
                photos.public_url(final) if photos.is_stored(final) else None
            ), False
        logger.error(
            "Photo promotion failed — the water points into uploads/.",
            extra={"water_id": water_id, "tmp": tmp},
        )
        return photos.public_url(tmp), True


def _resolve_add_target(name, water_id, existing, merge_into):
    """Decide the target doc for a submission, or return a re-rendered form
    when the user must disambiguate. Returns `(water_id, existing)` to proceed,
    otherwise a Flask response (or aborts)."""
    form = request.form

    def _form_with(**extra):
        return _render_add_form(
            prefill=dict(form),
            photo_tmp=_tmp("photo_tmp"),
            label_tmp=_tmp("label_tmp"),
            ocr_fields=form.get("ocr_fields") or None,
            **extra,
        )

    if existing is None and merge_into:
        # The user confirmed the fuzzy match: update that water instead.
        existing = repository.get_water(merge_into)
        if existing is None:
            abort(400)
        return merge_into, existing
    if existing is None and not form.get("force_new"):
        similar = submission.similar_water(name, repository.get_all_waters())
        if similar is not None:
            return _form_with(similar=similar)
    if (
        existing is not None
        and not merge_into
        and not form.get("force_new")
        and submission.springs_differ(
            submission.form_field(form, "spring"), existing.spring
        )
    ):
        # Exact commercial name, different spring — the Font Vella case
        # (Sacalm vs Sigüenza): ask instead of silently merging.
        return _form_with(similar=existing)
    if existing is not None and form.get("force_new"):
        # A new water sharing the exact name: id disambiguated by the spring
        # tokens the name doesn't already carry.
        water_id = submission.disambiguated_id(
            water_id, submission.form_field(form, "spring")
        )
        existing = repository.get_water(water_id)
    return water_id, existing


def _refuses_overwriting_verified(name: str, existing, outcome: str):
    """A verified water is bottle-checked and data-frozen, so nothing may
    overwrite it — but a past analysis overwrites nothing.

    The guard used to run before the submission's date was even parsed and
    refused everything, which blocked the one case the history exists for:
    photographing an older label of a water already verified. Its own message
    said "no se puede sobrescribir" while the submission was not going to.
    """
    if existing is None or not existing.verified:
        return None
    if outcome == submission.HISTORY:
        return None
    return _render_add_form(
        prefill=dict(request.form),
        photo_tmp=_tmp("photo_tmp"),
        label_tmp=_tmp("label_tmp"),
        ocr_fields=request.form.get("ocr_fields") or None,
        error=(
            f"«{name}» ya está en el catálogo y verificada — no se puede "
            "sobrescribir. Un análisis anterior al suyo sí se guarda en el "
            "histórico."
        ),
    )


def add_water():
    if not session.get("nickname"):
        return redirect(url_for("index"))
    if request.method != "POST":
        return _render_add_form()
    if helpers.nickname_blocked():
        return redirect(url_for("index"))
    if not verify_csrf_token():
        return _render_add_form(
            prefill=dict(request.form),
            error="La sesión ha caducado — recarga la página e inténtalo de nuevo.",
        )
    if not helpers.SAVE_LIMITER.allow(client_ip()):
        return _render_add_form(
            prefill=dict(request.form),
            error="Demasiadas aguas en poco tiempo — espera un rato.",
        )

    # A name the upload step did not produce is not a photo of ours: refuse the
    # whole submission before anything is copied or removed.
    for key in ("photo_tmp", "label_tmp"):
        if (request.form.get(key) or "").strip() and not _tmp(key):
            abort(400)
    name = submission.form_field(request.form, "name")
    water_id = submission.slugify(name)
    if not water_id:
        abort(400)
    merge_into = (request.form.get("merge_into") or "").strip()
    if merge_into and submission.slugify(merge_into) != merge_into:
        abort(400)
    existing = repository.get_water(water_id)

    # Resolve which doc (if any) this submission targets, or bounce back to the
    # form for the user to disambiguate.
    resolution = _resolve_add_target(name, water_id, existing, merge_into)
    if not isinstance(resolution, tuple):
        return resolution  # a re-rendered form or abort
    water_id, existing = resolution

    minerals = submission.parse_minerals(request.form)
    analysis_date = submission.normalize_analysis_date(
        request.form.get("analysis_date")
    )

    # Where this composition belongs on the timeline. An older *dated* label
    # no longer overwrites the ficha — it joins the history and leaves the
    # present alone, which is the whole point of keeping a series.
    outcome = submission.analysis_outcome(analysis_date, existing)

    refusal = _refuses_overwriting_verified(name, existing, outcome)
    if refusal is not None:
        return refusal

    # An undated label replacing a dated one is still a replacement, and still
    # needs confirming: there is no timeline slot to put it in.
    stale = (
        submission.stale_analysis_warning(analysis_date, existing)
        if outcome == submission.UNDATED
        else None
    )
    if stale and not request.form.get("confirm_stale"):
        return _render_add_form(
            prefill=dict(request.form),
            photo_tmp=_tmp("photo_tmp"),
            label_tmp=_tmp("label_tmp"),
            ocr_fields=request.form.get("ocr_fields"),
            stale_warning=stale,
            merge_into=merge_into or None,
        )

    photo_url, label_photo_url, stranded = _promote_photos(water_id, analysis_date)
    verified_fields = submission.verified_fields_from_ocr(
        request.form.get("ocr_fields") or "", minerals
    )
    water = submission.build_water(
        request.form,
        water_id=water_id,
        name=name,
        minerals=minerals,
        verified_fields=verified_fields,
        photo_url=photo_url,
        label_photo_url=label_photo_url,
        analysis_date=analysis_date,
        added_by=session["nickname"],
    )
    if existing is not None:
        submission.apply_existing(
            water,
            existing,
            merge_into=bool(merge_into),
            form_has_brand=bool(submission.form_field(request.form, "brand")),
        )
    submission.finalize_provenance(water, existing, set(minerals))
    if stranded:
        water.photo_promotion_failed = True

    if analysis_date:
        # Every dated composition joins the series, the current one included,
        # so the ficha's selector is a plain list rather than "the current one
        # plus the others". Same date replaces that entry.
        replaced = repository.get_analysis(water_id, analysis_date)
        # The entry is the record of one measurement, so it carries only what
        # this submission declared — not what `apply_existing` merged in from
        # the ficha. The ficha keeps the merge: it is the best-known current
        # state of the water and what the catalog, the search and the
        # mineralisation badge read. The ✓ narrows with it: `apply_existing`
        # unions the ficha's verified fields into the submission, which on an
        # entry would mark this year's numbers as confirmed by another year's
        # label.
        repository.save_analysis(
            replace(
                water,
                minerals=minerals,
                verified_fields=verified_fields,
                sources={k: v for k, v in water.sources.items() if k in minerals},
                photo_url=photo_url or (replaced or {}).get("photo_url"),
                label_photo_url=label_photo_url
                or (replaced or {}).get("label_photo_url"),
            )
        )
        if replaced and replaced.get("minerals") != water.minerals:
            logger.info(
                "Analysis entry replaced.",
                extra={"water_id": water_id, "analysis_date": analysis_date},
            )

    if outcome == submission.HISTORY:
        # The ficha keeps the newer composition it already had.
        repository.touch_user(session["nickname"])
        _notify_save(
            notifications.HISTORY, water, analysis_date, minerals, verified_fields
        )
        return redirect(
            url_for("water_detail", water_id=water_id, analisis=analysis_date)
        )

    if existing is not None and existing.minerals != water.minerals:
        repository.save_revision(
            existing,
            replaced_by=session["nickname"],
            reason="older_analysis" if stale else "composition_changed",
        )
    repository.save_water(water)
    repository.touch_user(session["nickname"])
    _notify_save(
        notifications.NEW if existing is None else notifications.UPDATED,
        water,
        analysis_date,
        minerals,
        verified_fields,
    )
    return redirect(url_for("water_detail", water_id=water_id))


def _notify_save(event, water, analysis_date, minerals, verified_fields) -> None:
    """Tell the be_water chat what was just saved, and by whom."""
    url = url_for(
        "water_detail",
        water_id=water.id,
        _external=True,
        **({"analisis": analysis_date} if event == notifications.HISTORY else {}),
    )
    notifications.notify_save(
        event,
        water_name=water.name,
        nickname=session["nickname"],
        url=url,
        analysis_date=analysis_date,
        minerals=len(minerals),
        label_verified=len(verified_fields),
    )


def _prefill_from_aesan(prefill: dict) -> str:
    """Fill spring/province/community gaps from the official registry.

    The label always wins (only missing keys are filled); with several
    registry springs for the name, only fields all candidates agree on
    are used. Returns the notice suffix ('' when nothing matched).

    Do not "improve" this by preferring an exact name match when the
    candidates disagree. "Sierra Natura" matches two registry entries — the
    exact one is Fuente del Arca, Beteta, **Cuenca**, and the loose one is
    Natura, Los Villares, **Jaén**. The bottle says Los Villares: the exact
    match is the wrong answer. Filling nothing and letting the label decide is
    the correct behaviour, not a gap.
    """
    matches = aesan.registry_matches(prefill.get("name") or "")
    if not matches:
        return _prefill_from_eu(prefill)
    filled = False
    springs = {m["spring"] for m in matches}
    if len(springs) == 1 and not prefill.get("spring"):
        prefill["spring"] = springs.pop()
        filled = True
    provinces = {m["province"] for m in matches}
    if len(provinces) == 1:
        province = provinces.pop()
        if not prefill.get("province"):
            prefill["province"] = province
            filled = True
        if not prefill.get("community") and geo.community_of(province):
            prefill["community"] = geo.community_of(province)
            filled = True
    return " Procedencia completada del registro AESAN 📋" if filled else ""


def _prefill_from_eu(prefill: dict) -> str:
    """For a name Spain's registry does not know: fill country, spring and
    region from another country's, only when every match is that one country's
    and the form has not already chosen a different one. Gaps only, as above."""
    matches = aesan.foreign_matches(prefill.get("name") or "")
    countries = {m["country"] for m in matches}
    if len(countries) != 1:
        return ""
    country = countries.pop()
    if prefill.get("country") not in (None, "", "ES", country):
        return ""
    if prefill.get("country") == "ES" and (
        prefill.get("province") or prefill.get("community")
    ):
        return ""
    prefill["country"] = country
    springs = {m["spring"] for m in matches}
    if len(springs) == 1 and not prefill.get("spring"):
        prefill["spring"] = springs.pop()
    places = {m["place"] for m in matches}
    if len(places) == 1 and not prefill.get("province"):
        prefill["province"] = places.pop()
    return (
        f" Origen completado de la lista oficial de la UE "
        f"({geo.country_name(country)}) 📋"
    )


# Fields the review form round-trips, so a second pass over the label never
# discards what the contributor already typed or corrected.
_FORM_FIELDS = (
    "name",
    "brand",
    "spring",
    "province",
    "community",
    "country",
    "analysis_date",
    "registry_id",
    "bottler",
)


def _prefill_from_form(form) -> dict:
    """The review form's current state, as a prefill dict."""
    prefill = {k: v for k in _FORM_FIELDS if (v := (form.get(k) or "").strip())}
    for field in MINERAL_FIELDS:
        if value := (form.get(field) or "").strip():
            prefill[field] = value
    if form.get("sparkling") == "on":
        prefill["sparkling"] = True
    return prefill


def add_water_origin():
    """Take what the browser read on a third face of the bottle, the one
    carrying the origin.

    Offered only when the first pass found no spring or no province. Only its
    text arrives: the photo never leaves the browser, so it cannot become
    `label_photo_url`, and nothing here touches `ocr_fields`. It fills the
    fields the other faces left empty.
    """
    if not session.get("nickname") or helpers.nickname_blocked():
        return redirect(url_for("index"))
    prefill = _prefill_from_form(request.form)
    kept = {
        "photo_tmp": _tmp("photo_tmp"),
        "label_tmp": _tmp("label_tmp"),
        "ocr_fields": request.form.get("ocr_fields") or "",
    }
    if not verify_csrf_token():
        return _render_add_form(
            prefill=prefill,
            error="La sesión ha caducado — recarga la página e inténtalo de nuevo.",
            **kept,
        )
    if not helpers.PHOTO_LIMITER.allow(client_ip()):
        return _render_add_form(
            prefill=prefill,
            error="Demasiadas fotos en poco tiempo — espera un rato.",
            **kept,
        )
    found = label_reading.fields_of(request.form.get("origin_reading") or "")
    doubts = found.pop("doubts")
    if not found:
        return _render_add_form(
            prefill=prefill,
            error="No he encontrado el origen en esa foto. Puedes escribirlo a mano.",
            **kept,
        )
    # What is already on the form wins: the contributor may have corrected the
    # reader before reaching for another photo.
    return _render_add_form(
        prefill=submission.merge_label_reads(prefill, found),
        doubts=[field for field in doubts if not prefill.get(field)],
        notice="He leído la otra cara — revisa el origen antes de guardar.",
        **kept,
    )


def _photo_of(name: str) -> Optional[bytes]:
    """The uploaded photo `name`, upright and reduced; None when there is none.

    Raises `photos.NotAnImage`, also for one past the size limit.
    """
    upload = request.files.get(name)
    if upload is None or not upload.filename:
        return None
    raw = upload.read(photos.MAX_UPLOAD_BYTES + 1)
    if len(raw) > photos.MAX_UPLOAD_BYTES:
        raise photos.TooLarge
    return photos.process_image(raw)


def add_water_photo():
    """Photo-first flow: the composition shot stays as verification proof, an
    optional front shot becomes the display photo, and what the browser read on
    both prefills the form."""
    if not session.get("nickname") or helpers.nickname_blocked():
        return redirect(url_for("index"))
    if not verify_csrf_token():
        return _render_add_form(
            error="La sesión ha caducado — recarga la página e inténtalo de nuevo."
        )
    if not helpers.PHOTO_LIMITER.allow(client_ip()):
        return _render_add_form(
            error="Demasiadas fotos en poco tiempo — espera un rato."
        )

    # Every face is decoded before anything is uploaded, so a bad second file
    # does not leave the first one orphaned under uploads/.
    try:
        label = _photo_of("photo")
        if label is None:
            return redirect(url_for("add_water"))
        front = _photo_of("beauty")
    except photos.TooLarge:
        return _render_add_form(error="La foto es demasiado grande (máx. 15 MB).")
    except photos.NotAnImage:
        return _render_add_form(error=_NOT_AN_IMAGE)
    # The display photo prefers the front shot — a composition label is usually
    # the ugly side of the bottle — and the bottle cut out of it when there is one.
    display = front or label
    cutout = request.files.get("studio")
    if cutout is not None and cutout.filename:
        display = (
            photos.studio_photo(cutout.read(photos.MAX_CUTOUT_BYTES + 1)) or display
        )

    found = label_reading.fields_of(request.form.get("photo_reading") or "")
    other = label_reading.fields_of(request.form.get("beauty_reading") or "")

    uid = uuid.uuid4().hex
    # Both tmps live under uploads/. A lifecycle rule deletes that prefix after
    # 30 days, which is why a save that cannot promote a photo flags the water
    # instead of leaving it there quietly. On save the label shot is promoted to
    # originals/ as the permanent proof.
    label_tmp = photos.upload_name(uid, label=True)
    photo_tmp = photos.upload_name(uid)
    try:
        photos.upload_photo(label_tmp, label)
        photos.upload_photo(photo_tmp, display)
    except requests.RequestException:
        logger.exception("Photo upload failed.")
        return _render_add_form(error=_NOT_STORED)

    doubts = set(found.pop("doubts"))
    doubts |= set(other.pop("doubts")) - set(found)
    # Mineral fields the label actually declared — they become verified_fields
    # on save (human-reviewed label data). Taken from the **composition** shot
    # only, before the merge: that is the photo stored as `label_photo_url`,
    # so a ✓ earned by a value the other face declared would point at a
    # photograph that does not show it.
    ocr_fields = ",".join(
        field for field in MINERAL_FIELDS if found.get(field) is not None
    )
    prefill = submission.merge_label_reads(found, other)
    if not prefill:
        return _render_add_form(
            photo_tmp=photo_tmp,
            label_tmp=label_tmp,
            error="No he podido leer la etiqueta, pero la foto está guardada: "
            "rellena a mano y sigue.",
        )
    aesan_note = _prefill_from_aesan(prefill)
    return _render_add_form(
        prefill=prefill,
        photo_tmp=photo_tmp,
        label_tmp=label_tmp,
        ocr_fields=ocr_fields,
        doubts=doubts,
        notice="He leído la etiqueta — revisa los valores antes de guardar, "
        "sobre todo los que salen en amarillo." + aesan_note,
    )


def register(app):
    app.add_url_rule("/anadir", "add_water", add_water, methods=["GET", "POST"])
    app.add_url_rule(
        "/anadir/foto", "add_water_photo", add_water_photo, methods=["POST"]
    )
    app.add_url_rule(
        "/anadir/origen", "add_water_origin", add_water_origin, methods=["POST"]
    )
