"""How the pages print dates: template filters, registered in `app.py`.

The stores keep `dd-mm-YYYY HH:MM[:SS]` strings (Madrid time); the front-page
manifest keeps `YYYY-MM-DD`. A value that is
not one comes back unchanged: a page shows what it has before it shows nothing.
`fmtFecha` in `base.html` prints the same short form for cards built in the
browser.
"""

from datetime import datetime

_MESES = "ene feb mar abr may jun jul ago sep oct nov dic".split()
_FORMATS = ("%d-%m-%Y %H:%M:%S", "%d-%m-%Y %H:%M", "%d-%m-%Y", "%Y-%m-%d")


def _parse(value: str) -> datetime | None:
    for fmt in _FORMATS:
        try:
            return datetime.strptime((value or "").strip(), fmt)
        except ValueError:
            continue
    return None


def fecha_corta(value: str) -> str:
    """`01-12-2026 18:30:00` as `1 dic 2026`."""
    when = _parse(value)
    return f"{when.day} {_MESES[when.month - 1]} {when.year}" if when else value


def fecha_hora(value: str) -> str:
    """`01-12-2026 18:30:00` as `1 dic 2026, 18:30`."""
    when = _parse(value)
    return f"{fecha_corta(value)}, {when:%H:%M}" if when else value


def fecha_iso(value: str) -> str:
    """The machine form for `<time datetime>`; empty when it cannot be read."""
    when = _parse(value)
    return when.strftime("%Y-%m-%dT%H:%M") if when else ""
