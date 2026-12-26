from datetime import timedelta
from typing import Any

from django.core.management.base import BaseCommand, CommandError
from django.utils.timezone import now

from trips.models import Outbox, Trip


class Command(BaseCommand):
    help = "Check for overdue scheduled trips, stalled deliveries and expired offers."

    def handle(self, *args: Any, **options: Any) -> None:
        cutoff = now() - timedelta(seconds=60)
        counts = {
            "overdue schedules": Trip.objects.filter(
                status="SCHEDULED", scheduled_at__lt=cutoff
            ).count(),
            "stalled events": Outbox.objects.filter(
                sent_at=None, event__occurred_at__lt=cutoff
            ).count(),
            "expired offers": Trip.objects.filter(status="OFFERED", offer_until__lt=cutoff).count(),
        }
        for name, count in counts.items():
            self.stdout.write(f"{name} = {count}")
        if any(counts.values()):
            raise CommandError("Ride processing delayed. Inspect relay and dispatch logs.")
