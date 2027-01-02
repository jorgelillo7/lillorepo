"""Bottle photo handling: normalization + GCS storage via REST.

Uploads use the JSON API with an ADC token (google-auth is already in the
lock; google-cloud-storage would be a new dependency for three calls).
Images are re-encoded with Pillow before upload, which drops EXIF —
phone photos carry GPS and this bucket is public.
"""

import io
import re

import google.auth
import google.auth.transport.requests
import requests
from PIL import Image, ImageDraw, ImageFont, ImageOps

from core.sdk.gcp import upload_object
from core.utils import get_logger
from packages.be_water.web import config

logger = get_logger(__name__)

_STORAGE_API = "https://storage.googleapis.com"
MAX_SIDE = 1200
MAX_UPLOAD_BYTES = 15 * 1024 * 1024  # refuse absurd uploads before Pillow
# The only formats the product takes. Pillow opens many more (TIFF, GIF, PDF,
# EPS...), each with its own decoder; naming the accepted ones keeps the rest
# from ever being parsed.
ACCEPTED_FORMATS = ("JPEG", "PNG", "WEBP")
# Header-declared size past which a file is refused before any pixel is
# decoded. A 48 MP phone photo is under it.
MAX_PIXELS = 64_000_000
# A baseline JPEG decodes at a reduced scale; these hold every pixel in memory, up
# to some 8 bytes each and WebP 20, on an instance of 256 MiB.
MAX_PIXELS_FULL_DECODE = {
    "PNG": 16_000_000,
    "WEBP": 5_000_000,
    "progressive": 16_000_000,
}
Image.MAX_IMAGE_PIXELS = MAX_PIXELS

# Where a contributor's photos wait between the upload step and the save: the
# one place the app writes under a name it chose itself. Both names are built
# and checked here, so what the form hands back can only ever be one of them.
_UPLOAD_NAME = re.compile(r"^uploads/[0-9a-f]{32}(-label)?\.jpg$")
_FINAL_NAME = re.compile(r"^(originals/)?[a-z0-9][a-z0-9-]*(__\d{4}(-\d{2})?)?\.jpg$")


def upload_name(uid: str, *, label: bool = False) -> str:
    """The temporary object name for upload `uid` (a `uuid4().hex`)."""
    return f"uploads/{uid}{'-label' if label else ''}.jpg"


def is_upload_name(name: str) -> bool:
    """True only for a name `upload_name` can produce."""
    return bool(_UPLOAD_NAME.fullmatch(name or ""))


STUDIO_SIZE = 1080  # square, timeline-friendly
MAX_CUTOUT_BYTES = 2 * 1024 * 1024
# JPEG rounding shaves a couple of levels off pure white.
_WHITE = 250
# No emoji here: PIL's default font has no emoji glyphs — the droplet is drawn
# as a vector.
WATERMARK = "Be Water · Jorge Lillo"


def public_url(object_name: str) -> str:
    return f"{_STORAGE_API}/{config.PHOTOS_BUCKET}/{object_name}"


def is_stored(object_name: str) -> bool:
    try:
        return requests.head(public_url(object_name), timeout=10).ok
    except requests.RequestException:
        return False


class NotAnImage(ValueError):
    """The upload could not be decoded as a photo."""


class TooLarge(ValueError):
    """The upload is past `MAX_UPLOAD_BYTES`."""


def process_image(data: bytes) -> bytes:
    """Upright, ≤1200px, JPEG, EXIF-free. Raises `NotAnImage` on anything
    Pillow cannot decode, including a file truncated mid-upload."""
    try:
        img: Image.Image = Image.open(io.BytesIO(data), formats=ACCEPTED_FORMATS)
        kind = "progressive" if img.info.get("progressive") else str(img.format)
        limit = min(MAX_PIXELS, MAX_PIXELS_FULL_DECODE.get(kind, MAX_PIXELS))
        if img.width * img.height > limit:
            raise NotAnImage("image too large")
        # JPEG only: decode at a reduced scale, so a large photo never has to
        # exist in full in memory.
        img.draft("RGB", (MAX_SIDE * 2, MAX_SIDE * 2))
        img = ImageOps.exif_transpose(img)
        if img.mode != "RGB":
            img = img.convert("RGB")
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise NotAnImage(str(exc)) from exc
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    out = io.BytesIO()
    img.save(out, "JPEG", quality=85, optimize=True)
    return out.getvalue()


def studio_photo(cutout: bytes) -> bytes | None:
    """The bottle the browser cut out and stood on white, with the brand watermark.

    None when it is not the white square `static/label/cutout.js` makes: the
    caller then keeps the photo as it was taken.
    """
    try:
        image = Image.open(io.BytesIO(cutout), formats=("JPEG",))
        # Read from the header, before any pixel takes memory.
        if image.size != (STUDIO_SIZE, STUDIO_SIZE):
            return None
        canvas = image.convert("RGB")
    except (OSError, ValueError, SyntaxError):
        return None
    last = STUDIO_SIZE - 1
    for x, y in ((0, 0), (last, 0), (0, last), (last, last)):
        if min(canvas.crop((x, y, x + 1, y + 1)).tobytes()) < _WHITE:
            return None
    _stamp_watermark(canvas)
    out = io.BytesIO()
    canvas.save(out, "JPEG", quality=88, optimize=True)
    return out.getvalue()


def _stamp_watermark(canvas: Image.Image) -> None:
    """Bottom-right brand mark: vector droplet + text (no emoji fonts)."""
    draw = ImageDraw.Draw(canvas, "RGBA")
    try:
        font = ImageFont.load_default(size=28)
    except TypeError:  # pragma: no cover — Pillow < 10.1 fallback
        font = ImageFont.load_default()
    box = draw.textbbox((0, 0), WATERMARK, font=font)
    text_w, text_h = box[2] - box[0], box[3] - box[1]

    drop_h = int(text_h * 1.25)
    drop_w = int(drop_h * 0.72)
    gap = 10
    x_text = canvas.width - text_w - 28
    y_text = canvas.height - text_h - 24
    cx = x_text - gap - drop_w // 2
    cy = y_text + text_h // 2

    # Teardrop: a triangle apex melting into a circle, sky-blue.
    sky = (14, 165, 233, 170)
    r = drop_w // 2
    apex = (cx, cy - drop_h // 2)
    draw.ellipse((cx - r, cy - r // 3, cx + r, cy + drop_h // 2), fill=sky)
    draw.polygon(
        [apex, (cx - int(r * 0.85), cy + r // 4), (cx + int(r * 0.85), cy + r // 4)],
        fill=sky,
    )
    draw.text((x_text, y_text), WATERMARK, font=font, fill=(100, 116, 139, 160))


def _auth_header() -> dict:
    credentials, _ = google.auth.default(
        scopes=["https://www.googleapis.com/auth/devstorage.read_write"]
    )
    credentials.refresh(google.auth.transport.requests.Request())
    return {"Authorization": f"Bearer {credentials.token}"}


# Five minutes, not the bucket's default hour. Every object here is written to
# a stable path and overwritten in place — a re-run studio shot, a replaced
# composition label — so the old bytes keep being served from the edge long
# after the ficha points at new ones. A replaced label read as "the site
# ignored my photo" for an hour.
PHOTO_CACHE_CONTROL = "public, max-age=300"


def upload_photo(object_name: str, data: bytes) -> str:
    """Upload JPEG bytes; returns the public URL."""
    return upload_object(
        config.PHOTOS_BUCKET,
        object_name,
        data,
        "image/jpeg",
        cache_control=PHOTO_CACHE_CONTROL,
    )


def delete_object(object_name: str) -> None:
    """Best-effort delete of a bucket object; logs but never raises — a
    leftover object is orphaned bytes, not a correctness failure."""
    try:
        requests.delete(
            f"{_STORAGE_API}/storage/v1/b/{config.PHOTOS_BUCKET}/o/"
            f"{requests.utils.quote(object_name, safe='')}",
            headers=_auth_header(),
            timeout=15,
        )
    except requests.RequestException:  # pragma: no cover — dust, not a failure
        logger.warning("Photo delete failed.", extra={"object": object_name})


def promote_photo(tmp_name: str, final_name: str) -> str:
    """Server-side copy tmp → final, best-effort delete of tmp.

    The copy carries the source object's metadata, so the promoted photo
    inherits `PHOTO_CACHE_CONTROL` from the upload that wrote the temporary.
    Only an upload name may be the source, because the source is deleted
    afterwards; `ValueError` otherwise, before anything is sent.
    """
    if not is_upload_name(tmp_name):
        raise ValueError("Only an upload can be promoted.")
    if not _FINAL_NAME.fullmatch(final_name):
        raise ValueError("Not a permanent photo name.")
    response = requests.post(
        f"{_STORAGE_API}/storage/v1/b/{config.PHOTOS_BUCKET}/o/"
        f"{requests.utils.quote(tmp_name, safe='')}/copyTo/b/"
        f"{config.PHOTOS_BUCKET}/o/{requests.utils.quote(final_name, safe='')}",
        headers=_auth_header(),
        timeout=30,
    )
    response.raise_for_status()
    delete_object(tmp_name)
    return public_url(final_name)
