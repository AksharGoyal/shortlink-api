from collections.abc import Callable, Iterator

import pytest
from fastapi.testclient import TestClient

from shortlink_api.main import app, links


@pytest.fixture(autouse=True)
def clear_links() -> Iterator[None]:
    links.clear()
    yield
    links.clear()


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def make_link(client: TestClient) -> Callable[[str], dict[str, str]]:
    def _make_link(url: str = "https://example.com") -> dict[str, str]:
        response = client.post("/links", json={"url": url})
        assert response.status_code == 201
        return response.json()

    return _make_link
