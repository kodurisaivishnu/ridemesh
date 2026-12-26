"""Verify settlement, participant privacy, duplicate delivery and concurrent refunds."""

import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker

from dispatch_check import db, driver_account, exercise, replay, send
from rides_check import account, call


def wait_state(rider: str, status: str) -> dict[str, Any]:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        trips = call("/trips", 200, token=rider)
        for trip in trips:
            if trip["status"] == "COMPLETED" and trip["payment_status"] == status:
                return dict(trip)
        time.sleep(0.3)
    raise RuntimeError(f"Timed out waiting for {status}")


def main() -> None:
    call("/payments", 401)
    rider = account()
    driver = call("/identity/login", 200, driver_account())["access"]
    try:
        exercise(driver, rider)
    finally:
        send(driver, None)
    trip = wait_state(rider, "CAPTURED")
    key = trip["trip_id"]
    path = "/payments/" + key
    receipt = call(path, 200, token=rider)
    if receipt != call(path, 200, token=driver) or receipt["fare_minor"] != trip["fare_minor"]:
        raise RuntimeError("Receipt does not match the fare")
    call(path, 404, token=account())
    call(path + "/refund", 404, {}, driver)
    replay(key, "trip.completed")
    if call("/payments", 200, token=driver)["totals"]["net"] != receipt["driver_minor"]:
        raise RuntimeError("Driver earnings do not match")
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(lambda _: call(path + "/refund", 200, {}, rider), range(8)))
    if any(row["status"] != "REFUNDED" for row in results):
        raise RuntimeError("Refund failed")
    wait_state(rider, "REFUNDED")
    call(path + "/retry", 409, {}, rider)
    if call("/payments", 200, token=driver)["totals"]["net"] != 0:
        raise RuntimeError("Driver earnings were not reversed")
    with db("payments") as conn:
        totals = conn.execute(
            """SELECT count(*),sum(rider),sum(driver),sum(platform)
            FROM journal WHERE payment_id=%s""",
            (receipt["payment_id"],),
        ).fetchone()
        ops = conn.execute(
            "SELECT count(*) FROM gateway_receipts WHERE payment_id=%s", (receipt["payment_id"],)
        ).fetchone()
        if totals != (2, 0, 0, 0) or ops != (2,):
            raise RuntimeError("Duplicate charge, refund or unbalanced journal")
        rows = conn.execute(
            """SELECT envelope FROM payment_outbox WHERE trip_id=%s
            AND sent_at IS NOT NULL ORDER BY sequence""",
            (key,),
        ).fetchall()
        schema = json.loads(Path("contracts/events/v1.schema.json").read_text())
        validator = Draft202012Validator(schema, format_checker=FormatChecker())
        for row in rows:
            validator.validate(row[0])
        if [r[0]["event_type"] for r in rows] != ["payment.captured", "payment.refunded"]:
            raise RuntimeError("Unexpected outcome events")
    print("Two replays, eight refund requests, one capture, one reversal, zero net balance.")


if __name__ == "__main__":
    main()
