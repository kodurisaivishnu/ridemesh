"""Move a simulated fleet, then check production H3 lookup against a full scan."""

import argparse
import math
import random
import statistics
import time
from uuid import UUID

import redis

from trips import positions


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True, type=int)
    parser.add_argument("--drivers", type=int, default=1000)
    parser.add_argument("--rounds", type=int, default=5)
    args = parser.parse_args()
    if not 1 <= args.drivers <= 10000 or not 1 <= args.rounds <= 60:
        parser.error("Use 1-10000 drivers and 1-60 rounds")
    positions.store = redis.Redis(host="127.0.0.1", port=args.port, decode_responses=True)
    if positions.store.dbsize():
        raise RuntimeError("Expected an empty simulation database")
    rng = random.Random(42)  # noqa: S311 - reproducible synthetic traffic
    fleet = {
        UUID(int=i + 1): {
            "lat": 17.4 + rng.uniform(-0.06, 0.06),
            "lon": 78.45 + rng.uniform(-0.07, 0.07),
        }
        for i in range(args.drivers)
    }
    bearings = {key: rng.uniform(0, 2 * math.pi) for key in fleet}
    samples = []
    counts = []
    crossed = 0
    started = time.monotonic()
    for _ in range(args.rounds):
        stamp = int(time.time() * 1000)
        for key, point in fleet.items():
            # Advance three simulated seconds at roughly 10 m/s.
            previous = positions.cell(point)
            point["lat"] += 0.00027 * math.cos(bearings[key])
            point["lon"] += 0.00028 * math.sin(bearings[key])
            crossed += int(previous != positions.cell(point))
            if not positions.update(key, point, stamp):
                raise RuntimeError("A driver sample was rejected")
        for _ in range(40):
            pickup = {
                "lat": 17.4 + rng.uniform(-0.05, 0.05),
                "lon": 78.45 + rng.uniform(-0.06, 0.06),
            }
            start = time.perf_counter()
            observed = positions.nearby(pickup)
            samples.append(1000 * (time.perf_counter() - start))
            counts.append(len(observed))
            ranked = sorted((positions.distance(pickup, p), k) for k, p in fleet.items())
            expected = [k for meters, k in ranked if meters <= positions.RADIUS_M]
            if observed != expected:
                raise RuntimeError("Candidate list or distance ranking differs from full scan")
    print(f"{args.drivers} drivers, {args.drivers * args.rounds} updates, {crossed} cell crossings")
    print(f"{len(samples)} matching scans, {statistics.mean(counts):.1f} candidates on average")
    p95 = statistics.quantiles(samples, n=100, method="inclusive")[94]
    print(f"Lookup p50 {statistics.median(samples):.2f} ms, p95 {p95:.2f} ms")
    print(f"Simulation elapsed {time.monotonic() - started:.2f} s")


if __name__ == "__main__":
    main()
