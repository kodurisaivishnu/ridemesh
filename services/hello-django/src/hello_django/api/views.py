"""Views of the Django hello service. No tracing or logging code, as in the other two."""

import logging
from datetime import UTC, datetime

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
