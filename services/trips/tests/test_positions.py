"""The lookup scans neighboring cells, then ranks by distance using fresh samples."""

import json
import time
from unittest.mock import MagicMock
from uuid import UUID

import pytest

from trips import positions

ORIGIN = {"lat": 17.3616, "lon": 78.4747}


def test_nearby(monkeypatch: pytest.MonkeyPatch) -> None:
    client = MagicMock()
    monkeypatch.setattr(positions, "store", client)
    ids = [str(UUID(int=i)) for i in range(1, 5)]
    pipe = client.pipeline.return_value
    pipe.execute.return_value = [[ids[0], ids[2]], ids[1:]]
    across = {"lat": 17.3706, "lon": 78.4747}
    assert positions.cell(across) != positions.cell(ORIGIN)
    client.mget.return_value = [
        json.dumps({"position": across}),
        None,
        json.dumps({"position": ORIGIN}),
        json.dumps({"position": {"lat": 18, "lon": 78}}),
    ]
    assert positions.nearby(ORIGIN) == [UUID(ids[2]), UUID(ids[0])]
    buckets = {c.args[0] for c in pipe.zrangebyscore.call_args_list}
    assert "rm:cell:" + positions.cell(across) in buckets
    assert "rm:cell:" + positions.cell(ORIGIN) in buckets


@pytest.mark.parametrize("timestamp", [0, 2_000_000])
def test_reject_delayed_and_future_samples(monkeypatch: pytest.MonkeyPatch, timestamp: int) -> None:
    client = MagicMock()
    monkeypatch.setattr(positions, "store", client)
    monkeypatch.setattr(time, "time", lambda: 1000.0)
    assert not positions.update(UUID(int=1), ORIGIN, timestamp)
    client.eval.assert_not_called()


def test_workload_only_breaks_close_contests() -> None:
    assert positions.dispatch_score(100, 1) > positions.dispatch_score(150, 0)
    assert positions.dispatch_score(100, 10) < positions.dispatch_score(401, 0)
