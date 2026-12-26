"""Observe one rider session and the resulting trip events through the live gateway."""

import json
import secrets
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from confluent_kafka import Consumer, TopicPartition
from jsonschema import Draft202012Validator, FormatChecker

from rides_check import ROUTE, account, call


def check_session() -> str:
    credentials = {"username": "flow_" + uuid.uuid4().hex, "password": secrets.token_urlsafe(24)}
    call("/identity/register", 201, credentials)
    login = call("/identity/login", 200, credentials)
    old = {"refresh": login["refresh"]}
    pair = call("/identity/refresh", 200, old)
    call("/identity/refresh", 401, old)
    current = {"refresh": pair["refresh"]}
    call("/identity/logout", 204, current)
    call("/identity/refresh", 401, current)
    return str(call("/identity/login", 200, credentials)["access"])


def check_driver(token: str) -> None:
    form = {
        "licence_ref": "DEMO-DL-TEST",
        "registration_ref": "DEMO-RC-TEST",
        "vehicle": "Demo sedan",
        "plate": "DEMO " + uuid.uuid4().hex[:6],
    }
    call("/identity/driver", 401, form)
    call("/identity/driver", 201, form, token)
    call("/identity/driver", 409, form, token)
    if call("/identity/driver", 200, token=token)["status"] != "PENDING":
        raise RuntimeError("Expected pending application")


def observe(consumer: Consumer, trip_id: str) -> None:
    schema = json.loads(Path("contracts/events/v1.schema.json").read_text())
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    events: dict[str, Any] = {}
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline and len(events) < 2:
        message = consumer.poll(0.5)
        if message is None or message.key() != trip_id.encode():
            continue
        event = json.loads(message.value() or b"")
        validator.validate(event)
        if event["data"]["trip_id"] != trip_id:
            raise RuntimeError("Incorrect partition key")
        events[event["event_id"]] = event["event_type"]
    if list(events.values()) != ["trip.requested", "trip.cancelled"]:
        raise RuntimeError(f"Unexpected events {events}")


def main() -> None:
    token = check_session()
    check_driver(token)
    other = account()
    env = dict(line.split("=", 1) for line in Path(".env").read_text().splitlines() if "=" in line)
    consumer = Consumer(
        {
            "bootstrap.servers": "127.0.0.1:" + env["KAFKA_PORT"],
            "group.id": "check-" + uuid.uuid4().hex,
            "enable.auto.commit": False,
        }
    )
    try:
        partitions = consumer.list_topics("trips.v1", timeout=5).topics["trips.v1"].partitions
        start = []
        for number in partitions:
            tp = TopicPartition("trips.v1", number)
            _, high = consumer.get_watermark_offsets(tp, timeout=5)
            start.append(TopicPartition("trips.v1", number, high))
        consumer.assign(start)
        trip = call("/trips", 202, ROUTE, token, uuid.uuid4().hex)
        trip_id = trip["trip_id"]
        path = f"/trips/{trip_id}/cancel"
        call(path, 404, {}, other)
        with ThreadPoolExecutor(4) as pool:
            replies = list(pool.map(lambda _: call(path, 200, {}, token), range(4)))
        if any(t["status"] != "CANCELLED" for t in replies):
            raise RuntimeError("Cancellation failed")
        observe(consumer, trip_id)
    finally:
        consumer.close()
    print("Refresh, logout, driver review queue, cancellation and ordered delivery passed.")


if __name__ == "__main__":
    main()
