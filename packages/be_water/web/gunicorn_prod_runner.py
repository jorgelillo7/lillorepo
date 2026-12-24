"""Gunicorn launcher for be-water on Cloud Run.

Relies on PYTHONPATH=/app set by entrypoint.sh, so the canonical module path
`packages.be_water.web.app:app` resolves without sys.path tricks.
"""

from core.serving.gunicorn import run

# The add flow waits for Gemini: the studio photo (180 s a try) beside the label
# reads (90 s a try), with retries. Past gunicorn's limit the worker is killed
# and the route's own `except` branches, which keep the photo and offer the form
# to fill by hand, never run. Cloud Run's request timeout, 300 s, is the ceiling.
run("packages.be_water.web.app:app", timeout=240)
