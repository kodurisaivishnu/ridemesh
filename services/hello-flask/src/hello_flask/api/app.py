"""Flask hello service: one route behind Traefik, traced with OpenTelemetry.

No tracing or logging code here, as in hello-fastapi: `opentelemetry-instrument` wraps gunicorn
at start-up and environment variables configure it (see the service README).
"""

import json
import logging
import os
from datetime import UTC, datetime
from typing import Any
from urllib.request import urlopen

from flask import Flask

SERVICE = "hello-flask"

# With OTEL_PYTHON_LOG_CORRELATION=true, OpenTelemetry sets the root logger to INFO, prints each
# record with its trace id, and sends a copy to Loki.
log = logging.getLogger(__name__)

app = Flask(__name__)


# A plain def: WSGI is synchronous. Each gunicorn worker handles one request at a time.
@app.get("/hello")
def hello() -> dict[str, str]:
    log.info("said hello")
    # Flask turns a dict into JSON, but it would write a datetime in the old HTTP date format
    # ("Sat, 14 Nov 2026 ..."); isoformat() gives the same ISO 8601 as hello-fastapi.
    return {"service": SERVICE, "message": "hello", "time": datetime.now(UTC).isoformat()}


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


# Calls the next service and nests its answer: the Phase 0 exit check (Day 5).
# Still no tracing code: the urllib instrumentation wraps urlopen, opens a CLIENT span and adds
# the traceparent header, so the next service's span joins this trace.
@app.get("/chain")
def chain() -> tuple[dict[str, Any], int]:
    log.info("chain step")
    # Read per request, from Compose: the code does not know who comes next.
    next_url = os.environ.get("NEXT_URL")
    if not next_url:
        return {"service": SERVICE, "error": "NEXT_URL is not set"}, 500
    try:
        # Always a timeout: with one sync worker, a hung downstream would hang this whole service.
        with urlopen(next_url, timeout=2) as response:  # noqa: S310 (URL from our own config)
            downstream = json.load(response)
    # OSError: refused, timed out, or HTTPError (4xx/5xx). ValueError: the body is not JSON.
    except (OSError, ValueError) as error:
        log.warning("next hop %s failed: %s", next_url, error)
        return {"service": SERVICE, "error": f"{next_url} failed"}, 502
    return {"service": SERVICE, "next": downstream}, 200
