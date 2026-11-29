from datetime import datetime

from hello_flask.api.app import SERVICE, app

client = app.test_client()


def test_hello_names_the_service_and_the_time() -> None:
    response = client.get("/hello")

    assert response.status_code == 200
    body = response.get_json()
    assert body["service"] == SERVICE
    assert body["message"] == "hello"
    assert datetime.fromisoformat(body["time"]).tzinfo is not None


def test_healthz() -> None:
    assert client.get("/healthz").get_json() == {"status": "ok"}
