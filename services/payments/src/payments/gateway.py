"""Local mock. The unique operation receipt commits independently of settlement."""

import os
import secrets
import time
from uuid import UUID

from sqlalchemy import Connection, text

from .db import engine


def register(conn: Connection, payment: UUID, operation: str, amount: int) -> bool:
    args = {"id": payment, "op": operation, "amount": amount}
    result = conn.execute(
        text("""
        INSERT INTO gateway_receipts(payment_id,operation,amount) VALUES(:id,:op,:amount)
        ON CONFLICT DO NOTHING RETURNING amount"""),
        args,
    ).scalar_one_or_none()
    if result is None:
        original = conn.execute(
            text("""SELECT amount FROM gateway_receipts
            WHERE payment_id=:id AND operation=:op"""),
            args,
        ).scalar_one()
        if original != amount:
            raise ValueError("Operation amount mismatch")
    return result is not None


def process(payment: UUID, operation: str, amount: int) -> str | None:
    delay = max(0, min(1000, int(os.getenv("MOCK_LATENCY_MS", "0"))))
    time.sleep(delay / 1000)
    with engine().begin() as conn:
        if operation == "CAPTURE":
            previous = conn.execute(
                text("""SELECT amount FROM gateway_receipts
                WHERE payment_id=:id AND operation='CAPTURE'"""),
                {"id": payment},
            ).scalar_one_or_none()
            if previous is not None:
                if previous != amount:
                    raise ValueError("Operation amount mismatch")
                return None
            if secrets.randbelow(100) < int(os.getenv("MOCK_FAILURE_PERCENT", "0")):
                return "declined"
        created = register(conn, payment, operation, amount)
    if (
        created
        and operation == "CAPTURE"
        and secrets.randbelow(100) < int(os.getenv("MOCK_TIMEOUT_PERCENT", "0"))
    ):
        return "timeout"
    return None
