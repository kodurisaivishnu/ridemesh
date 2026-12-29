"""Run against the local gateway. Creates two synthetic riders and one booking."""

import json
import os
import secrets
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from urllib.error import HTTPError

import psycopg
from jsonschema import Draft202012Validator, FormatChecker

BASE = "http://127.0.0.1:" + str(int(os.getenv("TRAEFIK_PORT") or 8080))
ROUTE = {"pickup": {"lat": 17.385, "lon": 78.487}, "destination": {"lat": 17.42, "lon": 78.45}}


def call(
    path: str,
    expected: int,
    body: dict[str, Any] | None = None,
    token: str = "",
    key: str = "",
    match: str = "",
) -> Any:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    if match:
        headers["Trip-Match"] = match
    if key:
        headers["Idempotency-Key"] = key
    req = urllib.request.Request(  # noqa: S310
        BASE + path, json.dumps(body).encode() if body is not None else None, headers
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:  # noqa: S310
            status = resp.status
            data = resp.read()
    except HTTPError as exc:
        status = exc.code
        data = exc.read()
    if status != expected:
        raise RuntimeError(f"{path} expected {expected}, got {status}")
    return json.loads(data) if data else None


def account() -> str:
    credentials = {"username": "check_" + uuid.uuid4().hex, "password": secrets.token_urlsafe(24)}
    call("/identity/register", 201, credentials)
    call("/identity/register", 409, credentials)
    call("/identity/login", 401, {**credentials, "password": secrets.token_urlsafe(24)})
    return str(call("/identity/login", 200, credentials)["access"])


def verify_event(trip_id: str) -> None:
    env = dict(line.split("=", 1) for line in Path(".env").read_text().splitlines() if "=" in line)
    with psycopg.connect(
        host="127.0.0.1",
        port=int(env["POSTGRES_PORT"]),
        dbname="trips",
        user="trips_app",
        password=env["SERVICE_DB_PASSWORD"],
    ) as db:
        rows = db.execute(
            """
            SELECT o.envelope, e.event_id FROM trip_events e
            LEFT JOIN trips_outbox o ON e.id=o.event_id
            WHERE e.trip_id=%s AND e.event_type='trip.requested'
            """,
            (trip_id,),
        ).fetchall()
    if len(rows) != 1:
        raise RuntimeError("Expected one request event")
    envelope, event_id = rows[0]
    schema = json.loads(Path("contracts/events/v1.schema.json").read_text())
    Draft202012Validator(schema, format_checker=FormatChecker()).validate(envelope)
    if envelope["event_id"] != str(event_id) or envelope["data"]["trip_id"] != trip_id:
        raise RuntimeError("Event identity mismatch")


def main() -> None:
    call("/trips", 401)
    token = account()
    call("/trips", 401, token=token + "invalid")
    call("/trips", 400, ROUTE, token)
    key = uuid.uuid4().hex
    call("/trips", 400, {**ROUTE, "pickup": {"lat": 91, "lon": 0}}, token, key)
    with ThreadPoolExecutor(8) as pool:
        bookings = list(pool.map(lambda _: call("/trips", 202, ROUTE, token, key), range(8)))
    trip = bookings[0]
    if bookings != [trip] * 8 or call("/trips", 200, token=token) != [trip]:
        raise RuntimeError("Retry created a different trip")
    call("/trips", 409, {**ROUTE, "pickup": {"lat": 1, "lon": 1}}, token, key)
    if call("/trips", 200, token=account()) != []:
        raise RuntimeError("Trip visible to another rider")
    verify_event(trip["trip_id"])
    print("Eight requests, one trip. Authentication and rider isolation passed.")
    print(trip["trip_id"])


if __name__ == "__main__":
    main()
