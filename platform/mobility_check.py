"""Local HTTP checks for trip sharing, fare classes and road quotes."""

import argparse
import time
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from dispatch_check import POINT, ROUTE, driver_account, send
from offers_check import wait_offer
from rides_check import account, call

LANDMARKS = {
    "pickup": {"lat": 17.3616, "lon": 78.4747},
    "destination": {"lat": 17.4435, "lon": 78.3772},
}


def load(rider: str) -> None:
    def measure(i: int) -> float:
        start = time.perf_counter()
        row = call(
            "/trips/quote", 200, {**LANDMARKS, "category": "STANDARD" if i % 2 else "XL"}, rider
        )
        if not row["line"] or not row["seconds"] or row["meters"] <= 0:
            raise RuntimeError("Missing road quote")
        return time.perf_counter() - start

    for workers in (1, 4, 12):
        started = time.perf_counter()
        with ThreadPoolExecutor(workers) as pool:
            timings = sorted(pool.map(measure, range(80)))
        duration = time.perf_counter() - started
        print(f"{workers} clients, 80 OK, {80 / duration:.1f} q/s, p95 {timings[75] * 1000:.1f} ms")


def check(rider: str) -> None:
    call("/identity/driver", 400, {"vehicle": "Demo", "plate": "DEMO"}, rider)
    basic = call("/trips/quote", 200, LANDMARKS, rider)
    xl = call("/trips/quote", 200, {**LANDMARKS, "category": "XL"}, rider)
    if not basic["line"] or not basic["seconds"] or basic["meters"] <= 0:
        raise RuntimeError("Missing driving route")
    call("/trips", 409, {**LANDMARKS, "quote": xl["quote"]}, rider, uuid4().hex)
    call("/trips/quote", 400, {**LANDMARKS, "category": "INVALID"}, rider)
    standard = call("/identity/login", 200, driver_account())["access"]
    driver = call("/identity/login", 200, driver_account("XL"))["access"]
    try:
        send(standard, POINT)
        route = {**ROUTE, "category": "XL"}
        quote = call("/trips/quote", 200, route, rider)
        original = call("/trips/quote", 200, ROUTE, rider)
        if quote["fare_minor"] != (original["fare_minor"] * 14 + 5) // 10:
            raise RuntimeError("Category pricing")
        trip = call("/trips", 202, route, rider, uuid4().hex)["trip_id"]
        path = f"/trips/{trip}/"
        call(path + "share", 409, {}, rider)
        time.sleep(2)
        if call("/trips/availability", 200, token=standard)["assignment"]:
            raise RuntimeError("Standard driver received XL ride")
        send(driver, POINT)
        wait_offer(driver, trip)
        call(path + "accept", 200, {}, driver)
        call(path + "share", 404, {}, standard)
        call(path + "share", 404, {}, driver)
        token = call(path + "share", 200, {}, rider)
        shared = call("/trips/shared", 200, token)
        if (
            set(shared) != {"pickup", "destination", "driver", "road", "timestamp", "status"}
            or shared["driver"] != POINT
        ):
            raise RuntimeError("Unexpected public trip data")
        next_token = call(path + "share", 200, {}, rider)
        call("/trips/shared", 404, token)
        call(path + "revoke", 204, {}, rider)
        call("/trips/shared", 404, next_token)
        final = call(path + "share", 200, {}, rider)
        for step in ("arrive", "start", "complete"):
            call(path + step, 200, {}, driver)
        call("/trips/shared", 404, final)
        print("Road quotes, XL isolation, sharing, rotation, revocation and completion passed.")
    finally:
        send(standard, None)
        send(driver, None)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--load", action="store_true")
    if parser.parse_args().load:
        load(account())
    else:
        check(account())
