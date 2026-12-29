import base64
import json
import math
import os
import re
import urllib.request
from datetime import timedelta
from typing import Any
from urllib.error import HTTPError
from uuid import UUID

import jwt
from django.contrib import admin
from django.core import signing
from django.db import connection, transaction
from django.http import HttpRequest, JsonResponse, StreamingHttpResponse
from django.urls import path
from django.utils.timezone import now
from django.views.decorators.cache import never_cache
from redis.exceptions import RedisError
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.request import Request
from rest_framework.response import Response

from . import care, dispatch, planning, positions, pricing
from .demand import demand
from .events import record
from .live import notify
from .messaging import messages
from .models import ACTIVE, RESERVED, Trip
from .roads import trip_road
from .sharing import manage_share, shared

PUBLIC_KEY = base64.b64decode(os.environ["JWT_PUBLIC"])


class Coordinate(serializers.FloatField):
    def to_internal_value(self, data: Any) -> float:
        if type(data) not in (float, int) or (type(data) is float and not math.isfinite(data)):
            raise serializers.ValidationError("Enter a finite number.")
        if abs(data) > 180:
            raise serializers.ValidationError("Coordinate outside allowed range.")
        return super().to_internal_value(data)


class Point(serializers.Serializer[dict[str, Any]]):
    lat = Coordinate(min_value=-90, max_value=90)
    lon = Coordinate(min_value=-180, max_value=180)


class Nearby(Point):
    category = serializers.ChoiceField(choices=("STANDARD", "XL"), default="STANDARD")


class Route(serializers.Serializer[dict[str, Any]]):
    category = serializers.ChoiceField(choices=("STANDARD", "XL"), default="STANDARD")
    pool = serializers.BooleanField(required=False)
    pickup = Point()
    destination = Point()
    stops = serializers.ListField(child=Point(), required=False, max_length=2)
    repeat_count = serializers.IntegerField(min_value=1, max_value=4, required=False)
    scheduled_at = serializers.DateTimeField(required=False)
    promo = serializers.ChoiceField(choices=("RIDE20",), required=False, allow_blank=True)


def describe(trip: Trip) -> dict[str, Any]:
    location = None
    if trip.driver_id and trip.status in ACTIVE:
        try:
            location = positions.position(trip.driver_id)
        except RedisError:
            location = None
    return {
        "tracking": location,
        "pool": trip.pool,
        "paired": bool(trip.peer),
        "chat_match": trip.matched_at.isoformat()
        if not trip.pool and trip.status in ACTIVE and trip.matched_at
        else None,
        "stops": trip.stops,
        "reached": trip.reached,
        "category": trip.category,
        "road": trip_road(trip)
        if trip.status in RESERVED or trip.status in ("REQUESTED", "SCHEDULED")
        else None,
        "scheduled_at": trip.scheduled_at,
        "series_id": trip.series_id,
        "series_index": trip.series_index,
        "repeat_count": trip.repeat_count,
        "promo": trip.promo,
        "payment_status": trip.payment_status
        or ("PENDING" if trip.status == "COMPLETED" else None),
        "offer_until": trip.offer_until,
        "search_until": trip.search_until,
        "trip_id": str(trip.id),
        "pickup": trip.pickup,
        "destination": trip.destination,
        "fare_minor": trip.fare_minor,
        "currency": trip.currency,
        "status": trip.status,
        "created_at": trip.created_at.isoformat(),
    }


@transaction.atomic
def book(rider: UUID, key: str, route: dict[str, Any], quote: Any) -> Response:
    trip, created = Trip.objects.get_or_create(
        rider_id=rider,
        request_key=key,
        defaults={
            **route,
            "status": "SCHEDULED" if route.get("scheduled_at") else "REQUESTED",
            "fare_minor": lambda: pricing.fare(rider, route, quote),
            "pickup_cell": positions.cell(route["pickup"]),
            "currency": "INR",
        },
    )
    if not created:
        if (
            trip.pool != route.get("pool", False)
            or trip.category != route["category"]
            or trip.stops != route.get("stops", [])
            or trip.pickup != route["pickup"]
            or trip.destination != route["destination"]
            or trip.promo != route.get("promo", "")
            or trip.repeat_count != route.get("repeat_count", 1)
            or trip.scheduled_at != route.get("scheduled_at")
        ):
            return Response({"detail": "Key already used for another route."}, status=409)
    else:
        # Review signals only. Never reject or delay a booking based on these rules.
        if trip.fare_minor >= 100000:
            trip.risk_reason = "Fare at least INR 1000"
        elif (
            Trip.objects.filter(rider_id=rider, created_at__gte=now() - timedelta(minutes=2))
            .order_by()[4:5]
            .exists()
        ):
            trip.risk_reason = "Five bookings in two minutes"
        elif (
            Trip.objects.filter(
                rider_id=rider, payment_status="REFUNDED", created_at__gte=now() - timedelta(days=1)
            )
            .order_by()[2:3]
            .exists()
        ):
            trip.risk_reason = "Three refunded rides booked in 24 hours"
        if trip.risk_reason:
            trip.save(update_fields=["risk_reason"])
        if trip.repeat_count > 1:
            trip.series_id = trip.id
            trip.save(update_fields=["series_id"])
        payload = {
            "trip_id": str(trip.id),
            "rider_id": str(rider),
            **pricing.signed_route(route),
            "fare_minor": trip.fare_minor,
            "currency": trip.currency,
        }
        record(trip, "trip.requested", payload)
        for index in range(2, trip.repeat_count + 1):
            occurrence = {
                **route,
                "scheduled_at": route["scheduled_at"] + timedelta(weeks=index - 1),
            }
            child = Trip.objects.create(
                **occurrence,
                rider_id=rider,
                request_key=f"weekly:{trip.id}:{index}",
                series_id=trip.id,
                series_index=index,
                status="SCHEDULED",
                pickup_cell=trip.pickup_cell,
                fare_minor=trip.fare_minor,
                currency=trip.currency,
                risk_reason=trip.risk_reason,
            )
            record(
                child,
                "trip.requested",
                {**payload, **pricing.signed_route(occurrence), "trip_id": str(child.id)},
            )
    return Response(describe(trip), status=202)


@transaction.atomic
def cancel_series(rider: UUID, series_id: UUID) -> Response:
    rides = Trip.objects.filter(series_id=series_id, rider_id=rider)
    if not rides.exists():
        return Response({"detail": "Series not found."}, status=404)
    pending = list(rides.select_for_update().filter(status="SCHEDULED").order_by("pk"))
    for ride in pending:
        ride.status = "CANCELLED"
        ride.save(update_fields=["status"])
        record(ride, "trip.cancelled", {"trip_id": str(ride.pk), "cancelled_by": "rider"})
    return Response({"cancelled": len(pending)})


@transaction.atomic
def cancel(rider: UUID, trip_id: UUID) -> Response:
    requested = Trip.objects.filter(pk=trip_id, rider_id=rider).first()
    if not requested:
        return Response({"detail": "Trip not found."}, status=404)
    leader_id = requested.peer if requested.pool_guest else trip_id
    trip = Trip.objects.select_for_update().filter(pk=leader_id).first()
    if trip and trip.pool_guest:
        return Response({"detail": "Pool just matched. Retry cancellation."}, status=409)
    if not trip:
        return Response({"detail": "Trip not found."}, status=404)
    if trip.status in ("SCHEDULED", "REQUESTED", "OFFERED", "MATCHED", "DRIVER_ARRIVING"):
        trip.status = "CANCELLED"
        trip.offer_until = None
        trip.save(update_fields=["status", "offer_until"])
        record(trip, "trip.cancelled", {"trip_id": str(trip.id), "cancelled_by": "rider"})
    elif trip.status != "CANCELLED":
        return Response({"detail": "Trip cannot be cancelled."}, status=409)
    requested.refresh_from_db()
    return Response(describe(requested))


class Availability(serializers.Serializer[dict[str, Any]]):
    online = serializers.BooleanField()
    timestamp = serializers.IntegerField()
    position = Point(required=False)


def approved(token: str) -> str | None:
    req = urllib.request.Request(
        "http://identity:8000/identity/driver",
        headers={"Authorization": "Bearer " + token},
    )
    try:
        with urllib.request.urlopen(req, timeout=2) as reply:  # noqa: S310
            data = json.load(reply)
            return str(data["category"]) if data["status"] == "APPROVED" else None
    except HTTPError as exc:
        if exc.code in (401, 403):
            return None
        raise


def availability(request: Request, driver: UUID, category: str) -> Response:
    if request.method == "POST":
        form = Availability(data=request.data)
        form.is_valid(raise_exception=True)
        data = form.validated_data
        point = data.get("position") if data["online"] else None
        if data["online"] and point is None:
            return Response({"detail": "Choose a position."}, status=400)
        if not positions.update(driver, point, data["timestamp"], category):
            return Response({"detail": "Position expired or out of order."}, status=409)
    current = Trip.objects.filter(driver_id=driver, pool_guest=False, status__in=RESERVED).first()
    if request.method == "POST" and current and current.status in ACTIVE:
        notify(current.rider_id)
    return Response(
        {
            "location": positions.position(driver),
            "assignment": describe(current) if current else None,
        }
    )


STEPS = {
    "arrive": ("MATCHED", "DRIVER_ARRIVING", "trip.driver_arriving"),
    "start": ("DRIVER_ARRIVING", "IN_PROGRESS", "trip.started"),
    "complete": ("IN_PROGRESS", "COMPLETED", "trip.completed"),
}


@transaction.atomic
def advance(driver: UUID, trip_id: UUID, action: str, body: Any) -> Response:
    trip = (
        Trip.objects.select_for_update()
        .filter(pk=trip_id, driver_id=driver, pool_guest=False)
        .first()
    )
    if not trip:
        return Response({"detail": "Assignment not found."}, status=404)
    if action == "stop":
        index = body.get("index") if isinstance(body, dict) else None
        if type(index) is not int or not 1 <= index <= len(trip.stops):
            return Response({"detail": "Invalid stop."}, status=400)
        if index <= trip.reached:
            return Response(describe(trip))
        if trip.status != "IN_PROGRESS" or index != trip.reached + 1:
            return Response({"detail": "Confirm stops in order during the ride."}, status=409)
        trip.reached = index
        trip.save(update_fields=["reached"])
        notify(trip.rider_id, driver)
        return Response(describe(trip))
    if action == "complete" and trip.reached != len(trip.stops):
        return Response({"detail": "Confirm all stops first."}, status=409)
    before, after, kind = STEPS[action]
    if trip.status == after:
        return Response(describe(trip))
    if trip.status != before:
        return Response({"detail": "Invalid trip transition."}, status=409)
    trip.status = after
    trip.save(update_fields=["status"])
    data: dict[str, Any] = {"trip_id": str(trip.pk), "driver_id": str(driver)}
    if action == "complete":
        data.update(
            stop_count=trip.reached,
            rider_id=str(trip.rider_id),
            fare_minor=trip.fare_minor,
            currency=trip.currency,
        )
    record(trip, kind, data)
    return Response(describe(trip))


@never_cache
@api_view(["POST", "GET"])
def trips(
    request: Request, trip_id: UUID | None = None, action: str = ""
) -> Response | StreamingHttpResponse:
    scheme, _, token = request.headers.get("Authorization", "").partition(" ")
    try:
        if scheme.lower() != "bearer":
            raise ValueError
        claims = jwt.decode(
            token,
            PUBLIC_KEY,
            algorithms=["RS256"],
            issuer="identity",
            audience="trips",
            options={"require": ["sub", "exp", "iat"]},
        )
        rider = UUID(claims["sub"])
    except (jwt.InvalidTokenError, ValueError):
        return Response(
            {"detail": "Sign in again."}, status=401, headers={"WWW-Authenticate": "Bearer"}
        )
    if action == "messages" and trip_id:
        return messages(request, rider, trip_id)
    if action == "reservations":
        if request.method != "GET":
            return Response(status=405, headers={"Allow": "GET"})
        return Response(
            [
                describe(t)
                for t in Trip.objects.filter(rider_id=rider, status="SCHEDULED").order_by(
                    "scheduled_at"
                )
            ]
        )
    if action == "places":
        return planning.places(request, rider)
    if action in ("export", "performance", "demand"):
        if request.method != "GET":
            return Response(status=405)
        if action == "export":
            return planning.export(rider)
        try:
            if not approved(token):
                return Response({"detail": "Driver approval required."}, status=403)
        except OSError:
            return Response({"detail": "Identity unavailable."}, status=503)
        return demand() if action == "demand" else planning.performance(rider)
    if action and action != "availability" and request.method != "POST":
        return Response(status=405)
    if trip_id and action in ("share", "revoke"):
        return manage_share(rider, trip_id, action)
    if trip_id and action in ("review", "support"):
        return care.submit(rider, trip_id, action, request.data)
    try:
        if action == "nearby":
            point = Nearby(data=request.data)
            point.is_valid(raise_exception=True)
            candidates = set(
                positions.nearby(point.validated_data, point.validated_data["category"])
            ) - {rider}
            busy = Trip.objects.filter(
                pool_guest=False, status__in=RESERVED, driver_id__in=candidates
            )
            return Response(
                {"count": len(candidates) - busy.count(), "radius_m": positions.RADIUS_M}
            )
        if action in ("availability", "accept", "decline") or action in STEPS or action == "stop":
            category = approved(token)
            if not category:
                return Response({"detail": "Driver approval required."}, status=403)
            if action == "availability":
                return availability(request, rider, category)
            if trip_id is not None and action in ("accept", "decline"):
                decision = dispatch.respond(rider, trip_id, action == "accept")
                if decision is None:
                    return Response({"detail": "Offer unavailable."}, status=409)
                if action == "decline":
                    return Response(status=204)
                return Response(describe(decision))
            if trip_id is not None:
                return advance(rider, trip_id, action, request.data)
    except (RedisError, OSError):
        return Response({"detail": "Driver service unavailable."}, status=503)
    if trip_id is not None:
        if request.method != "POST":
            return Response(status=405, headers={"Allow": "POST"})
        if action == "cancel-series":
            return cancel_series(rider, trip_id)
        return cancel(rider, trip_id)
    if request.method == "GET":
        recent = (
            Trip.objects.select_related("review", "supportcase")
            .filter(rider_id=rider)
            .order_by("-created_at")[:50]
        )
        return Response([{**describe(trip), **care.details(trip)} for trip in recent])
    key = request.headers.get("Idempotency-Key", "")
    if action != "quote" and not re.fullmatch(r"[a-zA-Z0-9._-]{1,128}", key):
        return Response({"detail": "Provide a valid Idempotency-Key."}, status=400)
    form = Route(data=request.data)
    form.is_valid(raise_exception=True)
    route = form.validated_data
    if route.get("pool") and (
        route["category"] != "STANDARD"
        or route.get("stops")
        or route.get("scheduled_at")
        or route.get("promo")
    ):
        return Response(
            {"detail": "Pool requires a direct, immediate Standard ride without a promotion."},
            status=400,
        )
    itinerary = [route["pickup"], *route.get("stops", []), route["destination"]]
    if len({(p["lat"], p["lon"]) for p in itinerary}) != len(itinerary):
        return Response({"detail": "Use a different location for each stop."}, status=400)
    if action == "quote":
        return Response(pricing.quote(rider, route))
    try:
        return book(
            rider, key, route, request.data.get("quote") if isinstance(request.data, dict) else None
        )
    except signing.BadSignature:
        return Response(
            {"detail": "Quote expired or changed. Review the updated price."}, status=409
        )


def health(request: HttpRequest) -> JsonResponse:
    connection.ensure_connection()
    return JsonResponse({"ok": True})


urlpatterns = [
    path("trips/admin/", admin.site.urls),
    path("trips", trips),
    path("trips/<uuid:trip_id>/messages", trips, {"action": "messages"}),
    path("trips/shared", shared),
    *[
        path(f"trips/{name}", trips, {"action": name})
        for name in ("places", "export", "performance", "demand")
    ],
    path("trips/reservations", trips, {"action": "reservations"}),
    path("trips/<uuid:trip_id>/cancel-series", trips, {"action": "cancel-series"}),
    path("trips/<uuid:trip_id>/cancel", trips),
    path("trips/availability", trips, {"action": "availability"}),
    path("trips/quote", trips, {"action": "quote"}),
    path("trips/nearby", trips, {"action": "nearby"}),
    *[
        path(f"trips/<uuid:trip_id>/{step}", trips, {"action": step})
        for step in (*STEPS, "stop", "accept", "decline", "review", "support", "share", "revoke")
    ],
    path("healthz", health),
]
