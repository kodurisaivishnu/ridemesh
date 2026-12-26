"""Ingest completed trips, run due payment jobs, and deliver ordered outcomes."""

import json
import os
import signal
import time
from pathlib import Path
from tempfile import gettempdir
from typing import Any

from confluent_kafka import Consumer, KafkaException, Producer
from sqlalchemy import text

from .db import engine
from .settlement import ingest, settle


def consume(messages: list[Any]) -> None:
    with engine().begin() as conn:
        for message in messages:
            if message.error():
                raise KafkaException(message.error())
            try:
                event = json.loads(message.value() or b"")
                if event["event_type"] == "trip.completed":
                    ingest(conn, event, message.key())
            except (ValueError, KeyError, TypeError, AttributeError):
                conn.execute(
                    text("""INSERT INTO rejected_payments VALUES(:part,:offset,
                    'Invalid completion envelope') ON CONFLICT DO NOTHING"""),
                    {"part": message.partition(), "offset": message.offset()},
                )


def charge_one() -> bool:
    with engine().begin() as conn:
        p = (
            conn.execute(
                text("""SELECT * FROM payments WHERE status='PENDING'
            AND next_try<=now() ORDER BY next_try LIMIT 1 FOR UPDATE SKIP LOCKED""")
            )
            .mappings()
            .first()
        )
        if not p:
            return False
        settle(conn, dict(p))
        return True


def publish(producer: Producer) -> None:
    with engine().begin() as conn:
        rows = (
            conn.execute(
                text("""SELECT o.* FROM payment_outbox o WHERE sent_at IS NULL
            AND NOT EXISTS (SELECT 1 FROM payment_outbox older WHERE older.trip_id=o.trip_id
                AND older.sent_at IS NULL AND older.sequence<o.sequence)
            ORDER BY sequence LIMIT 100 FOR UPDATE SKIP LOCKED""")
            )
            .mappings()
            .all()
        )
        if not rows:
            return
        sent = []

        def ack(error: Any, msg: Any) -> None:
            if error is None:
                sent.append(msg.key().decode())

        for row in rows:
            producer.produce(
                "payments.v1",
                key=str(row["trip_id"]),
                value=json.dumps(row["envelope"]),
                on_delivery=ack,
            )
        producer.flush(3)
        ids = [row["sequence"] for row in rows if str(row["trip_id"]) in sent]
        if ids:
            conn.execute(
                text("UPDATE payment_outbox SET sent_at=now() WHERE sequence=ANY(:ids)"),
                {"ids": ids},
            )


def main() -> None:
    broker = os.environ["KAFKA_BROKERS"]
    consumer = Consumer(
        {
            "bootstrap.servers": broker,
            "group.id": "payments-v1",
            "auto.offset.reset": "earliest",
            "enable.auto.commit": False,
            "enable.auto.offset.store": False,
        }
    )
    producer = Producer(
        {"bootstrap.servers": broker, "enable.idempotence": True, "message.timeout.ms": 2000}
    )
    ready = Path(gettempdir()) / "payments-ready"
    ready.unlink(missing_ok=True)
    stopping = False

    def stop(*args: Any) -> None:
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    consumer.subscribe(["trips.v1"])
    try:
        while not stopping:
            messages = consumer.consume(250, timeout=0.25)
            if messages:
                consume(messages)
                for message in messages:
                    consumer.store_offsets(message=message)
                consumer.commit(asynchronous=False)
            deadline = time.monotonic() + 1
            while time.monotonic() < deadline and charge_one():
                pass
            publish(producer)
            if consumer.assignment():
                ready.touch()
    finally:
        ready.unlink(missing_ok=True)
        consumer.close()


if __name__ == "__main__":
    main()
