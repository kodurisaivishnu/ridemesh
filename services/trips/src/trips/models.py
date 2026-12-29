from __future__ import annotations

import uuid
from datetime import datetime

from django.db import models

ACTIVE = ("MATCHED", "DRIVER_ARRIVING", "IN_PROGRESS")


RESERVED = ("OFFERED", *ACTIVE)


class Trip(models.Model):
    series_id: models.UUIDField[uuid.UUID | None, uuid.UUID | None] = models.UUIDField(
        null=True, db_index=True
    )
    repeat_count: models.PositiveSmallIntegerField[int, int] = models.PositiveSmallIntegerField(
        default=1
    )
    series_index: models.PositiveSmallIntegerField[int, int] = models.PositiveSmallIntegerField(
        default=1
    )
    pool: models.BooleanField[bool, bool] = models.BooleanField(default=False)
    peer: models.UUIDField[uuid.UUID | None, uuid.UUID | None] = models.UUIDField(
        null=True, unique=True
    )
    pool_guest: models.BooleanField[bool, bool] = models.BooleanField(default=False)
    stops = models.JSONField(default=list)
    reached: models.PositiveSmallIntegerField[int, int] = models.PositiveSmallIntegerField(
        default=0
    )
    risk_reason: models.CharField[str, str] = models.CharField(
        max_length=60, default="", blank=True
    )
    risk_reviewed: models.BooleanField[bool, bool] = models.BooleanField(default=False)

    category: models.CharField[str, str] = models.CharField(max_length=10, default="STANDARD")
    share_key: models.UUIDField[uuid.UUID | None, uuid.UUID | None] = models.UUIDField(
        null=True, editable=False
    )

    scheduled_at: models.DateTimeField[datetime | None, datetime | None] = models.DateTimeField(
        null=True, db_index=True
    )
    promo: models.CharField[str, str] = models.CharField(max_length=10, default="", blank=True)
    payment_status: models.CharField[str, str] = models.CharField(max_length=12, default="")
    offer_until: models.DateTimeField[datetime | None, datetime | None] = models.DateTimeField(
        null=True
    )
    excluded = models.JSONField(default=list)
    search_until: models.DateTimeField[datetime | None, datetime | None] = models.DateTimeField(
        null=True
    )
    pickup_cell: models.CharField[str, str] = models.CharField(
        max_length=16, default="", db_index=True
    )

    driver_id: models.UUIDField[uuid.UUID | None, uuid.UUID | None] = models.UUIDField(null=True)
    dispatch_ready: models.BooleanField[bool, bool] = models.BooleanField(default=False)
    matched_at: models.DateTimeField[datetime | None, datetime | None] = models.DateTimeField(
        null=True
    )

    id: models.UUIDField[uuid.UUID, uuid.UUID] = models.UUIDField(
        primary_key=True, default=uuid.uuid4, editable=False
    )
    rider_id: models.UUIDField[uuid.UUID, uuid.UUID] = models.UUIDField()
    request_key: models.CharField[str, str] = models.CharField(max_length=128)
    pickup = models.JSONField()
    destination = models.JSONField()
    fare_minor: models.PositiveIntegerField[int, int] = models.PositiveIntegerField()
    currency: models.CharField[str, str] = models.CharField(max_length=3)
    status: models.CharField[str, str] = models.CharField(max_length=24, default="REQUESTED")
    created_at: models.DateTimeField[datetime, datetime] = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["driver_id"],
                condition=models.Q(status__in=RESERVED, pool_guest=False),
                name="one_active_trip_per_driver",
            ),
            models.UniqueConstraint(fields=["rider_id", "request_key"], name="rider_request"),
        ]
        indexes = [models.Index(fields=["rider_id", "-created_at"])]


class TripEvent(models.Model):
    event_id: models.UUIDField[uuid.UUID, uuid.UUID] = models.UUIDField(
        default=uuid.uuid4, unique=True
    )
    trip: models.ForeignKey[Trip, Trip] = models.ForeignKey(Trip, on_delete=models.PROTECT)
    sequence: models.PositiveIntegerField[int, int] = models.PositiveIntegerField()
    event_type: models.CharField[str, str] = models.CharField(max_length=64)
    occurred_at: models.DateTimeField[datetime, datetime] = models.DateTimeField(auto_now_add=True)
    payload = models.JSONField()

    class Meta:
        db_table = "trip_events"
        constraints = [models.UniqueConstraint(fields=["trip", "sequence"], name="trip_sequence")]


class Outbox(models.Model):
    event: models.OneToOneField[TripEvent, TripEvent] = models.OneToOneField(
        TripEvent, on_delete=models.PROTECT, primary_key=True
    )
    topic: models.CharField[str, str] = models.CharField(max_length=128)
    partition_key: models.UUIDField[uuid.UUID, uuid.UUID] = models.UUIDField()
    envelope = models.JSONField()
    sent_at: models.DateTimeField[datetime | None, datetime | None] = models.DateTimeField(
        null=True
    )

    class Meta:
        indexes = [
            models.Index(
                fields=["partition_key", "event"],
                condition=models.Q(sent_at__isnull=True),
                name="pending_trip_events",
            )
        ]


class Receipt(models.Model):
    event_id: models.UUIDField[uuid.UUID, uuid.UUID] = models.UUIDField(primary_key=True)
    received_at: models.DateTimeField[datetime, datetime] = models.DateTimeField(auto_now_add=True)


class RejectedRecord(models.Model):
    partition: models.IntegerField[int, int] = models.IntegerField()
    offset: models.BigIntegerField[int, int] = models.BigIntegerField()
    reason: models.CharField[str, str] = models.CharField(max_length=120)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["partition", "offset"], name="bad_record")]


class Review(models.Model):
    trip: models.OneToOneField[Trip, Trip] = models.OneToOneField(Trip, on_delete=models.PROTECT)
    stars: models.PositiveSmallIntegerField[int, int] = models.PositiveSmallIntegerField()
    comment: models.CharField[str, str] = models.CharField(max_length=500, blank=True)
    created_at: models.DateTimeField[datetime, datetime] = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(stars__range=(1, 5)), name="review_stars")
        ]


class SupportCase(models.Model):
    trip: models.OneToOneField[Trip, Trip] = models.OneToOneField(Trip, on_delete=models.PROTECT)
    category: models.CharField[str, str] = models.CharField(
        max_length=20,
        choices=[("FARE", "Fare dispute"), ("SERVICE", "Ride experience"), ("LOST", "Lost item")],
    )
    message: models.CharField[str, str] = models.CharField(max_length=1000)
    reply: models.CharField[str, str] = models.CharField(max_length=1000, blank=True)
    created_at: models.DateTimeField[datetime, datetime] = models.DateTimeField(auto_now_add=True)
    resolved_at: models.DateTimeField[datetime | None, datetime | None] = models.DateTimeField(
        null=True, blank=True
    )


class SavedPlace(models.Model):
    rider_id: models.UUIDField[uuid.UUID, uuid.UUID] = models.UUIDField()
    slot: models.CharField[str, str] = models.CharField(max_length=4)
    landmark: models.CharField[str, str] = models.CharField(max_length=40)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["rider_id", "slot"], name="rider_place_slot")
        ]


class TripMessage(models.Model):
    trip: models.ForeignKey[Trip, Trip] = models.ForeignKey(Trip, on_delete=models.CASCADE)
    sender: models.UUIDField[uuid.UUID, uuid.UUID] = models.UUIDField()
    request_id: models.UUIDField[uuid.UUID, uuid.UUID] = models.UUIDField()
    body: models.CharField[str, str] = models.CharField(max_length=500)
    sent_at: models.DateTimeField[datetime, datetime] = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["trip", "sender", "request_id"], name="unique_trip_message"
            )
        ]
