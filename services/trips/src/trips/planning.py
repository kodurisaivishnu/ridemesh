import csv
import json
from collections.abc import Iterator
from typing import Any
from uuid import UUID

from django.db.models import Avg, Count, Q, Sum
from django.http import StreamingHttpResponse
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response

from .models import SavedPlace, Trip

LANDMARKS = ("Charminar", "Hussain Sagar", "HITEC City", "Gachibowli", "Secunderabad Station")


class Shortcut(serializers.Serializer[dict[str, Any]]):
    slot = serializers.ChoiceField(choices=("Home", "Work"))
    landmark = serializers.ChoiceField(choices=LANDMARKS, allow_null=True)


def places(request: Request, rider: UUID) -> Response:
    if request.method == "POST":
        form = Shortcut(data=request.data)
        form.is_valid(raise_exception=True)
        data = form.validated_data
        if data["landmark"] is None:
            SavedPlace.objects.filter(rider_id=rider, slot=data["slot"]).delete()
        else:
            SavedPlace.objects.update_or_create(
                rider_id=rider, slot=data["slot"], defaults={"landmark": data["landmark"]}
            )
    return Response(dict(SavedPlace.objects.filter(rider_id=rider).values_list("slot", "landmark")))


def performance(driver: UUID) -> Response:
    return Response(
        Trip.objects.filter(driver_id=driver, status="COMPLETED").aggregate(
            completed=Count("pk"),
            gross_minor=Sum("fare_minor", default=0),
            average_minor=Avg("fare_minor"),
            refunded=Count("pk", filter=Q(payment_status="REFUNDED")),
            scheduled=Count("pk", filter=Q(scheduled_at__isnull=False)),
        )
    )


class Echo:
    def write(self, value: str) -> str:
        return value


def rows(rider: UUID) -> Iterator[str]:
    writer = csv.writer(Echo())
    yield writer.writerow(
        [
            "trip_id",
            "booked_utc",
            "scheduled_utc",
            "status",
            "pickup_lat",
            "pickup_lon",
            "destination_lat",
            "destination_lon",
            "promo",
            "fare_minor",
            "currency",
            "payment_status",
            "stops_json",
            "reached",
        ]
    )
    for trip in (
        Trip.objects.filter(rider_id=rider).order_by("-created_at").iterator(chunk_size=500)
    ):
        yield writer.writerow(
            [
                str(trip.id),
                trip.created_at.isoformat(),
                trip.scheduled_at.isoformat() if trip.scheduled_at else "",
                trip.status,
                trip.pickup["lat"],
                trip.pickup["lon"],
                trip.destination["lat"],
                trip.destination["lon"],
                trip.promo,
                trip.fare_minor,
                trip.currency,
                trip.payment_status or ("PENDING" if trip.status == "COMPLETED" else ""),
                json.dumps(trip.stops),
                trip.reached,
            ]
        )


def export(rider: UUID) -> StreamingHttpResponse:
    return StreamingHttpResponse(
        rows(rider),
        content_type="text/csv",
        headers={
            "Content-Disposition": 'attachment; filename="ridemesh-rides.csv"',
            "Cache-Control": "private, no-store",
        },
    )
