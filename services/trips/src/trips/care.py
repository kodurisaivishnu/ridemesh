from typing import Any
from uuid import UUID

from django.db import transaction
from rest_framework.response import Response

from .live import notify
from .models import Review, SupportCase, Trip


def details(trip: Trip) -> dict[str, Any]:
    review = getattr(trip, "review", None)
    case = getattr(trip, "supportcase", None)
    return {
        "review": {"stars": review.stars, "comment": review.comment} if review else None,
        "support": {
            "category": case.category,
            "message": case.message,
            "reply": case.reply,
            "resolved_at": case.resolved_at,
        }
        if case
        else None,
    }


@transaction.atomic
def submit(rider: UUID, key: UUID, action: str, data: Any) -> Response:
    trip = Trip.objects.select_for_update().filter(pk=key, rider_id=rider).first()
    if not trip:
        return Response({"detail": "Ride not found."}, status=404)
    if trip.status != "COMPLETED":
        return Response({"detail": "Complete the ride first."}, status=409)
    if not isinstance(data, dict):
        return Response({"detail": "Expected a JSON object."}, status=400)
    if action == "review":
        stars, comment = data.get("stars"), data.get("comment", "")
        if (
            type(stars) is not int
            or not 1 <= stars <= 5
            or not isinstance(comment, str)
            or len(comment) > 500
            or "\x00" in comment
        ):
            return Response({"detail": "Choose 1-5 stars and up to 500 characters."}, status=400)
        review, created = Review.objects.get_or_create(
            trip=trip, defaults={"stars": stars, "comment": comment.strip()}
        )
        same = (review.stars, review.comment) == (stars, comment.strip())
    else:
        category, message = data.get("category"), data.get("message")
        if (
            category not in ("FARE", "SERVICE", "LOST")
            or not isinstance(message, str)
            or not message.strip()
            or len(message) > 1000
            or "\x00" in message
        ):
            return Response({"detail": "Choose a topic and enter 1-1,000 characters."}, status=400)
        case, created = SupportCase.objects.get_or_create(
            trip=trip, defaults={"category": category, "message": message.strip()}
        )
        same = (case.category, case.message) == (category, message.strip())
    if not same:
        return Response({"detail": "Already submitted for this ride."}, status=409)
    if created:
        notify(rider)
    return Response(details(trip), status=201 if created else 200)
