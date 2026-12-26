"""Rider-controlled, short-lived access to one active trip."""

from uuid import UUID, uuid4

from django.core import signing
from django.db import transaction
from django.views.decorators.cache import never_cache
from redis.exceptions import RedisError
from rest_framework.decorators import api_view
from rest_framework.request import Request
from rest_framework.response import Response

from .models import ACTIVE, Trip
from .positions import position
from .roads import trip_road

SALT = "trips.live.share"
LIFETIME = 1800


@transaction.atomic
def manage_share(rider: UUID, key: UUID, action: str) -> Response:
    trip = Trip.objects.select_for_update().filter(pk=key, rider_id=rider).first()
    if not trip:
        return Response({"detail": "Ride unavailable."}, status=404)
    if action == "revoke":
        trip.share_key = None
        trip.save(update_fields=["share_key"])
        return Response(status=204)
    if trip.status not in ACTIVE:
        return Response({"detail": "Only matched or ongoing rides can be shared."}, status=409)
    trip.share_key = uuid4()
    trip.save(update_fields=["share_key"])
    return Response(
        {"token": signing.dumps([str(key), str(trip.share_key)], salt=SALT), "expires_in": LIFETIME}
    )


@never_cache
@api_view(["POST"])
def shared(request: Request) -> Response:
    token = request.data.get("token") if isinstance(request.data, dict) else None
    unavailable = Response({"detail": "Link unavailable or expired."}, status=404)
    if not isinstance(token, str) or len(token) > 512 or not token.isascii():
        return unavailable
    try:
        key, nonce = signing.loads(token, salt=SALT, max_age=LIFETIME)
    except signing.BadSignature:
        return unavailable
    trip = Trip.objects.filter(pk=key, share_key=nonce, status__in=ACTIVE).first()
    if not trip or not trip.driver_id:
        return unavailable
    try:
        sample = position(trip.driver_id)
    except RedisError:
        sample = None
    return Response(
        {
            "pickup": trip.pickup,
            "destination": trip.destination,
            "status": trip.status,
            "road": trip_road(trip),
            "driver": sample["position"] if sample else None,
            "timestamp": sample["timestamp"] if sample else None,
        }
    )
