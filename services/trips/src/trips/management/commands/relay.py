"""One bounded delivery attempt per trip. Retry unacknowledged records with stable IDs."""

import json
import logging
import os
import time
from typing import Any

from confluent_kafka import Producer
from django.core.management.base import BaseCommand
from django.db import DatabaseError, close_old_connections, transaction
from django.db.models import Exists, OuterRef
from django.utils.timezone import now

from trips.models import Outbox

log = logging.getLogger(__name__)


@transaction.atomic
def deliver(producer: Producer) -> int:
    pending = Outbox.objects.filter(sent_at__isnull=True)
    earlier = pending.filter(
        partition_key=OuterRef("partition_key"), event__sequence__lt=OuterRef("event__sequence")
    )
    rows = list(
        pending.filter(~Exists(earlier))
        .order_by("event_id")
        .select_for_update(skip_locked=True, of=("self",))[:100]
    )
    if not rows:
        return 0

    acknowledged = []

    def callback(error: Any, message: Any) -> None:
        if error is None:
            acknowledged.append(message.key().decode())
        else:
            log.warning("Delivery failed: %s", error)

    for row in rows:
        producer.produce(
            row.topic,
            key=str(row.partition_key),
            value=json.dumps(row.envelope),
            on_delivery=callback,
        )
    producer.flush(3)
    # Only one row per trip in this batch. Limit updates to the locked rows.
    ids = [row.pk for row in rows if str(row.partition_key) in acknowledged]
    if ids:
        Outbox.objects.filter(pk__in=ids).update(sent_at=now())
    return len(ids)


class Command(BaseCommand):
    help = "Publish pending trip events to the Kafka-compatible broker."

    def handle(self, *args: Any, **options: Any) -> None:
        producer = Producer(
            {
                "bootstrap.servers": os.environ["KAFKA_BROKERS"],
                "enable.idempotence": True,
                "acks": "all",
                "message.timeout.ms": 2000,
            }
        )
        while True:
            close_old_connections()
            try:
                if not deliver(producer):
                    time.sleep(0.25)
            except (DatabaseError, BufferError):
                log.exception("Relay temporarily unavailable")
                time.sleep(2)
