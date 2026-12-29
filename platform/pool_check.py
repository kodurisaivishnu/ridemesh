"""Exercise real pooled dispatch, independent receipts and driver-only demand."""

import time
from uuid import uuid4

from dispatch_check import POINT, ROUTE, driver_account, send
from offers_check import wait_offer
from rides_check import account, call

POOL = {**ROUTE, "pool": True}


def main() -> None:
    first, second = account(), account()
    driver = call("/identity/login", 200, driver_account())["access"]
    call("/trips/demand", 403, token=first)
    zones = call("/trips/demand", 200, token=driver)["zones"]
    if len(zones) != 5 or any(set(z) != {"name", "recent", "forecast"} for z in zones):
        raise RuntimeError("Unexpected demand response")
    quote = call("/trips/quote", 200, POOL, first)
    call("/trips/quote", 400, {**POOL, "category": "XL"}, first)
    call("/trips", 409, {**ROUTE, "quote": quote["quote"]}, first, uuid4().hex)

    def book(token: str) -> str:
        return str(call("/trips", 202, POOL, token, uuid4().hex)["trip_id"])

    def wait(token: str, key: str, state: str) -> None:
        for _ in range(80):
            row = next(t for t in call("/trips", 200, token=token) if t["trip_id"] == key)
            if row["status"] == state or row["payment_status"] == state:
                return
            time.sleep(0.25)
        raise RuntimeError(f"Missing {state}, got {row['status']}")

    replacement = call("/identity/login", 200, driver_account())["access"]
    try:
        send(driver, POINT)
        a = book(first)
        other = book(first)
        time.sleep(2)
        if call("/trips/availability", 200, token=driver)["assignment"]:
            raise RuntimeError("Matched two seats belonging to one rider")
        call(f"/trips/{other}/cancel", 200, {}, first)
        b = book(second)
        wait_offer(driver, a)
        call(f"/trips/{a}/accept", 200, {}, driver)
        wait(second, b, "MATCHED")
        call(f"/trips/{b}/start", 404, {}, driver)
        send(replacement, POINT)
        send(driver, None)
        wait_offer(replacement, a)
        call(f"/trips/{a}/accept", 200, {}, replacement)
        wait(second, b, "MATCHED")
        call(f"/trips/{b}/cancel", 200, {}, second)
        send(replacement, None)
        wait(first, a, "CANCELLED")
        send(driver, POINT)
        a = book(first)
        time.sleep(0.5)
        b = book(second)
        wait_offer(driver, a)
        for step in ("accept", "arrive", "start"):
            call(f"/trips/{a}/{step}", 200, {}, driver)
        call(f"/trips/{b}/cancel", 409, {}, second)
        wait(second, b, "IN_PROGRESS")
        for _ in range(2):
            call(f"/trips/{a}/complete", 200, {}, driver)
        wait(first, a, "CAPTURED")
        wait(second, b, "CAPTURED")
        call(f"/payments/{a}", 404, token=second)
        call(f"/payments/{b}", 404, token=first)
        receipts = call("/payments", 200, token=driver)["earnings"]
        if (
            {r["trip_id"] for r in receipts} != {a, b}
            or len(receipts) != 2
            or any(r["fare_minor"] != quote["fare_minor"] for r in receipts)
        ):
            raise RuntimeError("Incorrect seat settlement")
        call(f"/payments/{b}/refund", 200, {}, second)
        wait(second, b, "REFUNDED")
        if call(f"/payments/{a}", 200, token=first)["status"] != "CAPTURED":
            raise RuntimeError("Refund affected the other rider")
        print("Driver demand, pairing, cancellation, separate charges and isolated refund passed.")
    finally:
        send(driver, None)
        send(replacement, None)


if __name__ == "__main__":
    main()
