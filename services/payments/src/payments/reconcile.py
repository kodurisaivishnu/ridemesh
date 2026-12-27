"""Audit the local gateway against settlement. Never initiate gateway operations."""

import argparse
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, text

from .db import engine
from .settlement import refund, settle, split

QUERY = """
SELECT p.*, c.amount AS charged, r.amount AS returned,
       j.rider AS debit,j.driver AS earned,j.platform AS fee,
       k.rider AS credit,k.driver AS reversed,k.platform AS adjustment
FROM payments p
LEFT JOIN gateway_receipts c ON c.payment_id=p.id AND c.operation='CAPTURE'
LEFT JOIN gateway_receipts r ON r.payment_id=p.id AND r.operation='REFUND'
LEFT JOIN journal j ON j.payment_id=p.id AND j.operation='CAPTURE'
LEFT JOIN journal k ON k.payment_id=p.id AND k.operation='REFUND'
"""


def classify(p: dict[str, Any]) -> str:
    amount = p["amount"]
    posted = split(amount, p["stop_count"])
    capture = (p["debit"], p["earned"], p["fee"])
    reversal = (p["credit"], p["reversed"], p["adjustment"])
    empty = (None, None, None)
    if p["status"] in ("PENDING", "FAILED"):
        if capture == empty and reversal == empty and p["returned"] is None:
            if p["charged"] is None:
                return "OK"
            if p["charged"] == amount:
                return "CAPTURE"
    elif p["charged"] == amount and capture == posted:
        if p["status"] == "CAPTURED" and reversal == empty:
            if p["returned"] is None:
                return "OK"
            if p["returned"] == amount:
                return "REFUND"
        if (
            p["status"] == "REFUNDED"
            and p["returned"] == amount
            and reversal == tuple(-n for n in posted)
        ):
            return "OK"
    return "INVESTIGATE"


def audit(conn: Connection) -> dict[UUID, str]:
    issues = {}
    for row in conn.execute(text(QUERY)).mappings():
        state = classify(dict(row))
        if state != "OK":
            issues[row["id"]] = state
    for key in conn.execute(
        text("""SELECT DISTINCT payment_id FROM gateway_receipts g
        WHERE NOT EXISTS (SELECT 1 FROM payments WHERE id=g.payment_id)""")
    ).scalars():
        issues[key] = "ORPHAN"
    return issues


def recover(conn: Connection, key: UUID) -> str:
    row = (
        conn.execute(text(QUERY + " WHERE p.id=:id FOR UPDATE OF p"), {"id": key})
        .mappings()
        .first()
    )
    if not row:
        return "ORPHAN"
    p = dict(row)
    action = classify(p)

    def confirmed(payment: UUID, operation: str, amount: int) -> None:
        if payment != key or operation != action or amount != p["amount"]:
            raise ValueError("Unexpected gateway operation")

    if action == "CAPTURE":
        settle(conn, {**p, "status": "PENDING"}, confirmed)
    elif action == "REFUND":
        refund(conn, p, confirmed)
    return action


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recover", type=UUID, help="Repair one confirmed payment ID")
    args = parser.parse_args()
    if args.recover:
        with engine().begin() as conn:
            print(args.recover, recover(conn, args.recover))
    with engine().begin() as conn:
        issues = audit(conn)
        for key, reason in issues.items():
            print(key, reason)
        print(f"{len(issues)} discrepancies")
        if issues:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
