"""Local integration exercise for ordered stops, wallet movements and review signals."""

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from dispatch_check import POINT, ROUTE, db, driver_account, send
from offers_check import wait_offer
from payments_check import wait_state
from rides_check import account, call


def main() -> None:
    rider = account()
    driver = call("/identity/login", 200, driver_account())["access"]
    load = "/payments/wallet/top-up"
    call(load, 401, {})
    call(load, 400, {}, rider)
    key = str(uuid4())
    with ThreadPoolExecutor(6) as pool:
        credits = list(pool.map(lambda _: call(load, 200, {}, rider, key), range(6)))
    if any(row["balance_minor"] != 50000 or len(row["transactions"]) != 1 for row in credits):
        raise RuntimeError("Credit replay")
    stop1 = {"lat": 17.3616, "lon": 78.4747}
    stop2 = {"lat": 17.4239, "lon": 78.4738}
    route = {**ROUTE, "stops": [stop1, stop2]}
    call("/trips/quote", 400, {**ROUTE, "stops": [stop1, stop1]}, rider)
    call("/trips/quote", 400, {**ROUTE, "stops": [stop1, stop2, POINT]}, rider)
    for _ in range(4):
        prior = call("/trips", 202, ROUTE, rider, uuid4().hex)
        call("/trips/" + prior["trip_id"] + "/cancel", 200, {}, rider)
    quote = call("/trips/quote", 200, route, rider)
    call("/trips", 409, {**ROUTE, "quote": quote["quote"]}, rider, uuid4().hex)
    send(driver, POINT)
    try:
        trip = call("/trips", 202, {**route, "quote": quote["quote"]}, rider, uuid4().hex)
        key = trip["trip_id"]
        if "risk_reason" in trip:
            raise RuntimeError("Risk metadata leaked")
        with db("trips") as conn:
            row = conn.execute("SELECT risk_reason FROM trips_trip WHERE id=%s", (key,)).fetchone()
            if not row or not row[0]:
                raise RuntimeError("Missing review flag")
        path = f"/trips/{key}/"
        wait_offer(driver, key)
        for step in ("accept", "arrive", "start"):
            call(path + step, 200, {}, driver)
        call(path + "stop", 403, {"index": 1}, rider)
        call(path + "stop", 409, {"index": 2}, driver)
        call(path + "complete", 409, {}, driver)
        for index in [1, 1, 2]:
            if call(path + "stop", 200, {"index": index}, driver)["reached"] != index:
                raise RuntimeError("Stop order")
        call(path + "complete", 200, {}, driver)
        wait_state(rider, "CAPTURED")
        wallet = call("/payments", 200, token=rider)["wallet"]
        overview = call("/payments", 200, token=driver)
        if (
            wallet["balance_minor"] != 50500 - quote["fare_minor"]
            or wallet["rewards_minor"] != 500
            or overview["wallet"]["transactions"]
        ):
            raise RuntimeError("Wallet isolation")
        if overview["totals"]["bonuses"] != 2000 or overview["earnings"][0]["bonus_minor"] != 2000:
            raise RuntimeError("Bonus")
        call(f"/payments/{key}/refund", 200, {}, rider)
        wallet = call("/payments", 200, token=rider)["wallet"]
        totals = call("/payments", 200, token=driver)["totals"]
        if (
            wallet["balance_minor"] != 50000
            or len(wallet["transactions"]) != 5
            or wallet["rewards_minor"] != 0
            or totals["net"]
            or totals["bonuses"]
        ):
            raise RuntimeError("Incorrect refund")
        print("Concurrent credit, route binding, review, stop sequence, bonus and reversal passed.")
    finally:
        send(driver, None)


if __name__ == "__main__":
    main()
