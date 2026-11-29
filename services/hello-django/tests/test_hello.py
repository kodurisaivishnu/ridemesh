import io
from collections.abc import Callable
from datetime import datetime

import pytest
from django.test import Client

from hello_django.api import views
from hello_django.api.views import SERVICE

# Django's test client calls the WSGI app in-process: no server, no network.
# conftest.py has already loaded the settings, so this works at import time.
client = Client()


def test_hello_names_the_service_and_the_time() -> None:
    response = client.get("/hello")

    assert response.status_code == 200
    body = response.json()
    assert body["service"] == SERVICE
    assert body["message"] == "hello"
    assert datetime.fromisoformat(body["time"]).tzinfo is not None


def test_healthz() -> None:
    assert client.get("/healthz").json() == {"status": "ok"}


def fake_next_service(calls: list[tuple[str, float]]) -> Callable[[str, float], io.BytesIO]:
    """Stands in for urlopen: records the call, answers like the next service would."""

    def urlopen(url: str, timeout: float) -> io.BytesIO:
        calls.append((url, timeout))
        return io.BytesIO(b'{"service": "next"}')  # readable by json.load, usable with `with`

    return urlopen


def refused(url: str, timeout: float) -> io.BytesIO:
    raise ConnectionRefusedError  # what urlopen raises when the next service is down


def test_chain_nests_the_next_service(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, float]] = []
    monkeypatch.setenv("NEXT_URL", "http://next:8000/hello")
    monkeypatch.setattr(views, "urlopen", fake_next_service(calls))

    response = client.get("/chain")

    assert response.status_code == 200
    assert response.json() == {"service": SERVICE, "next": {"service": "next"}}
    assert calls == [("http://next:8000/hello", 2)]


def test_chain_answers_502_when_the_next_service_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NEXT_URL", "http://next:8000/hello")
    monkeypatch.setattr(views, "urlopen", refused)

    response = client.get("/chain")

    assert response.status_code == 502
    assert response.json()["service"] == SERVICE
