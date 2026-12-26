from typing import Any

from .live import notify
from .models import Outbox, Trip, TripEvent


def record(trip: Trip, kind: str, payload: dict[str, Any]) -> None:
    # A caller creates the trip or holds its row lock throughout the transition.
    sequence = TripEvent.objects.filter(trip=trip).count() + 1 if kind != "trip.requested" else 1
    notify(trip.rider_id, trip.driver_id)
    event = TripEvent.objects.create(trip=trip, sequence=sequence, event_type=kind, payload=payload)
    Outbox.objects.create(
        event=event,
        partition_key=trip.id,
        topic="trips.v1",
        envelope={
            "event_id": str(event.event_id),
            "event_type": event.event_type,
            "schema_version": 1,
            "occurred_at": event.occurred_at.isoformat().replace("+00:00", "Z"),
            "data": payload,
        },
    )
