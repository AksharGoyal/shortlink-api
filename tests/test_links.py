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


def test_list_links_returns_items_and_total():
    client.post("/links", json={"url": "https://a.example"})
    client.post("/links", json={"url": "https://b.example"})
    body = client.get("/links").json()
    assert body["total"] == 2
    assert [item["url"] for item in body["items"]] == [
        "https://a.example/",
        "https://b.example/",
    ]


@pytest.mark.parametrize("bad_limit", [0, -5, 101])
def test_list_links_rejects_out_of_range_limit(bad_limit):
    response = client.get("/links", params={"limit": bad_limit})
    assert response.status_code == 422
