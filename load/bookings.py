"""Pace distinct bookings through the local gateway. This persists synthetic trips."""

import argparse
import statistics
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "platform"))
from rides_check import ROUTE, account, call


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=30)
    parser.add_argument("--rate", type=int, default=100)
    args = parser.parse_args()
    if not (1 <= args.seconds <= 300 and 1 <= args.rate <= 200):
        parser.error("Use 1-300 seconds and 1-200 requests per second")
    token = account()

    def book() -> tuple[str, float]:
        before = time.monotonic()
        result = call("/trips", 202, ROUTE, token, uuid.uuid4().hex)
        return result["trip_id"], 1000 * (time.monotonic() - before)

    count = args.seconds * args.rate
    with ThreadPoolExecutor(16) as pool:
        start = time.monotonic()
        jobs = []
        for i in range(count):
            time.sleep(max(0, start + i / args.rate - time.monotonic()))
            jobs.append(pool.submit(book))
    elapsed = time.monotonic() - start
    results = [j.result() for j in jobs if not j.exception()]
    unique = len({key for key, _ in results})
    times = sorted(ms for _, ms in results)
    print(f"{unique}/{count} distinct bookings in {elapsed:.2f}s, {unique / elapsed:.1f}/s")
    if times:
        print(
            f"Median {statistics.median(times):.1f} ms, "
            f"p95 {times[int(0.95 * (len(times) - 1))]:.1f} ms"
        )
    if unique != count:
        raise SystemExit("Some requests failed or returned duplicate trips")


if __name__ == "__main__":
    main()
