import json
import logging

import pytest
from fastapi.testclient import TestClient

from shortlink_api.main import app


@pytest.fixture
def events(caplog: pytest.LogCaptureFixture):
    logger = logging.getLogger("shortlink_api")
    logger.addHandler(caplog.handler)  # it doesn't propagate, so caplog can't see it
    yield lambda: [json.loads(record.getMessage()) for record in caplog.records]
    logger.removeHandler(caplog.handler)


def test_request_is_one_event_with_typed_fields(client, events):
    client.get("/health")
    [event] = events()
    duration = event.pop("duration_ms")
    assert isinstance(duration, float)
    assert duration >= 0
    assert event == {
        "event": "request",
        "method": "GET",
        "route": "/health",
        "status": 200,
    }


def test_log_shows_the_route_but_not_the_code(client, make_link, events):
    code = make_link()["code"]
    client.get(f"/{code}", follow_redirects=False)
    assert [(e["route"], e["status"]) for e in events()] == [
        ("/v1/links", 201),
        ("/{code}", 302),
    ]
    assert code not in json.dumps(events())


def test_unknown_path_has_no_route(client, events):
    client.get("/no/such/page")
    assert [(e["route"], e["status"]) for e in events()] == [(None, 404)]


def test_crash_is_logged_as_500(monkeypatch, events):
    monkeypatch.setenv("STORAGE", "memory")

    def boom():
        raise RuntimeError("boom")

    monkeypatch.setattr("shortlink_api.main.generate_code", boom)
    with TestClient(app, raise_server_exceptions=False) as client:
        client.post("/v1/links", json={"url": "https://example.com"})
    assert [e["status"] for e in events()] == [500]
