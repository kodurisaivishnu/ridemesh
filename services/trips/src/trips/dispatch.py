"""Durable inbox and atomic driver offers."""

import json
from datetime import timedelta
from typing import Any
from uuid import UUID

from django.db import IntegrityError, transaction
from django.db.models import Count, F
from django.utils.timezone import now

from . import positions
from .events import record
from .live import notify
from .models import RESERVED, Receipt, RejectedRecord, Trip, TripEvent
from .pooling import mirror, pair_waiting

WINDOW = timedelta(minutes=5)


@transaction.atomic
def ingest(messages: list[Any]) -> None:
    ids = set()
    for message in messages:
        try:
            event = json.loads(message.value() or b"")
            if not isinstance(event, dict) or event.get("schema_version") != 1:
                raise ValueError
            event_id = UUID(str(event["event_id"]))
            trip = UUID(str(event["data"]["trip_id"]))
            if message.key() != str(trip).encode() or not isinstance(event["event_type"], str):
                raise ValueError
            if event["event_type"] == "trip.requested":
                ids.add((event_id, trip, message.partition(), message.offset()))
        except (ValueError, KeyError, TypeError):
            RejectedRecord.objects.get_or_create(
                partition=message.partition(),
                offset=message.offset(),
                defaults={"reason": "Invalid trip envelope"},
            )
    if not ids:
        return
    # Dispatch only local committed requests. Never trust a replay's route or rider.
    existing = dict(
        TripEvent.objects.filter(
            event_id__in=[item[0] for item in ids], event_type="trip.requested"
        ).values_list("event_id", "trip_id")
    )
    seen = set(Receipt.objects.filter(pk__in=existing).values_list("pk", flat=True))
    fresh = {}
    for eid, tid, partition, offset in ids:
        if existing.get(eid) != tid:
            RejectedRecord.objects.get_or_create(
                partition=partition, offset=offset, defaults={"reason": "Unknown request"}
            )
        elif eid not in seen:
            fresh[eid] = tid
    Receipt.objects.bulk_create([Receipt(event_id=eid) for eid in fresh], ignore_conflicts=True)
    Trip.objects.filter(pk__in=fresh.values(), status="SCHEDULED").update(dispatch_ready=True)
    Trip.objects.filter(
        pk__in=fresh.values(), status="REQUESTED", created_at__gte=now() - WINDOW
    ).update(dispatch_ready=True, search_until=F("created_at") + WINDOW)


@transaction.atomic
def offer(trip_id: UUID, driver: UUID) -> bool:
    trip = (
        Trip.objects.select_for_update()
        .filter(pk=trip_id, status="REQUESTED", dispatch_ready=True, search_until__gt=now())
        .first()
    )
    if (
        not trip
        or (trip.pool and not trip.peer)
        or driver == trip.rider_id
        or str(driver) in trip.excluded
    ):
        return False
    sample = positions.position(driver)
    if (
        not sample
        or sample.get("category", "STANDARD") != trip.category
        or positions.distance(trip.pickup, sample["position"]) > positions.RADIUS_M
    ):
        return False
    trip.driver_id = driver
    trip.status = "OFFERED"
    trip.offer_until = now() + timedelta(seconds=15)
    trip.dispatch_ready = False
    trip.save(update_fields=["status", "driver_id", "offer_until", "dispatch_ready"])
    mirror(trip)
    notify(trip.rider_id, driver)
    return True


def release(trip: Trip) -> None:
    """Called under the trip row lock. Never offer twice to the same driver."""
    previous = trip.driver_id
    accepted = trip.status != "OFFERED"
    trip.excluded = [*trip.excluded, str(previous)]
    trip.share_key = None
    trip.driver_id = None
    trip.status = "REQUESTED"
    trip.offer_until = None
    trip.matched_at = None
    trip.dispatch_ready = True
    if accepted:
        trip.search_until = now() + WINDOW
    trip.save()
    if accepted:
        record(trip, "trip.requeued", {"trip_id": str(trip.id), "driver_id": str(previous)})
    else:
        mirror(trip)
    notify(trip.rider_id, previous)


@transaction.atomic
def respond(driver: UUID, trip_id: UUID, accept: bool) -> Trip | None:
    trip = (
        Trip.objects.select_for_update()
        .filter(pk=trip_id, driver_id=driver, pool_guest=False)
        .first()
    )
    if not trip:
        return None
    if accept and trip.status == "MATCHED":
        return trip
    if trip.status != "OFFERED":
        return None
    if not trip.offer_until or trip.offer_until <= now() or not positions.position(driver):
        release(trip)
        return None
    if not accept:
        release(trip)
        return trip
    trip.status = "MATCHED"
    trip.offer_until = None
    trip.matched_at = now()
    trip.save(update_fields=["status", "matched_at", "offer_until"])
    record(trip, "trip.matched", {"trip_id": str(trip.id), "driver_id": str(driver)})
    return trip


def expire() -> None:
    pending = Trip.objects.filter(
        pool_guest=False, status__in=["OFFERED", "MATCHED", "DRIVER_ARRIVING"]
    )
    for item in pending.only("id", "driver_id", "offer_until"):
        if (
            item.driver_id
            and (not item.offer_until or item.offer_until > now())
            and positions.position(item.driver_id)
        ):
            continue
        with transaction.atomic():
            trip = pending.select_for_update().filter(pk=item.pk, driver_id=item.driver_id).first()
            if (
                trip
                and trip.driver_id
                and (
                    (trip.offer_until and trip.offer_until <= now())
                    or not positions.position(trip.driver_id)
                )
            ):
                release(trip)


@transaction.atomic
def activate_due() -> None:
    current = now()
    due = (
        Trip.objects.select_for_update(skip_locked=True)
        .filter(status="SCHEDULED", dispatch_ready=True, scheduled_at__lte=current)
        .order_by("scheduled_at")[:100]
    )
    for trip in due:
        if trip.scheduled_at is None:
            continue
        trip.search_until = trip.scheduled_at + WINDOW
        trip.status = "REQUESTED"
        trip.dispatch_ready = trip.search_until > current
        trip.save(update_fields=["status", "dispatch_ready", "search_until"])
        notify(trip.rider_id)


def match() -> None:
    activate_due()
    expire()
    pair_waiting()
    waiting = (
        Trip.objects.filter(status="REQUESTED", dispatch_ready=True, search_until__gt=now())
        .exclude(pool=True, peer=None)
        .order_by("created_at")
    )
    if not waiting.exists():
        return
    workload = {
        row["driver_id"]: row["rides"]
        for row in Trip.objects.filter(
            status="COMPLETED", pool_guest=False, matched_at__gte=now() - timedelta(hours=1)
        )
        .values("driver_id")
        .annotate(rides=Count("pk"))
    }
    busy = set(Trip.objects.filter(status__in=RESERVED).values_list("driver_id", flat=True))
    cache: dict[tuple[float, float, str], list[UUID]] = {}
    for trip in waiting.only("id", "pickup", "rider_id", "excluded", "category").iterator():
        key = (trip.pickup["lat"], trip.pickup["lon"], trip.category)
        if key not in cache:
            cache[key] = positions.nearby(trip.pickup, trip.category, workload)
        for driver in cache[key]:
            if driver in busy or driver == trip.rider_id or str(driver) in trip.excluded:
                continue
            try:
                if offer(trip.pk, driver):
                    busy.add(driver)
                    break
            except IntegrityError:
                if not Trip.objects.filter(status__in=RESERVED, driver_id=driver).exists():
                    raise
                busy.add(driver)


@transaction.atomic
def apply_payments(messages: list[Any]) -> None:
    """Apply outcomes monotonically. Replays cannot undo a refund or a capture."""
    transitions = {
        "payment.failed": ("FAILED", [""]),
        "payment.captured": ("CAPTURED", ["", "FAILED"]),
        "payment.refunded": ("REFUNDED", ["", "FAILED", "CAPTURED"]),
    }
    for message in messages:
        try:
            event = json.loads(message.value() or b"")
            state, allowed = transitions[event["event_type"]]
            data = event["data"]
            key = UUID(data["trip_id"])
            if event["schema_version"] != 1 or message.key() != str(key).encode():
                continue
            trip = (
                Trip.objects.select_for_update()
                .filter(pk=key, status="COMPLETED", payment_status__in=allowed)
                .first()
            )
            if not trip:
                continue
            if state != "FAILED" and (
                data["amount_minor"] != trip.fare_minor or data["currency"] != trip.currency
            ):
                continue
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
        trip.payment_status = state
        trip.save(update_fields=["payment_status"])
        notify(trip.rider_id, trip.driver_id)
