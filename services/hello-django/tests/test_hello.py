from datetime import datetime

from django.test import Client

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
