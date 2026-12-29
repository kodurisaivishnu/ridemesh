"""Exercise recurring reservations through the local gateway."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from dispatch_check import ROUTE
from rides_check import account, call


def main() -> None:
    rider, outsider = account(), account()
    start = datetime.now(UTC) + timedelta(days=1)
    route = {**ROUTE, "scheduled_at": start.isoformat(), "repeat_count": 4}
    for invalid in [
        {**ROUTE, "repeat_count": 2},
        {**route, "repeat_count": 5},
        {**route, "scheduled_at": (start + timedelta(days=10)).isoformat()},
    ]:
        call("/trips/quote", 400, invalid, rider)
    quote = call("/trips/quote", 200, route, rider)
    body = {**route, "quote": quote["quote"]}
    key = str(uuid4())
    call("/trips", 409, {**body, "repeat_count": 3}, rider, key)
    with ThreadPoolExecutor(4) as workers:
        results = list(workers.map(lambda _: call("/trips", 202, body, rider, key), range(4)))
    series = results[0]["trip_id"]
    call("/trips", 409, {**route, "repeat_count": 2}, rider, key)
    path = "/trips/reservations"
    rides = call(path, 200, token=rider)
    if (
        len(rides) != 4
        or any(row["trip_id"] != series for row in results)
        or call(path, 200, token=outsider)
    ):
        raise RuntimeError("Reservation replay or isolation")
    for i, row in enumerate(rides):
        if (
            row["series_id"] != series
            or row["series_index"] != i + 1
            or datetime.fromisoformat(row["scheduled_at"]) != start + timedelta(weeks=i)
            or row["fare_minor"] != quote["fare_minor"]
        ):
            raise RuntimeError("Weekly itinerary")
    cancel = f"/trips/{series}/cancel-series"
    call(cancel, 404, {}, outsider)
    call(f"/trips/{series}/cancel", 200, {}, rider)
    for count in (3, 0):
        if call(cancel, 200, {}, rider)["cancelled"] != count:
            raise RuntimeError("Repeated cancellation")
    call("/trips", 202, body, rider, key)
    if call(path, 200, token=rider):
        raise RuntimeError("Recreated cancelled series")
    print("Weekly reservations, quote binding, concurrency, isolation and cancellation passed.")


if __name__ == "__main__":
    main()
