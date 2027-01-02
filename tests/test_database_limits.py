"""What happens when the database is down, slow or overloaded."""

import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from types import SimpleNamespace

from fastapi.testclient import TestClient
from psycopg_pool import TooManyRequests

from shortlink_api import main
from shortlink_api.main import app, get_repo
from shortlink_api.repository import InMemoryLinkRepository


def test_database_down_is_a_503_with_retry_after(monkeypatch):
    # nothing listens on port 1, so every connection attempt is refused
    monkeypatch.setenv("DATABASE_URL", "postgresql://127.0.0.1:1/none")
    monkeypatch.setattr(main, "POOL_TIMEOUT", 0.2)
    with TestClient(app) as client:
        response = client.get("/abc123", follow_redirects=False)
        assert client.get("/health").status_code == 200
    assert response.status_code == 503
    assert response.headers["content-type"] == "application/problem+json"
    assert response.headers["retry-after"] == "5"
    assert "127.0.0.1" not in response.text


class BusyPool:
    """Stands in for a pool of 5 connections, with the app's limit on waiting."""

    def __init__(self) -> None:
        self.free = threading.Semaphore(5)
        self.lock = threading.Lock()
        self.waiting = 0

    @contextmanager
    def connection(self):
        with self.lock:
            if self.waiting >= main.MAX_WAITING:
                raise TooManyRequests("too many requests waiting")
            self.waiting += 1
        got_one = self.free.acquire(timeout=5)
        with self.lock:
            self.waiting -= 1
        assert got_one, "no connection came free: waiting requests took every thread"
        try:
            yield SimpleNamespace(execute=lambda *args: None)
        finally:
            self.free.release()


def test_burst_is_refused_quickly_instead_of_freezing(client, monkeypatch):
    class SlowRepo(InMemoryLinkRepository):
        def __init__(self, conn):
            super().__init__()

        def get(self, code):
            time.sleep(0.02)

    app.dependency_overrides.pop(get_repo)
    monkeypatch.setattr(main, "PostgresLinkRepository", SlowRepo)
    monkeypatch.setattr(app.state, "pool", BusyPool())
    with ThreadPoolExecutor(100) as executor:
        responses = list(executor.map(lambda _: client.get("/abc123"), range(100)))
    statuses = Counter(response.status_code for response in responses)
    assert set(statuses) <= {404, 503}
    assert statuses[404] >= 5


def test_slow_query_is_cancelled_and_answers_503(test_database_url, monkeypatch):
    def slow_get(self, code):
        self._conn.execute("SELECT pg_sleep(2)")

    monkeypatch.setenv("DATABASE_URL", test_database_url)
    monkeypatch.setattr(main, "QUERY_TIMEOUT", "50ms")
    monkeypatch.setattr(main.PostgresLinkRepository, "get", slow_get)
    with TestClient(app) as client:
        response = client.get("/abc123", follow_redirects=False)
    assert response.status_code == 503
    assert response.headers["retry-after"] == "5"
