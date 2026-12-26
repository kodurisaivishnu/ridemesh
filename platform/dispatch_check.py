"""Local integration check. Only provision newly created, synthetic drivers."""

import argparse
import json
import secrets
import time
import uuid
from pathlib import Path
from typing import Any

import psycopg
from confluent_kafka import Producer
from jsonschema import Draft202012Validator, FormatChecker

from rides_check import account, call

ENV = dict(line.split("=", 1) for line in Path(".env").read_text().splitlines() if "=" in line)
POINT = {"lat": 17.5 + secrets.randbelow(500) / 1000, "lon": 78.01 + secrets.randbelow(500) / 1000}
ROUTE = {"pickup": POINT, "destination": {"lat": 17.7, "lon": 78.219}}


def db(name: str) -> psycopg.Connection[tuple[Any, ...]]:
    return psycopg.connect(
        host="127.0.0.1",
        port=int(ENV["POSTGRES_PORT"]),
        dbname=name,
        user=name + "_app",
        password=ENV["SERVICE_DB_PASSWORD"],
    )


def driver_account(category: str = "STANDARD") -> dict[str, str]:
    credentials = {
        "username": "driver_" + secrets.token_hex(6),
        "password": secrets.token_urlsafe(18),
    }
    rider = call("/identity/register", 201, credentials)
    token = call("/identity/login", 200, credentials)["access"]
    call(
        "/identity/driver",
        201,
        {
            "category": category,
            "licence_ref": "DEMO-DL-TEST",
            "registration_ref": "DEMO-RC-TEST",
            "vehicle": "Demo",
            "plate": "TEST " + secrets.token_hex(3),
        },
        token,
    )
    call("/trips/availability", 403, token=token)
    with db("identity") as conn:
        conn.execute(
            """UPDATE identity_driverapplication SET status='APPROVED',
            licence_checked=true,registration_checked=true
            WHERE rider_id=%s AND status='PENDING'""",
            (rider["id"],),
        )
    return credentials


def send(token: str, position: dict[str, float] | None) -> Any:
    return call(
        "/trips/availability",
        200,
        {
            "timestamp": int(time.time() * 1000),
            "online": bool(position),
            **({"position": position} if position else {}),
        },
        token,
    )


def replay(trip_id: str, kind: str = "trip.requested") -> None:
    with db("trips") as conn:
        row = conn.execute(
            """SELECT envelope FROM trips_outbox WHERE partition_key=%s
              AND envelope->>'event_type'=%s ORDER BY event_id LIMIT 1""",
            (trip_id, kind),
        ).fetchone()
    if row is None:
        raise RuntimeError("Missing event")
    producer = Producer({"bootstrap.servers": "127.0.0.1:" + ENV["KAFKA_PORT"]})
    acks = []
    for _ in range(2):
        producer.produce(
            "trips.v1",
            key=trip_id,
            value=json.dumps(row[0]),
            on_delivery=lambda error, msg: acks.append(error),
        )
    if producer.flush(10) or acks != [None, None]:
        raise RuntimeError("Replay failed")


def exercise(driver: str, rider: str) -> None:
    sample = send(driver, {"lat": POINT["lat"] + 0.004, "lon": POINT["lon"]})["location"]
    call(
        "/trips/availability",
        409,
        {"timestamp": sample["timestamp"] - 1, "online": True, "position": POINT},
        driver,
    )
    if call("/trips/nearby", 200, POINT, rider)["count"] < 1:
        raise RuntimeError("Missing candidate")
    first = call("/trips", 202, ROUTE, rider, uuid.uuid4().hex)["trip_id"]
    second = call("/trips", 202, ROUTE, rider, uuid.uuid4().hex)["trip_id"]
    replay(first)
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        current = call("/trips/availability", 200, token=driver)["assignment"]
        if current:
            break
        time.sleep(0.3)
    else:
        raise RuntimeError("No assignment")
    trip = current["trip_id"]
    if current["status"] != "OFFERED":
        raise RuntimeError("Expected an offer before matching")
    call(f"/trips/{trip}/accept", 200, {}, driver)
    other = second if trip == first else first
    if trip not in (first, second) or sorted(
        t["status"] for t in call("/trips", 200, token=rider)
    ) != ["MATCHED", "REQUESTED"]:
        raise RuntimeError("Incorrect assignment")
    call(f"/trips/{other}/cancel", 200, {}, rider)
    call(f"/trips/{trip}/start", 409, {}, driver)
    call(f"/trips/{trip}/arrive", 403, {}, rider)
    send(driver, ROUTE["destination"])
    active = next(t for t in call("/trips", 200, token=rider) if t["trip_id"] == trip)
    if active["tracking"]["position"] != ROUTE["destination"]:
        raise RuntimeError("Tracking update missed")
    for action in ["arrive", "start", "complete"]:
        call(f"/trips/{trip}/{action}", 200, {}, driver)
        call(f"/trips/{trip}/{action}", 200, {}, driver)
    schema = json.loads(Path("contracts/events/v1.schema.json").read_text())
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    with db("trips") as conn:
        rows = conn.execute(
            """SELECT envelope FROM trips_outbox
            WHERE partition_key=%s ORDER BY event_id""",
            (trip,),
        ).fetchall()
        for row in rows:
            validator.validate(row[0])
        if [r[0]["event_type"] for r in rows] != [
            "trip.requested",
            "trip.matched",
            "trip.driver_arriving",
            "trip.started",
            "trip.completed",
        ]:
            raise RuntimeError("Unexpected trip history")
    print(
        "Approval, stale GPS, matching, replay, single assignment, tracking and completion passed."
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo-driver", action="store_true")
    parser.add_argument("--category", choices=("STANDARD", "XL"), default="STANDARD")
    args = parser.parse_args()
    credentials = driver_account(args.category if args.demo_driver else "STANDARD")
    if args.demo_driver:
        print("Local demo driver", credentials["username"])
        print("Local demo password", credentials["password"])
        return
    driver = call("/identity/login", 200, credentials)["access"]
    try:
        exercise(driver, account())
    finally:
        send(driver, None)


if __name__ == "__main__":
    main()
