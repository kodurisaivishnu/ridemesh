"""Settlement operations. Callers own the transaction and lock the payment row."""

import json
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import Connection, text

from .gateway import process

type Gateway = Callable[[UUID, str, int], str | None]
type Payment = dict[str, Any]


def incentive(amount: int, stops: int) -> int:
    return min((amount + 2) // 5, 1000 * stops)


def split(amount: int, stops: int = 0) -> tuple[int, int, int]:
    if amount <= 0:
        raise ValueError("Expected a positive fare")
    fee = (amount + 2) // 5 - incentive(amount, stops)
    return -amount, amount - fee, fee


def ingest(conn: Connection, event: dict[str, Any], key: bytes | None) -> None:
    data = event["data"]
    trip = UUID(data["trip_id"])
    rider = UUID(data["rider_id"])
    driver = UUID(data["driver_id"])
    amount = data["fare_minor"]
    stops = data.get("stop_count", 0)
    if (
        key != str(trip).encode()
        or event["schema_version"] != 1
        or data["currency"] != "INR"
        or type(stops) is not int
        or not 0 <= stops <= 2
        or rider == driver
        or type(amount) is not int
        or not 0 < amount <= 2147483647
    ):
        raise ValueError("Invalid trip completion")
    conn.execute(
        text("""INSERT INTO payments(trip_id,event_id,rider_id,driver_id,amount,stop_count)
        VALUES (:trip,:event,:rider,:driver,:amount,:stops) ON CONFLICT DO NOTHING"""),
        {
            "trip": trip,
            "event": UUID(event["event_id"]),
            "rider": rider,
            "driver": driver,
            "amount": amount,
            "stops": stops,
        },
    )


def outcome(conn: Connection, p: Payment, kind: str, error: str | None = None) -> None:
    data = {"payment_id": str(p["id"]), "trip_id": str(p["trip_id"])}
    if error:
        data.update(error_code=error)
    else:
        data.update(currency="INR", amount_minor=p["amount"])
    envelope = {
        "event_id": str(uuid4()),
        "schema_version": 1,
        "event_type": "payment." + kind,
        "occurred_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "data": data,
    }
    conn.execute(
        text("""INSERT INTO payment_outbox(trip_id,envelope)
        VALUES (:trip,CAST(:body AS jsonb))"""),
        {"trip": p["trip_id"], "body": json.dumps(envelope)},
    )


def settle(conn: Connection, p: Payment, gateway: Gateway = process) -> None:
    if p["status"] != "PENDING":
        return
    attempt = p["attempts"] + 1
    error = gateway(p["id"], "CAPTURE", p["amount"])
    if error:
        final = attempt >= 3
        conn.execute(
            text("""UPDATE payments SET attempts=:attempt,error_code=:error,
            status=CASE WHEN :final THEN 'FAILED' ELSE 'PENDING' END,
            next_try=CASE WHEN :final THEN NULL ELSE now()+:delay*interval '1 second' END
            WHERE id=:id"""),
            {
                "attempt": attempt,
                "error": error,
                "final": final,
                "delay": 2**attempt,
                "id": p["id"],
            },
        )
        if final:
            outcome(conn, p, "failed", error)
        return
    rider, driver, fee = split(p["amount"], p.get("stop_count", 0))
    conn.execute(
        text("""INSERT INTO journal(payment_id,operation,rider,driver,platform)
        VALUES(:id,'CAPTURE',:rider,:driver,:fee)"""),
        {"id": p["id"], "rider": rider, "driver": driver, "fee": fee},
    )
    conn.execute(
        text("""UPDATE payments SET status='CAPTURED',attempts=:attempt,
        next_try=NULL,error_code=NULL,captured_at=clock_timestamp() WHERE id=:id"""),
        {"attempt": attempt, "id": p["id"]},
    )
    outcome(conn, p, "captured")


def refund(conn: Connection, p: Payment, gateway: Gateway = process) -> None:
    if p["status"] == "REFUNDED":
        return
    if p["status"] != "CAPTURED":
        raise ValueError("Only captured payments can be refunded")
    if gateway(p["id"], "REFUND", p["amount"]):
        raise RuntimeError("Refund unavailable")
    conn.execute(
        text("""INSERT INTO journal(payment_id,operation,rider,driver,platform)
        SELECT payment_id,'REFUND',-rider,-driver,-platform FROM journal
        WHERE payment_id=:id AND operation='CAPTURE' RETURNING payment_id"""),
        {"id": p["id"]},
    ).scalar_one()
    conn.execute(
        text("""UPDATE payments SET status='REFUNDED',refunded_at=clock_timestamp()
        WHERE id=:id"""),
        {"id": p["id"]},
    )
    outcome(conn, p, "refunded")
