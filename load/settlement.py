"""Run the real settlement functions against disposable PostgreSQL temporary tables."""

import time
from uuid import UUID, uuid4

from sqlalchemy import text

from payments.db import engine
from payments.gateway import register
from payments.settlement import ingest, refund, settle


def main() -> None:
    with engine().begin() as conn:
        conn.exec_driver_sql("""
            CREATE TEMP TABLE payments (LIKE public.payments INCLUDING ALL) ON COMMIT DROP;
            CREATE TEMP TABLE gateway_receipts (LIKE public.gateway_receipts INCLUDING ALL)
                ON COMMIT DROP;
            CREATE TEMP TABLE journal (LIKE public.journal INCLUDING ALL) ON COMMIT DROP;
            CREATE TEMP TABLE payment_outbox (LIKE public.payment_outbox INCLUDING ALL)
                ON COMMIT DROP
        """)
        started = time.monotonic()
        failures = 0

        def simulated(payment: UUID, operation: str, amount: int) -> str | None:
            nonlocal failures
            if operation == "CAPTURE" and fail_first:
                failures += 1
                if failures % 2:
                    return "declined"
                register(conn, payment, operation, amount)
                return "timeout"
            register(conn, payment, operation, amount)
            return None

        lookup = text("SELECT * FROM payments WHERE trip_id=:trip FOR UPDATE")
        for i in range(10000):
            trip = uuid4()
            event = {
                "event_id": str(uuid4()),
                "schema_version": 1,
                "event_type": "trip.completed",
                "data": {
                    "trip_id": str(trip),
                    "driver_id": str(uuid4()),
                    "rider_id": str(uuid4()),
                    "fare_minor": 4000 + i,
                    "currency": "INR",
                },
            }
            ingest(conn, event, str(trip).encode())
            if i % 10 == 0:
                ingest(conn, event, str(trip).encode())
            fail_first = i % 10 == 0
            settle(conn, dict(conn.execute(lookup, {"trip": trip}).mappings().one()), simulated)
            if fail_first:
                fail_first = False
                settle(conn, dict(conn.execute(lookup, {"trip": trip}).mappings().one()), simulated)
            if i % 20 == 0:
                refund(conn, dict(conn.execute(lookup, {"trip": trip}).mappings().one()), simulated)
        result = conn.execute(
            text("""SELECT count(*) FILTER (WHERE operation='CAPTURE'),
            count(*) FILTER (WHERE operation='REFUND'),sum(rider+driver+platform),
            (SELECT count(*) FROM gateway_receipts),
            (SELECT count(*) FROM payments WHERE status IN ('PENDING','FAILED')),
            (SELECT count(*) FROM payment_outbox) FROM journal""")
        ).one()
        if tuple(result) != (10000, 500, 0, 10500, 0, 10500) or failures != 1000:
            raise RuntimeError(f"Unexpected totals {result}")
        print("10000 captures, 1000 initial failures, 1000 replays, 500 refunds.")
        print(
            f"10500 gateway operations, zero imbalance. {time.monotonic() - started:.2f} seconds."
        )


if __name__ == "__main__":
    main()
