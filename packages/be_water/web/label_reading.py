"""What the browser read on a label → the add form's fields.

The photo is read in the contributor's own browser (`static/label/`), which
sends the minerals it found and every line of text. The rest of the fields
are looked for here, where the official registry and the provinces are.
Everything found is a proposal the contributor reviews before saving.
"""

import json
import re
from difflib import get_close_matches
from itertools import islice

from unidecode import unidecode

from packages.be_water.web import aesan, geo, submission
from packages.be_water.web.domain import MINERAL_FIELDS

MAX_READING_CHARS = 64_000
_MAX_LINES = 300
_MAX_LINE = 300

_YEAR = re.compile(r"(?<!\d)20\d\d\b")
_MAX_YEARS = 40
# What goes with a year that is the analysis's, and with one that is not.
_ANALYSIS = re.compile(r"analis|laborat|\blab\b|cnta|rodes|analiz")
_NOT_ANALYSIS = re.compile(r"consum|caduc|lote|declarad|decreto|r\.?\s?d\.|copyright|©")
_REGISTRY = re.compile(
    r"r\.?\s?g\.?\s?s\.?[\s.a-z]{0,8}[:.\s]*(\d\d)[.\s]+([\d.\s]{3,9})\s*/\s*([a-z]{1,3})\b"
)
_BOTTLER = re.compile(
    r"(?:envasad|embotellad)[oa]s?\s[^.:]{0,40}?por\s*:?\s*(?:/[^:]{0,30}:\s*)?"
    r"([^:/]{2,50}?,?\s?S\.?\s?[AL]\.?(?:\s?U\.?)?)(?=[\s.,]|$)",
    re.I,
)
_SPRING = re.compile(r"manantial\s*:?\s*(?:de\s+)?([^\n.,;:(/]{3,40})(.{0,60})", re.I)
_NOT_A_SPRING = re.compile(r"^(?:agua|utilidad|y\b|con\b|declarad)", re.I)


def fields_of(raw: str) -> dict:
    """The fields a reading declares, plus `doubts`: those to look at twice.

    `raw` is the JSON the browser sent, `{"minerals": {field: {"value",
    "doubt"}}, "lines": [...]}`; anything malformed in it is left out, and a
    reading that is not one at all yields `{"doubts": []}`.
    """
    reading = _parsed(raw)
    fields: dict = {}
    doubts = set()
    minerals = reading.get("minerals")
    for field in MINERAL_FIELDS:
        entry = minerals.get(field) if isinstance(minerals, dict) else None
        if not isinstance(entry, dict):
            continue
        value = entry.get("value")
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not 0 <= value <= submission.MAX_MINERAL_VALUE
        ):
            continue
        fields[field] = value
        if entry.get("doubt") is not False:
            doubts.add(field)
    lines = reading.get("lines")
    text = _identity_of(
        # JSON can carry half a character, which no page can show.
        [
            line[:_MAX_LINE].encode("utf-8", "ignore").decode()
            for line in lines[:_MAX_LINES]
            if isinstance(line, str)
        ]
        if isinstance(lines, list)
        else []
    )
    return {**fields, **text, "doubts": sorted(doubts | set(text))}


def _parsed(raw: str) -> dict:
    if not raw or len(raw) > MAX_READING_CHARS:
        return {}
    try:
        reading = json.loads(raw)
    except (ValueError, RecursionError):
        return {}
    return reading if isinstance(reading, dict) else {}


def _identity_of(lines: list[str]) -> dict:
    """Name, origin, date, registry and bottler found in a label's text."""
    text = re.sub(r"[ \t]+", " ", "\n".join(lines))
    flat = text.replace("\n", " ")
    plain = unidecode(flat).lower()
    spring, province = _origin(flat)
    entry = _registry_entry(plain, spring)
    if entry:
        # The registry keeps the accents that a label in capitals drops.
        if not spring or _words(spring) == _words(entry["spring"]):
            spring = entry["spring"]
        province = province or entry["province"]
    found = {
        "name": entry["name"] if entry else None,
        "spring": spring,
        "province": province,
        "community": geo.community_of(province) if province else None,
        "sparkling": True
        if re.search(r"\bcon gas\b|gasificad|carbonico anadido", plain)
        else None,
        "analysis_date": _analysis_date(plain),
        "registry_id": _registry_id(plain),
        "bottler": _bottler(flat),
    }
    return {field: value for field, value in found.items() if value}


def _origin(text: str) -> tuple[str | None, str | None]:
    """The spring, and the province named right after it: another one further
    on is usually the bottler's address."""
    for match in _SPRING.finditer(text):
        spring = match.group(1).strip(" -–·")
        if len(spring) < 3 or _NOT_A_SPRING.match(spring):
            continue
        spring = spring.title() if spring.isupper() else spring
        return spring, _province_in(match.group(2))
    return None, None


def _province_in(text: str) -> str | None:
    words = f" {re.sub(r'[^a-z]+', ' ', unidecode(text).lower())} "
    places = [
        (words.find(f" {_words(province)} "), province)
        for province in geo.ALL_PROVINCES
    ]
    return min((place for place in places if place[0] >= 0), default=(0, None))[1]


def _words(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", unidecode(text or "").lower()).strip()


def _registry_entry(plain: str, spring: str | None) -> dict | None:
    """The recognised water this text names, the one with most of it in there."""
    text = f" {_words(plain)} "
    best, most = None, 0
    for entry in aesan.AESAN_WATERS:
        name = _words(entry["name"])
        if len(name) < 5 or f" {name} " not in text:
            continue
        source, place = _words(entry["spring"]), _words(entry["province"])
        score = (
            len(name)
            + 20 * (len(source) > 3 and f" {source} " in text)
            + 20 * (bool(spring) and source == _words(spring or ""))
            + 10 * (f" {place} " in text)
        )
        if score > most:
            best, most = entry, score
    return best


def _analysis_date(plain: str) -> str | None:
    """The date beside the laboratory's name. A year alone is only taken there."""
    for match in islice(_YEAR.finditer(plain), _MAX_YEARS):
        before = plain[max(0, match.start() - 60) : match.start()]
        if _NOT_ANALYSIS.search(before[-40:]) or not _ANALYSIS.search(before):
            continue
        year = match.group()
        # A label in two languages gives the month twice.
        words = re.findall(r"[a-z]{3,}", before[-30:])[-2:]
        months = [
            month
            for word in words
            for month in get_close_matches(word, submission.MONTHS, n=1, cutoff=0.8)
        ]
        date = submission.normalize_analysis_date(
            f"{months[0]} {year}" if months else year
        )
        if date:
            return date
    return None


def _registry_id(plain: str) -> str | None:
    match = _REGISTRY.search(plain)
    if not match:
        return None
    number = re.sub(r"\D", "", match.group(2))
    return (
        submission.normalize_registry_id(
            f"{match.group(1)}.{number}/{match.group(3).upper()}"
        )
        or None
    )


def _bottler(text: str) -> str | None:
    match = _BOTTLER.search(text)
    return match.group(1).strip(" .,") + "." if match else None
