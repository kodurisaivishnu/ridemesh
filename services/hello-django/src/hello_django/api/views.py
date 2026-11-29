"""Views of the Django hello service. No tracing or logging code, as in the other two."""

import json
import logging
import os
from datetime import UTC, datetime
from urllib.request import urlopen

from django.http import HttpRequest, JsonResponse
from django.views.decorators.http import require_GET

SERVICE = "hello-django"

log = logging.getLogger(__name__)


# require_GET: a Django URL accepts every method unless told otherwise; POST gets 405.
@require_GET
def hello(request: HttpRequest) -> JsonResponse:
    log.info("said hello")
    # JsonResponse's encoder (DjangoJSONEncoder) writes datetimes as ISO 8601 itself.
    return JsonResponse({"service": SERVICE, "message": "hello", "time": datetime.now(UTC)})


@require_GET
def healthz(request: HttpRequest) -> JsonResponse:
    return JsonResponse({"status": "ok"})


# Calls the next service and nests its answer: the Phase 0 exit check (Day 5). Same logic as
# hello-flask's /chain. The urllib instrumentation adds the traceparent to the outgoing call.
@require_GET
def chain(request: HttpRequest) -> JsonResponse:
    log.info("chain step")
    # Read per request, from Compose: the code does not know who comes next.
    next_url = os.environ.get("NEXT_URL")
    if not next_url:
        return JsonResponse({"service": SERVICE, "error": "NEXT_URL is not set"}, status=500)
    try:
        # Always a timeout: with one sync worker, a hung downstream would hang this whole service.
        with urlopen(next_url, timeout=2) as response:  # noqa: S310 (URL from our own config)
            downstream = json.load(response)
    # OSError: refused, timed out, or HTTPError (4xx/5xx). ValueError: the body is not JSON.
    except (OSError, ValueError) as error:
        log.warning("next hop %s failed: %s", next_url, error)
        return JsonResponse({"service": SERVICE, "error": f"{next_url} failed"}, status=502)
    return JsonResponse({"service": SERVICE, "next": downstream})
