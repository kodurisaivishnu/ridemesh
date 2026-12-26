"""Verify a booking committed during a broker outage survives recovery."""

import sys
import time
import uuid

from dispatch_check import db, replay
from rides_check import account, call

ROUTE = {"pickup": {"lat": 32.1, "lon": 45.12}, "destination": {"lat": 32.2, "lon": 45.14}}


def state(trip_id: str) -> tuple[bool, bool, int]:
    with db("trips") as conn:
        row = conn.execute(
            """
            SELECT o.sent_at IS NOT NULL,t.dispatch_ready,count(r.event_id)
            FROM trips_trip t JOIN trip_events e ON e.trip_id=t.id
            JOIN trips_outbox o ON o.event_id=e.id
            LEFT JOIN trips_receipt r ON r.event_id=e.event_id
            WHERE t.id=%s AND e.sequence=1
            GROUP BY o.sent_at,t.dispatch_ready
        """,
            (trip_id,),
        ).fetchone()
    if not row:
        raise RuntimeError("Missing request")
    return bool(row[0]), bool(row[1]), int(row[2])


def main() -> None:
    if len(sys.argv) == 1:
        trip = call("/trips", 202, ROUTE, account(), uuid.uuid4().hex)
        time.sleep(4)
        if state(trip["trip_id"]) != (False, False, 0):
            raise RuntimeError("Expected a pending event during the outage")
        print(trip["trip_id"])
        return
    trip_id = str(uuid.UUID(sys.argv[1]))
    deadline = time.monotonic() + 60
    while state(trip_id) != (True, True, 1):
        if time.monotonic() > deadline:
            raise RuntimeError("Delivery did not recover")
        time.sleep(0.5)
    replay(trip_id)
    time.sleep(3)
    if state(trip_id) != (True, True, 1):
        raise RuntimeError("Duplicate handling failed")
    print("Recovered one pending trip, acknowledged delivery and retained one inbox receipt.")


if __name__ == "__main__":
    main()
