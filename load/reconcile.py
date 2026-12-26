"""Model a gateway success followed by settlement rollback in temporary tables."""

from uuid import uuid4

from sqlalchemy import text

from payments.db import engine
from payments.gateway import register
from payments.reconcile import audit, recover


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
        insert = text("""INSERT INTO payments(trip_id,event_id,rider_id,driver_id,amount)
            VALUES(gen_random_uuid(),gen_random_uuid(),gen_random_uuid(),gen_random_uuid(),5000)
            RETURNING id""")
        key = conn.execute(insert).scalar_one()
        for op in ("CAPTURE", "REFUND"):
            register(conn, key, op, 5000)
            with conn.begin_nested() as interrupted:
                recover(conn, key)
                interrupted.rollback()
            if audit(conn) != {key: op} or recover(conn, key) != op or recover(conn, key) != "OK":
                raise RuntimeError("Recovery not idempotent")
        totals = conn.exec_driver_sql("""SELECT count(*),sum(rider),sum(driver),sum(platform),
           (SELECT count(*) FROM payment_outbox),(SELECT count(*) FROM gateway_receipts)
           FROM journal""").one()
        if tuple(totals) != (2, 0, 0, 0, 2, 2) or audit(conn):
            raise RuntimeError("Incorrect settlement after recovery")
        mismatch = conn.execute(insert).scalar_one()
        orphan = uuid4()
        register(conn, mismatch, "CAPTURE", 9000)
        register(conn, orphan, "REFUND", 5000)
        if (
            audit(conn) != {mismatch: "INVESTIGATE", orphan: "ORPHAN"}
            or recover(conn, mismatch) != "INVESTIGATE"
        ):
            raise RuntimeError("Unexpected mismatch handling")
        print("Capture and refund rollback, replay, mismatch and orphan checks passed.")


if __name__ == "__main__":
    main()
