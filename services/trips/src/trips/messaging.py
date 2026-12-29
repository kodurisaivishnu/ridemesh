"""Temporary conversation for one accepted driver assignment."""

from typing import Any
from uuid import UUID

from django.db import transaction
from rest_framework.request import Request
from rest_framework.response import Response

from .live import notify
from .models import ACTIVE, Trip, TripMessage


def describe_message(message: TripMessage, user: UUID) -> dict[str, Any]:
    return {
        "id": message.pk,
        "mine": message.sender == user,
        "text": message.body,
        "sent_at": message.sent_at,
    }


@transaction.atomic
def messages(request: Request, user: UUID, key: UUID) -> Response:
    # Serialize reads and sends with reassignment, cancellation and completion.
    trip = Trip.objects.select_for_update().filter(pk=key, status__in=ACTIVE).first()
    if (
        not trip
        or trip.pool
        or not trip.matched_at
        or not trip.driver_id
        or user not in (trip.rider_id, trip.driver_id)
    ):
        return Response({"detail": "Conversation unavailable."}, status=404)
    if request.headers.get("Trip-Match") != trip.matched_at.isoformat():
        return Response({"detail": "Driver assignment changed. Refresh this ride."}, status=409)
    thread = TripMessage.objects.filter(trip=trip)
    if request.method == "GET":
        latest = thread.order_by("-pk")[:50]
        return Response([describe_message(msg, user) for msg in reversed(list(latest))])
    data = request.data
    body = data.get("text") if isinstance(data, dict) else None
    if not isinstance(body, str) or not body.strip() or len(body) > 500 or "\x00" in body:
        return Response({"detail": "Enter 1 to 500 characters."}, status=400)
    try:
        request_id = UUID(request.headers.get("Idempotency-Key", ""))
    except ValueError:
        return Response({"detail": "Supply a message UUID."}, status=400)
    msg, created = TripMessage.objects.get_or_create(
        trip=trip, sender=user, request_id=request_id, defaults={"body": body.strip()}
    )
    if msg.body != body.strip():
        return Response({"detail": "Message key already used."}, status=409)
    if created:
        notify(trip.driver_id if user == trip.rider_id else trip.rider_id)
    return Response(describe_message(msg, user), status=201 if created else 200)
