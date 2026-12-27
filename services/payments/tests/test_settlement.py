from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from sqlalchemy import Connection

from payments.settlement import refund, settle, split


@pytest.mark.parametrize("amount", [1, 2, 3, 99, 100, 16572, 1000001])
def test_journal(amount: int) -> None:
    rider, driver, fee = split(amount)
    assert sum((rider, driver, fee)) == 0
    assert rider == -amount
    assert abs(fee * 5 - amount) <= 2
    assert driver >= 0


def test_decline_then_manual_retry() -> None:
    payment = {
        "id": uuid4(),
        "trip_id": uuid4(),
        "amount": 16572,
        "attempts": 2,
        "status": "PENDING",
    }
    conn = MagicMock(spec=Connection)
    settle(conn, payment, lambda *_: "declined")
    assert conn.execute.call_args_list[0].args[1]["final"] is True
    assert "payment.failed" in conn.execute.call_args.args[1]["body"]
    assert all("INSERT INTO journal" not in str(c.args[0]) for c in conn.execute.call_args_list)
    conn.reset_mock()
    settle(conn, {**payment, "attempts": 0}, lambda *_: None)
    assert "payment.captured" in conn.execute.call_args.args[1]["body"]


def test_refund_requires_capture() -> None:
    conn = MagicMock(spec=Connection)
    with pytest.raises(ValueError):
        refund(conn, {"status": "FAILED"})
    refund(conn, {"status": "REFUNDED"})
    conn.execute.assert_not_called()


@pytest.mark.parametrize(
    ("amount", "stops", "expected"), [(10000, 1, 1000), (3000, 2, 600), (40000, 2, 2000)]
)
def test_platform_funds_bonus(amount: int, stops: int, expected: int) -> None:
    rider, driver, fee = split(amount, stops)
    assert driver == split(amount)[1] + expected
    assert fee >= 0 and rider == -amount and rider + driver + fee == 0
