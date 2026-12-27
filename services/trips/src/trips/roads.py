"""Local OSRM route snapshot. Attribution and license in docs/design/mobility.md."""

import json
from datetime import timedelta
from itertools import pairwise
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .models import Trip

from .positions import Position, distance

ROADS: dict[str, dict[str, Any]] = json.loads(Path(__file__).with_name("roads.json").read_text())


def directions(a: Position, b: Position) -> dict[str, Any]:
    key = f"{a['lon']},{a['lat']};{b['lon']},{b['lat']}"
    if key in ROADS:
        return ROADS[key]
    return {"meters": round(distance(a, b)), "seconds": None, "line": []}


def itinerary(a: Position, b: Position, stops: list[Position]) -> dict[str, Any]:
    if not stops:
        return directions(a, b)
    points = [a, *stops, b]
    legs = [directions(x, y) for x, y in pairwise(points)]
    known = all(leg["seconds"] is not None for leg in legs)
    return {
        "meters": sum(leg["meters"] for leg in legs),
        "seconds": sum(leg["seconds"] for leg in legs) if known else None,
        "line": [point for leg in legs for point in leg["line"]] if known else [],
        "stops": stops,
    }


def trip_road(trip: "Trip") -> dict[str, Any]:
    from .models import TripEvent

    route = itinerary(trip.pickup, trip.destination, trip.stops)
    if trip.status == "IN_PROGRESS" and route["seconds"]:
        start = (
            TripEvent.objects.filter(trip=trip, event_type="trip.started")
            .values_list("occurred_at", flat=True)
            .first()
        )
        if start:
            return {
                **route,
                "arrival_at": (start + timedelta(seconds=route["seconds"])).isoformat(),
            }
    return route
