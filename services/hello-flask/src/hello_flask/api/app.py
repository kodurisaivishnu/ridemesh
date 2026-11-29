"""Flask hello service: one route behind Traefik, traced with OpenTelemetry.

No tracing or logging code here, as in hello-fastapi: `opentelemetry-instrument` wraps gunicorn
at start-up and environment variables configure it (see the service README).
"""

import logging
from datetime import UTC, datetime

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
