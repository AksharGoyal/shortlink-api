import os
from collections.abc import Callable, Iterator
from pathlib import Path

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from shortlink_api.main import app, get_repo
from shortlink_api.repository import (
    InMemoryLinkRepository,
    LinkRepository,
    PostgresLinkRepository,
)

ALEMBIC_INI = Path(__file__).parent.parent / "alembic.ini"


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv("STORAGE", "memory")  # opt in, so startup works without a DB
    repo = InMemoryLinkRepository()
    app.dependency_overrides[get_repo] = lambda: repo
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def make_link(client: TestClient) -> Callable[[str], dict[str, str]]:
    def _make_link(url: str = "https://example.com") -> dict[str, str]:
        response = client.post("/links", json={"url": url})
        assert response.status_code == 201
        return response.json()

    return _make_link


@pytest.fixture(scope="session")
def test_database_url() -> str:
    """URL of a separate test database, migrated to the latest schema once per run.

    Tests never use DATABASE_URL, so they can't read or change your dev data.
    """
    url = os.environ.get("TEST_DATABASE_URL")
    migration_url = os.environ.get("TEST_MIGRATION_DATABASE_URL")
    if url is None or migration_url is None:
        if os.environ.get("CI"):
            pytest.fail(
                "TEST_DATABASE_URL and TEST_MIGRATION_DATABASE_URL must be set in CI"
            )
        pytest.skip("TEST_DATABASE_URL or TEST_MIGRATION_DATABASE_URL not set")
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv(
            "MIGRATION_DATABASE_URL", migration_url
        )  # migrations/env.py reads DATABASE_URL
        command.upgrade(Config(str(ALEMBIC_INI)), "head")
    return url


@pytest.fixture(params=["memory", "postgres"])
def repo(request: pytest.FixtureRequest) -> Iterator[LinkRepository]:
    if request.param == "memory":
        yield InMemoryLinkRepository()
        return
    url = request.getfixturevalue("test_database_url")
    with psycopg.connect(url) as conn:
        try:
            yield PostgresLinkRepository(conn)
        finally:
            conn.rollback()  # undo the test's writes; leaving `with` would commit


@pytest.fixture
def admin_headers(monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    monkeypatch.setenv("ADMIN_API_KEY", "test-key")
    return {"X-API-Key": "test-key"}
