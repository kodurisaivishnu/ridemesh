"""Aggregate half-hour demand for public landmarks only."""

from datetime import timedelta
from typing import Any

from django.db.models import Count, Q
from django.utils.timezone import now
from rest_framework.response import Response

from .forecast import forecast
from .models import Trip
from .planning import LANDMARKS

POINTS = (
    (17.3616, 78.4747),
    (17.4239, 78.4738),
    (17.4435, 78.3772),
    (17.4401, 78.3489),
    (17.4345, 78.5011),
)


def demand() -> Response:
    end = now()
    window = timedelta(minutes=30)
    first = Trip.objects.order_by("created_at").values_list("created_at", flat=True).first()
    days = [
        end - timedelta(days=i) for i in range(1, 8) if first and first <= end - timedelta(days=i)
    ]
    points = [{"lat": lat, "lon": lon} for lat, lon in POINTS]
    counts: dict[str, Any] = {}
    for i, start in enumerate([end - window, end - 2 * window, *days]):
        counts[f"n{i}"] = Count(
            "pk", filter=Q(created_at__gte=start, created_at__lt=start + window)
        )
    rows = (
        Trip.objects.filter(created_at__gte=end - timedelta(days=7), pickup__in=points)
        .values("pickup")
        .annotate(**counts)
    )
    totals = {tuple(row["pickup"][k] for k in ("lat", "lon")): row for row in rows}
    zones = []
    for name, point in zip(LANDMARKS, POINTS, strict=True):
        row = totals.get(point, {})
        recent = row.get("n0", 0)
        history = [row.get(f"n{i + 2}", 0) for i in range(len(days))]
        zones.append(
            {
                "name": name,
                "recent": recent,
                "forecast": forecast(recent, row.get("n1", 0), history),
            }
        )
    return Response({"as_of": end, "history_days": len(days), "zones": zones})
