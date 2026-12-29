"""Local tariff and short-lived, rider-bound quotes. All money uses paise."""

from datetime import timedelta
from typing import Any
from uuid import UUID

from django.core import signing
from django.db.models import Q
from django.utils.timezone import now
from redis.exceptions import RedisError
from rest_framework.exceptions import ValidationError

from . import positions
from .models import RESERVED, Trip
from .roads import itinerary
from .tariff import discount, tariff

SALT = "ridemesh.trip.quote.v1"
LIFETIME = 60


def check_time(route: dict[str, Any]) -> None:
    when = route.get("scheduled_at")
    current = now()
    repeats = route.get("repeat_count", 1) - 1
    if repeats and not when:
        raise ValidationError({"detail": "Weekly rides require a start time."})
    if when and not current < when <= current + timedelta(days=30, weeks=-repeats):
        raise ValidationError({"detail": "Choose a future time within 30 days."})


def quote(rider: UUID, route: dict[str, Any]) -> dict[str, Any]:
    check_time(route)
    pickup = route["pickup"]
    road = itinerary(pickup, route["destination"], route.get("stops", []))
    meters = road["meters"]
    category = route.get("category", "STANDARD")
    waiting = Trip.objects.filter(
        Q(search_until__gt=now())
        | Q(search_until=None, created_at__gte=now() - timedelta(minutes=5)),
        pool=False,
        category=category,
        pickup_cell=positions.cell(pickup),
        status="REQUESTED",
    ).count()
    try:
        ids = set(positions.nearby(pickup, category)) - {rider}
        available = (
            len(ids)
            - Trip.objects.filter(pool_guest=False, status__in=RESERVED, driver_id__in=ids).count()
        )
    except RedisError:
        # No live supply signal. Never add a premium due to infrastructure failure.
        waiting = available = 0
    price, percent = tariff(meters, waiting, available)
    if route.get("pool"):
        base, percent = tariff(meters, 0, 0)
        price = (base + 1) // 2
    if category == "XL":
        price = (price * 14 + 5) // 10
    saving = discount(price, route.get("promo", ""))
    price -= saving
    signed = signing.dumps([str(rider), signed_route(route), price], salt=SALT)
    return {
        "quote": signed,
        "discount_minor": saving,
        "fare_minor": price,
        "currency": "INR",
        **road,
        "multiplier": percent / 100,
        "expires_in": LIFETIME,
    }


def signed_route(route: dict[str, Any]) -> dict[str, Any]:
    if route.get("scheduled_at"):
        return {**route, "scheduled_at": route["scheduled_at"].isoformat()}
    return route


def fare(rider: UUID, route: dict[str, Any], token: Any) -> int:
    check_time(route)
    if token is None:
        return int(quote(rider, route)["fare_minor"])
    if not isinstance(token, str) or len(token) > 2048:
        raise signing.BadSignature()
    owner, quoted, price = signing.loads(token, salt=SALT, max_age=LIFETIME)
    if owner != str(rider) or quoted != signed_route(route):
        raise signing.BadSignature()
    return int(price)
