"""Check the wire format without a running broker."""

import json
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / "v1.schema.json").read_text())
EXAMPLES = {e["event_type"]: e for e in json.loads((ROOT / "examples.json").read_text())}
VALIDATOR = Draft202012Validator(SCHEMA, format_checker=FormatChecker())


def test_catalog() -> None:
    Draft202012Validator.check_schema(SCHEMA)
    assert EXAMPLES.keys() == {
        branch["properties"]["event_type"]["const"] for branch in SCHEMA["oneOf"]
    }
    for event in EXAMPLES.values():
        VALIDATOR.validate(event)
        data = dict(event["data"])
        data.pop("driver_id" if event["event_type"].startswith("driver.") else "trip_id")
        assert not VALIDATOR.is_valid({**event, "data": data})


@pytest.mark.parametrize(
    "change",
    [
        {"event_id": "invalid"},
        {"occurred_at": "2026-13-42T00:00:00Z"},
        {"schema_version": 2},
        {"event_type": "trip.started"},
        {"event_type": "unknown"},
    ],
)
def test_bad_envelope(change: dict[str, Any]) -> None:
    assert not VALIDATOR.is_valid({**EXAMPLES["trip.requested"], **change})


@pytest.mark.parametrize(
    "change",
    [
        {"pickup": {"lat": -91, "lon": 0}},
        {"destination": {"lat": 0, "lon": 181}},
        {"fare_minor": -1},
        {"fare_minor": 1.5},
        {"currency": "inr"},
    ],
)
def test_bad_request(change: dict[str, Any]) -> None:
    event = EXAMPLES["trip.requested"]
    assert not VALIDATOR.is_valid({**event, "data": {**event["data"], **change}})
