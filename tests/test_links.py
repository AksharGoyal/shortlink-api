import pytest
from fastapi.testclient import TestClient

from shortlink_api.main import app

client = TestClient(app)


def test_create_link_returns_201_with_code():
    response = client.post("/links", json={"url": "https://example.com"})
    assert response.status_code == 201
    body = response.json()
    assert body["url"] == "https://example.com/"
    assert len(body["code"]) == 6


@pytest.mark.parametrize("bad_url", ["not a url", "ftp://example.com", "htp://x"])
def test_create_link_rejects_invalid_url(bad_url):
    response = client.post("/links", json={"url": bad_url})
    assert response.status_code == 422


def test_create_link_returns_unique_codes():
    first = client.post("/links", json={"url": "https://example.com"})
    second = client.post("/links", json={"url": "https://example.org"})
    assert first.json()["code"] != second.json()["code"]


def test_redirect_to_original_url():
    code = client.post("/links", json={"url": "https://example.com"}).json()["code"]
    response = client.get(f"/{code}", follow_redirects=False)
    assert response.status_code == 302
    assert response.headers["location"] == "https://example.com/"


def test_redirect_unknown_code_returns_404():
    response = client.get("/doesnotexist", follow_redirects=False)
    assert response.status_code == 404
    assert response.json() == {"detail": "Link not found"}
