from collections.abc import Callable, Iterator

import pytest
from fastapi.testclient import TestClient

from shortlink_api.main import app, get_repo
from shortlink_api.repository import InMemoryLinkRepository


@pytest.fixture
def client() -> Iterator[TestClient]:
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
