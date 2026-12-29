"""Short-lived Redis leases and H3 candidate search for the local driver pool."""

import json
import time
from typing import Any
from uuid import UUID

import h3  # type: ignore[import-untyped]
import redis

TTL = 20
RADIUS_M = 1500
store = redis.Redis(host="redis", decode_responses=True, socket_timeout=1, socket_connect_timeout=1)
type Position = dict[str, float]

# Each cell is a sorted set scored by expiry. Reaping happens on writes and queries.
# Keep a timestamp watermark briefly after going offline to reject out-of-order updates.
UPDATE = """
local last = redis.call('GET',KEYS[2])
if last and tonumber(last) >= tonumber(ARGV[2]) then return 0 end
local old = redis.call('GET',KEYS[1])
if old then
  redis.call('ZREM','rm:cell:'..cjson.decode(old).cell,ARGV[1])
  redis.call('DEL',KEYS[1])
end
redis.call('SET',KEYS[2],ARGV[2],'EX',60)
if ARGV[3] ~= '' then
  local cell='rm:cell:'..ARGV[3]
  redis.call('ZREMRANGEBYSCORE',cell,'-inf',ARGV[4])
  redis.call('ZADD',cell,ARGV[4]+ARGV[5],ARGV[1])
  redis.call('EXPIRE',cell,ARGV[5])
  redis.call('SET',KEYS[1],ARGV[6],'EX',ARGV[5])
end
return 1
"""


def cell(p: Position) -> str:
    return str(h3.latlng_to_cell(p["lat"], p["lon"], 8))


def update(driver: UUID, point: Position | None, stamp: int, category: str = "STANDARD") -> bool:
    now = time.time()
    if stamp < (now - TTL) * 1000 or stamp > (now + 3) * 1000:
        return False
    bucket = cell(point) if point else ""
    value = json.dumps(
        {"category": category, "position": point, "cell": bucket, "timestamp": stamp}
    )
    return bool(
        store.eval(
            UPDATE,
            2,
            f"rm:pos:{driver}",
            f"rm:last:{driver}",
            str(driver),
            stamp,
            bucket,
            now,
            TTL,
            value,
        )
    )


def position(driver: UUID) -> dict[str, Any] | None:
    raw = store.get(f"rm:pos:{driver}")
    return dict(json.loads(raw)) if raw else None


def distance(a: Position, b: Position) -> float:
    return float(h3.great_circle_distance((a["lat"], a["lon"]), (b["lat"], b["lon"]), unit="m"))


def dispatch_score(meters: float, recent: int) -> float:
    """Prefer less busy drivers within a bounded distance premium."""
    return meters + 75 * min(recent, 4)


def nearby(
    pickup: Position, category: str = "STANDARD", workload: dict[UUID, int] | None = None
) -> list[UUID]:
    pipe = store.pipeline(transaction=False)
    for bucket in h3.grid_disk(cell(pickup), 5):
        pipe.zrangebyscore("rm:cell:" + bucket, time.time(), "+inf")
    ids = sorted({driver for group in pipe.execute() for driver in group})
    if not ids:
        return []
    points = store.mget(["rm:pos:" + driver for driver in ids])
    ranked = []
    for driver, raw in zip(ids, points, strict=True):
        if raw:
            sample = json.loads(raw)
            if sample.get("category", "STANDARD") != category:
                continue
            meters = distance(pickup, sample["position"])
            if meters <= RADIUS_M:
                uid = UUID(driver)
                ranked.append(
                    (dispatch_score(meters, workload.get(uid, 0) if workload else 0), uid)
                )
    return [driver for _, driver in sorted(ranked)]
