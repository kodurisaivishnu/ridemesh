"""Small retry burst through the gateway. One synthetic rider and one persisted trip."""

import statistics
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "platform"))
from rides_check import ROUTE, account, call, verify_event


def main() -> None:
    token = account()
    key = uuid.uuid4().hex

    def request(_: int) -> tuple[str, float]:
        start = time.perf_counter()
        result = call("/trips", 202, ROUTE, token, key)
        return result["trip_id"], 1000 * (time.perf_counter() - start)

    with ThreadPoolExecutor(8) as pool:
        start = time.perf_counter()
        results = list(pool.map(request, range(100)))
        elapsed = time.perf_counter() - start
    ids = {trip_id for trip_id, _ in results}
    if len(ids) != 1 or len(call("/trips", 200, token=token)) != 1:
        raise RuntimeError("Unexpected duplicate trip")
    verify_event(ids.pop())
    p95 = statistics.quantiles([ms for _, ms in results], n=100, method="inclusive")[94]
    print(f"100 requests, one trip, one event. {100 / elapsed:.1f} requests/s, p95 {p95:.1f} ms")


if __name__ == "__main__":
    main()
