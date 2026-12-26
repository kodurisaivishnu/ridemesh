"""Run inside the Trips container. Roll back all synthetic records and callbacks."""

from datetime import timedelta
from io import StringIO
from uuid import uuid4

import django

django.setup()

from django.core.management import call_command  # noqa: E402
from django.core.management.base import CommandError  # noqa: E402
from django.db import transaction  # noqa: E402
from django.utils.timezone import now  # noqa: E402

from trips.dispatch import activate_due  # noqa: E402
from trips.models import Trip  # noqa: E402


def main() -> None:
    with transaction.atomic():
        current = now()
        trips = [
            Trip.objects.create(
                rider_id=uuid4(),
                request_key=uuid4().hex,
                scheduled_at=current + timedelta(minutes=minutes),
                pickup={"lat": 17.4, "lon": 78.44},
                destination={"lat": 17.42, "lon": 78.49},
                status="SCHEDULED",
                dispatch_ready=True,
                currency="INR",
                fare_minor=5000,
            )
            for minutes in (-6, -1, 10)
        ]
        report = StringIO()
        try:
            call_command("ride_health", stdout=report)
        except CommandError:
            if "overdue schedules = 0" in report.getvalue():
                raise RuntimeError("Monitor missed overdue ride") from None
        else:
            raise RuntimeError("Monitor did not detect stalled dispatch")
        activate_due()
        activate_due()
        for trip in trips:
            trip.refresh_from_db()
        late, active, future = trips
        if (
            late.dispatch_ready
            or late.status != "REQUESTED"
            or not late.search_until
            or late.search_until >= current
        ):
            raise RuntimeError("Late ride reactivated after window closed")
        if (
            active.status != "REQUESTED"
            or not active.dispatch_ready
            or active.search_until != current + timedelta(minutes=4)
        ):
            raise RuntimeError("Partial search window not preserved")
        if future.status != "SCHEDULED":
            raise RuntimeError("Early dispatch")
        transaction.set_rollback(True)
    print("Stall detection, missed window, partial window and future scheduling passed.")


if __name__ == "__main__":
    main()
