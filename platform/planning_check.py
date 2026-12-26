"""Exercise the live scheduler, including cancellation and discounted settlement."""

import csv
import time
import urllib.request
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from dispatch_check import POINT, ROUTE, driver_account, replay, send
from offers_check import wait_offer
from payments_check import wait_state
from rides_check import BASE, account, call


def export(token: str) -> list[dict[str, str]]:
    req = urllib.request.Request(  # noqa: S310
        BASE + "/trips/export", headers={"Authorization": "Bearer " + token}
    )
    with urllib.request.urlopen(req, timeout=10) as response:  # noqa: S310
        return list(csv.DictReader(response.read().decode().splitlines()))


def main() -> None:
    rider = account()
    driver = call("/identity/login", 200, driver_account())["access"]
    call("/trips/performance", 403, token=rider)
    saved = call("/trips/places", 200, {"slot": "Home", "landmark": "Charminar"}, rider)
    if saved != {"Home": "Charminar"} or call("/trips/places", 200, token=driver):
        raise RuntimeError("Saved location privacy")
    if call("/trips/places", 200, {"slot": "Home", "landmark": None}, rider):
        raise RuntimeError("Shortcut removal failed")
    call("/trips/quote", 400, {**ROUTE, "promo": "BAD"}, rider)
    for days in (-1, 31):
        call(
            "/trips",
            400,
            {**ROUTE, "scheduled_at": (datetime.now(UTC) + timedelta(days=days)).isoformat()},
            rider,
            uuid4().hex,
        )
    send(driver, POINT)
    try:
        due = datetime.now(UTC) + timedelta(seconds=6)
        route = {**ROUTE, "scheduled_at": due.isoformat(), "promo": "RIDE20"}
        quote = call("/trips/quote", 200, route, rider)
        original = call("/trips/quote", 200, ROUTE, rider)["fare_minor"]
        if (
            quote["discount_minor"] != min(5000, (original + 2) // 5)
            or original - quote["discount_minor"] != quote["fare_minor"]
        ):
            raise RuntimeError("Incorrect promotion")
        body = {**route, "quote": quote["quote"]}
        call("/trips", 409, {**body, "promo": ""}, rider, uuid4().hex)
        call(
            "/trips",
            409,
            {**body, "scheduled_at": (due + timedelta(hours=1)).isoformat()},
            rider,
            uuid4().hex,
        )
        cancel = call("/trips", 202, body, rider, uuid4().hex)["trip_id"]
        call(f"/trips/{cancel}/cancel", 200, {}, rider)
        key = uuid4().hex
        booked = call("/trips", 202, body, rider, key)
        trip = booked["trip_id"]
        if booked["status"] != "SCHEDULED":
            raise RuntimeError("Unexpected initial status")
        replay(trip)
        while datetime.now(UTC) < due:
            assignment = call("/trips/availability", 200, token=driver)["assignment"]
            if assignment and datetime.now(UTC) < due:
                raise RuntimeError("Dispatched too early")
            time.sleep(0.2)
        wait_offer(driver, trip)
        for step in ("accept", "arrive", "start", "complete"):
            call(f"/trips/{trip}/{step}", 200, {}, driver)
        if call("/trips", 202, body, rider, key)["trip_id"] != trip:
            raise RuntimeError("Replay failed")
        result = wait_state(rider, "CAPTURED")
        stats = call("/trips/performance", 200, token=driver)
        fare = quote["fare_minor"]
        if (
            result["fare_minor"] != fare
            or stats["gross_minor"] != fare
            or stats["scheduled"] != 1
            or stats["completed"] != 1
        ):
            raise RuntimeError("Unexpected driver statistics")
        rows = export(rider)
        if (
            export(driver)
            or len(rows) != 2
            or {row["status"] for row in rows} != {"CANCELLED", "COMPLETED"}
            or any(row["promo"] != "RIDE20" or int(row["fare_minor"]) != fare for row in rows)
        ):
            raise RuntimeError("CSV isolation or content error")
        print("Schedule, cancellation, replay, promo, settlement, places, stats and CSV passed.")
    finally:
        send(driver, None)


if __name__ == "__main__":
    main()
