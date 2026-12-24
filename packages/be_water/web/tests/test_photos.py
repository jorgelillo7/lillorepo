"""Tests for the image pipeline in `photos.py` — process, studio, watermark.

These exercise the real Pillow byte transforms (previously always mocked at the
caller). `studio_photo`'s only external call, Gemini image generation, is
stubbed; everything after it (canvas composition + watermark) runs for real.
"""

import io
from unittest.mock import patch

import pytest
from PIL import Image

from core.sdk.gemini import GeminiError
from packages.be_water.web import photos

_MOD = "packages.be_water.web.photos"


def _img_bytes(size, color="red", fmt="JPEG") -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, fmt)
    return out.getvalue()


def _has_non_white(img: Image.Image) -> bool:
    return any(px != (255, 255, 255) for px in img.get_flattened_data())


# --- process_image ----------------------------------------------------------


def test_process_image_downscales_within_max_side_keeping_aspect():
    out = photos.process_image(_img_bytes((2000, 1000)))
    img = Image.open(io.BytesIO(out))
    assert img.format == "JPEG"
    assert img.mode == "RGB"
    assert max(img.size) <= photos.MAX_SIDE
    assert img.size == (1200, 600)  # aspect ratio preserved


def test_process_image_leaves_small_images_untouched_in_size():
    out = photos.process_image(_img_bytes((300, 400)))
    assert Image.open(io.BytesIO(out)).size == (300, 400)


def test_process_image_strips_exif():
    """Phone photos carry GPS/orientation EXIF and the bucket is public — the
    re-encode must drop it."""
    src = Image.new("RGB", (100, 100), "blue")
    exif = src.getexif()
    exif[274] = 3  # orientation tag
    buf = io.BytesIO()
    src.save(buf, "JPEG", exif=exif)

    out = photos.process_image(buf.getvalue())
    assert 274 not in Image.open(io.BytesIO(out)).getexif()


# --- studio_photo -----------------------------------------------------------


def test_studio_photo_builds_square_watermarked_canvas():
    """Gemini returns an isolated bottle; Pillow squares it onto a 1080 white
    canvas and stamps the watermark bottom-right."""
    bottle = _img_bytes((300, 800), color="black")
    with patch(f"{_MOD}.gemini.generate_image", return_value=bottle):
        out = photos.studio_photo(b"raw-bottle-photo")

    canvas = Image.open(io.BytesIO(out))
    assert canvas.format == "JPEG"
    assert canvas.size == (photos.STUDIO_SIZE, photos.STUDIO_SIZE)  # square
    # Top-left corner stays the white studio background.
    assert canvas.getpixel((5, 5)) == (255, 255, 255)
    # The watermark leaves non-white pixels in the bottom-right quadrant.
    w, h = canvas.size
    assert _has_non_white(canvas.crop((w // 2, h // 2, w, h)))


def _bottle_on_backdrop(backdrop, size=(400, 800)) -> bytes:
    """A dark bottle centred on a coloured backdrop, as the model returns it."""
    img = Image.new("RGB", size, backdrop)
    img.paste(Image.new("RGB", (120, 400), "navy"), (140, 200))
    out = io.BytesIO()
    img.save(out, "JPEG")
    return out.getvalue()


def test_a_near_white_studio_backdrop_is_flattened_to_white():
    """The prompt asks for pure white and the model does not always deliver:
    it returns its own light-grey sweep, which the square canvas then frames as
    a grey rectangle — one ficha looking unlike every other in the grid."""
    with patch(
        f"{_MOD}.gemini.generate_image",
        return_value=_bottle_on_backdrop((245, 245, 245)),
    ):
        out = photos.studio_photo(b"raw")

    canvas = Image.open(io.BytesIO(out)).convert("RGB")
    # Inside where the model's own backdrop landed (the 400x800 cutout is
    # centred on the 1080 canvas), not the white margin around it.
    assert canvas.getpixel((380, 200)) == (255, 255, 255)
    # The bottle itself survives.
    assert canvas.getpixel((540, 500)) != (255, 255, 255)


def test_a_deliberately_dark_backdrop_is_left_alone():
    """Only a white that drifted is repaired. Whitening a dark or coloured
    background would rewrite the photograph rather than fix it."""
    with patch(
        f"{_MOD}.gemini.generate_image",
        return_value=_bottle_on_backdrop((40, 40, 60)),
    ):
        out = photos.studio_photo(b"raw")

    canvas = Image.open(io.BytesIO(out)).convert("RGB")
    assert canvas.getpixel((380, 200)) != (255, 255, 255)


def test_studio_photo_propagates_gemini_failure():
    """The docstring contract: any failure raises so the caller can fall back
    to the raw photo instead of shipping a broken studio image."""
    with patch(f"{_MOD}.gemini.generate_image", side_effect=GeminiError("overloaded")):
        with pytest.raises(GeminiError):
            photos.studio_photo(b"raw")


# --- _stamp_watermark -------------------------------------------------------


def test_stamp_watermark_marks_bottom_right_only():
    canvas = Image.new("RGB", (photos.STUDIO_SIZE, photos.STUDIO_SIZE), "white")
    photos._stamp_watermark(canvas)
    w, h = canvas.size
    assert _has_non_white(canvas.crop((w // 2, h // 2, w, h)))  # mark present
    assert canvas.getpixel((10, 10)) == (255, 255, 255)  # top-left untouched


# --- public_url -------------------------------------------------------------


def test_upload_photo_asks_for_a_short_cache_on_every_object():
    """Photos are written to stable paths and overwritten in place — a re-run
    studio shot, a replaced composition label. On the bucket default of an
    hour the ficha keeps serving the photo that was just replaced, which reads
    as the site having ignored the upload."""
    with patch(f"{_MOD}.upload_object", return_value="https://x/y.jpg") as mock_upload:
        url = photos.upload_photo("originals/lanjaron.jpg", b"\xff\xd8\xffbytes")

    assert url == "https://x/y.jpg"
    bucket, name, data, content_type = mock_upload.call_args.args
    assert name == "originals/lanjaron.jpg"
    assert data == b"\xff\xd8\xffbytes"
    assert content_type == "image/jpeg"
    assert mock_upload.call_args.kwargs["cache_control"] == "public, max-age=300"


def test_public_url_points_at_the_bucket():
    url = photos.public_url("bezoya.jpg")
    assert url.endswith("/bezoya.jpg")
    assert photos._STORAGE_API in url


def test_process_image_refuses_bytes_that_are_not_an_image():
    """It raises rather than producing something to upload; a corrupt file
    must never reach the bucket as a broken JPEG."""
    with pytest.raises(photos.NotAnImage):
        photos.process_image(b"definitely not a jpeg")


def test_a_truncated_jpeg_is_not_an_image_either():
    """A photo cut off mid-upload opens fine and fails only when decoded."""
    whole = _img_bytes((200, 200))
    with pytest.raises(photos.NotAnImage):
        photos.process_image(whole[: len(whole) // 2])


# --- What may be read, and what may be promoted -------------------------------


def _gif() -> bytes:
    return _img_bytes((8, 8), fmt="GIF")


@pytest.mark.parametrize("fmt", ["GIF", "TIFF", "BMP"])
def test_a_format_the_product_does_not_accept_is_refused_before_decoding(
    fmt, monkeypatch
):
    from PIL import ImageFile

    def _no_decode(self, *args, **kwargs):
        raise AssertionError("pixels were decoded")

    monkeypatch.setattr(ImageFile.ImageFile, "load", _no_decode)
    with pytest.raises(photos.NotAnImage):
        photos.process_image(_img_bytes((8, 8), fmt=fmt))


@pytest.mark.parametrize("fmt", ["JPEG", "PNG", "WEBP"])
def test_the_accepted_formats_still_go_through(fmt):
    out = photos.process_image(_img_bytes((40, 30), fmt=fmt))
    assert Image.open(io.BytesIO(out)).format == "JPEG"


def test_an_image_declaring_too_many_pixels_is_refused_unread(monkeypatch):
    monkeypatch.setattr(photos, "MAX_PIXELS", 1000)
    with pytest.raises(photos.NotAnImage, match="too large"):
        photos.process_image(_img_bytes((100, 100)))


@pytest.mark.parametrize(
    ("kind", "saved"),
    [
        ("PNG", {"format": "PNG"}),
        ("WEBP", {"format": "WEBP"}),
        ("progressive", {"format": "JPEG", "progressive": True}),
    ],
)
def test_a_format_decoded_whole_has_a_lower_limit(monkeypatch, kind, saved):
    """A flat file of a few KB can unpack to more memory than the instance has."""
    raw = io.BytesIO()
    Image.new("RGB", (100, 100)).save(raw, **saved)
    assert photos.process_image(raw.getvalue())
    monkeypatch.setitem(photos.MAX_PIXELS_FULL_DECODE, kind, 1000)
    with pytest.raises(photos.NotAnImage, match="too large"):
        photos.process_image(raw.getvalue())


def test_a_phone_jpeg_with_a_second_image_inside_is_a_jpeg(monkeypatch):
    """Pillow opens it as MPO, a format of its own."""
    monkeypatch.setattr(
        photos,
        "MAX_PIXELS_FULL_DECODE",
        dict.fromkeys(photos.MAX_PIXELS_FULL_DECODE, 1000),
    )
    raw = io.BytesIO()
    first, second = Image.new("RGB", (100, 100)), Image.new("RGB", (50, 50))
    first.save(raw, "MPO", save_all=True, append_images=[second])
    assert Image.open(io.BytesIO(raw.getvalue())).format == "MPO"
    assert photos.process_image(raw.getvalue())


def test_a_studio_answer_that_is_no_photo_falls_back_like_any_other_failure():
    with patch(f"{_MOD}.gemini.generate_image", return_value=b"not an image"):
        with pytest.raises(photos.gemini.GeminiError):
            photos.studio_photo(b"raw")


@pytest.mark.parametrize(
    "tmp",
    [
        "originals/lanjaron.jpg",
        "uploads/../originals/lanjaron.jpg",
        "uploads/lanjaron.jpg",
        "",
        "/uploads/" + "a" * 32 + ".jpg",
    ],
)
def test_only_an_upload_can_be_promoted(tmp):
    with (
        patch(f"{_MOD}.requests.post") as post,
        patch(f"{_MOD}.requests.delete") as delete,
        patch(f"{_MOD}._auth_header", return_value={}),
    ):
        with pytest.raises(ValueError):
            photos.promote_photo(tmp, "lanjaron.jpg")
    post.assert_not_called()
    delete.assert_not_called()


@pytest.mark.parametrize(
    "final", ["uploads/" + "a" * 32 + ".jpg", "../x.jpg", "a/b.jpg"]
)
def test_a_promotion_cannot_land_outside_the_permanent_names(final):
    with patch(f"{_MOD}.requests.post") as post:
        with pytest.raises(ValueError):
            photos.promote_photo("uploads/" + "a" * 32 + ".jpg", final)
    post.assert_not_called()


def test_an_upload_is_promoted_to_a_permanent_name():
    tmp = photos.upload_name("a" * 32)
    with (
        patch(f"{_MOD}.requests.post") as post,
        patch(f"{_MOD}.requests.delete") as delete,
        patch(f"{_MOD}._auth_header", return_value={}),
    ):
        url = photos.promote_photo(tmp, "originals/lanjaron__2024-01.jpg")
    post.assert_called_once()
    delete.assert_called_once()
    assert url.endswith("originals/lanjaron__2024-01.jpg")


def test_upload_names_round_trip_through_the_check():
    uid = "0123456789abcdef" * 2
    assert photos.is_upload_name(photos.upload_name(uid))
    assert photos.is_upload_name(photos.upload_name(uid, label=True))
    assert not photos.is_upload_name(photos.upload_name(uid.upper()))


def test_the_studio_asks_the_daily_cap_before_the_paid_key():
    calls = []
    with (
        patch(f"{_MOD}.repository.claim_paid_call", return_value=False) as claim,
        patch(f"{_MOD}.gemini.generate_image") as generate,
    ):
        generate.side_effect = GeminiError("429", status_code=429)
        with pytest.raises(GeminiError):
            photos.studio_photo(_img_bytes((10, 10)))
        allow = generate.call_args.kwargs["allow_fallback"]
        assert allow() is False
    claim.assert_called_once_with("image", photos.config.PAID_IMAGE_DAILY_CAP)
    assert calls == []
