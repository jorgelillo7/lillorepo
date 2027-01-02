"""Gunicorn launcher for be-water on Cloud Run.

Relies on PYTHONPATH=/app set by entrypoint.sh, so the canonical module path
`packages.be_water.web.app:app` resolves without sys.path tricks.
"""

from core.serving.gunicorn import run

# The add flow decodes up to three photos and stores two, each upload waiting 30 s
# at most. Past this limit the worker is killed and the route's own `except`
# branches, which offer the form to fill by hand, never run.
run("packages.be_water.web.app:app", timeout=120)
