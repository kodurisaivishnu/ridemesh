import logging
import os
import signal
import time
from pathlib import Path
from tempfile import gettempdir
from typing import Any

from confluent_kafka import Consumer, KafkaException
from django.core.management.base import BaseCommand
from django.db import close_old_connections
from redis.exceptions import RedisError

from trips.dispatch import apply_payments, ingest, match

log = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Consume booking events and match available drivers."

    def handle(self, *args: Any, **options: Any) -> None:
        stopping = False

        def shutdown(*args: Any) -> None:
            nonlocal stopping
            stopping = True

        signal.signal(signal.SIGTERM, shutdown)
        ready = Path(gettempdir()) / "dispatch-ready"
        ready.unlink(missing_ok=True)
        consumer = Consumer(
            {
                "bootstrap.servers": os.environ["KAFKA_BROKERS"],
                "group.id": "dispatch-v1",
                "auto.offset.reset": "earliest",
                "enable.auto.commit": False,
                "enable.auto.offset.store": False,
            }
        )
        consumer.subscribe(["trips.v1", "payments.v1"])
        next_match = 0.0
        try:
            while not stopping:
                close_old_connections()
                messages = consumer.consume(250, timeout=0.4)
                for message in messages:
                    if message.error():
                        raise KafkaException(message.error())
                if messages:
                    ingest([m for m in messages if m.topic() == "trips.v1"])
                    apply_payments([m for m in messages if m.topic() == "payments.v1"])
                    for message in messages:
                        consumer.store_offsets(message=message)
                    consumer.commit(asynchronous=False)
                if time.monotonic() >= next_match:
                    try:
                        match()
                    except RedisError:
                        log.exception("Redis unavailable. Will retry pending requests.")
                    if consumer.assignment():
                        ready.touch()
                    next_match = time.monotonic() + 0.6
        finally:
            ready.unlink(missing_ok=True)
            consumer.close()
