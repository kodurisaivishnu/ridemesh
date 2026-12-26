"""Exercise routing, timed responses, re-offers and live messages through Traefik."""

import time
import uuid
from typing import Any

from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect

from dispatch_check import POINT, ROUTE, db, driver_account, send
from rides_check import BASE, account, call

LIVE = BASE.replace("http://", "ws://") + "/live"


def wait_offer(token: str, trip_id: str) -> None:
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        offer = call("/trips/availability", 200, token=token)["assignment"]
        if offer and offer["trip_id"] == trip_id and offer["status"] == "OFFERED":
            return
        time.sleep(0.25)
    raise RuntimeError("No offer for the expected driver")


def request(rider: str, quote: dict[str, Any]) -> str:
    key = uuid.uuid4().hex
    trip = call("/trips", 202, {**ROUTE, "quote": quote["quote"]}, rider, key)
    if trip["fare_minor"] != quote["fare_minor"]:
        raise RuntimeError("Fare changed")
    return str(trip["trip_id"])


def check_pricing(rider: str) -> None:
    initial = call("/trips/quote", 200, ROUTE, rider)
    open_trip = request(rider, initial)
    try:
        raised = call("/trips/quote", 200, ROUTE, rider)
        if (
            raised["multiplier"] <= initial["multiplier"]
            or raised["fare_minor"] <= initial["fare_minor"]
        ):
            raise RuntimeError("Expected demand to increase the price")
        locked = request(rider, initial)
        call(f"/trips/{locked}/cancel", 200, {}, rider)
    finally:
        call(f"/trips/{open_trip}/cancel", 200, {}, rider)
    print("Higher local demand raised the next quote while the previous quote stayed valid.")


def exercise(rider: str, first: str, second: str) -> None:
    with connect(LIVE) as ws:
        ws.send("invalid")
        try:
            ws.recv(timeout=5)
        except ConnectionClosed as exc:
            if not exc.rcvd or exc.rcvd.code != 4401:
                raise
        else:
            raise RuntimeError("Expected token rejection")
    with connect(LIVE) as ws:
        ws.send(first)
        if ws.recv(timeout=5) != "ready":
            raise RuntimeError("Missing socket subscription")
        quote = call("/trips/quote", 200, ROUTE, rider)
        call("/trips", 409, {**ROUTE, "quote": quote["quote"]}, second, uuid.uuid4().hex)
        trip = request(rider, quote)
        if ws.recv(timeout=10) != "refresh":
            raise RuntimeError("Missing notification")
        wait_offer(first, trip)
        call(f"/trips/{trip}/accept", 409, {}, second)
        call(f"/trips/{trip}/decline", 204, {}, first)
        wait_offer(second, trip)
        call(f"/trips/{trip}/accept", 409, {}, first)
        call(f"/trips/{trip}/accept", 200, {}, second)
        call(f"/trips/{trip}/cancel", 200, {}, rider)
    print("Token rejection, offer notification, fare lock, decline and reassignment passed.")
    trip = request(rider, quote)
    wait_offer(first, trip)
    call(f"/trips/{trip}/accept", 200, {}, first)
    send(first, None)
    wait_offer(second, trip)
    call(f"/trips/{trip}/accept", 200, {}, second)
    call(f"/trips/{trip}/cancel", 200, {}, rider)
    with db("trips") as conn:
        kinds = conn.execute(
            "SELECT event_type FROM trip_events WHERE trip_id=%s ORDER BY sequence", (trip,)
        ).fetchall()
        if [row[0] for row in kinds] != [
            "trip.requested",
            "trip.matched",
            "trip.requeued",
            "trip.matched",
            "trip.cancelled",
        ]:
            raise RuntimeError("Unexpected reassignment history")
    print("Pre-pickup disconnect and durable reassignment history passed.")
    send(first, POINT)
    trip = request(rider, call("/trips/quote", 200, ROUTE, rider))
    wait_offer(first, trip)
    # Both drivers keep reporting positions. Let the offer itself expire.
    for _ in range(4):
        time.sleep(4)
        send(first, POINT)
        send(second, {"lat": POINT["lat"] + 0.007, "lon": POINT["lon"]})
    wait_offer(second, trip)
    call(f"/trips/{trip}/accept", 409, {}, first)
    call(f"/trips/{trip}/accept", 200, {}, second)
    call(f"/trips/{trip}/cancel", 200, {}, rider)
    print("Offer timeout, late acceptance rejection and replacement passed.")


def main() -> None:
    rider = account()
    check_pricing(rider)
    first, second = [call("/identity/login", 200, driver_account())["access"] for _ in range(2)]
    try:
        send(first, POINT)
        send(second, {"lat": POINT["lat"] + 0.007, "lon": POINT["lon"]})
        exercise(rider, first, second)
    finally:
        send(first, None)
        send(second, None)


if __name__ == "__main__":
    main()
