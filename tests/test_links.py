import pytest


def test_create_link_returns_201_with_code(client):
    response = client.post("/links", json={"url": "https://example.com"})
    assert response.status_code == 201
    body = response.json()
    assert body["url"] == "https://example.com/"
    assert len(body["code"]) == 6


@pytest.mark.parametrize("bad_url", ["not a url", "ftp://example.com", "htp://x"])
def test_create_link_rejects_invalid_url(client, bad_url):
    response = client.post("/links", json={"url": bad_url})
    assert response.status_code == 422


def test_create_link_returns_unique_codes(make_link):
    first = make_link("https://example.com")
    second = make_link("https://example.org")
    assert first["code"] != second["code"]


def test_redirect_to_original_url(client, make_link):
    code = make_link("https://example.com")["code"]
    response = client.get(f"/{code}", follow_redirects=False)
    assert response.status_code == 302
    assert response.headers["location"] == "https://example.com/"


def test_redirect_unknown_code_returns_404(client):
    response = client.get("/doesnotexist", follow_redirects=False)
    assert response.status_code == 404
    assert response.json() == {"detail": "Link not found"}


def test_list_links_returns_items_and_total(client, make_link):
    make_link("https://a.example")
    make_link("https://b.example")
    response = client.get("/links")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert [item["url"] for item in body["items"]] == [
        "https://a.example/",
        "https://b.example/",
    ]


@pytest.mark.parametrize("bad_limit", [0, -5, 101])
def test_list_links_rejects_out_of_range_limit(client, bad_limit):
    response = client.get("/links", params={"limit": bad_limit})
    assert response.status_code == 422


def test_list_links_paginates_with_limit_and_offset(client, make_link):
    for url in ["https://a.example", "https://b.example", "https://c.example"]:
        make_link(url)
    response = client.get("/links", params={"limit": 1, "offset": 1})
    assert response.status_code == 200
    body = response.json()
    assert [item["url"] for item in body["items"]] == ["https://b.example/"]
    assert body["total"] == 3


def test_list_links_offset_past_end_returns_empty_page(client, make_link):
    for url in ["https://a.example", "https://b.example"]:
        make_link(url)
    response = client.get("/links", params={"limit": 1, "offset": 5})
    assert response.status_code == 200
    body = response.json()
    assert body["items"] == []
    assert body["total"] == 2


def test_delete_link_returns_204_and_removes_it(client, make_link):
    code = make_link("https://example.com")["code"]
    response = client.delete(f"/links/{code}")
    assert response.status_code == 204
    assert client.get(f"/{code}", follow_redirects=False).status_code == 404


def test_delete_unknown_link_returns_404(client):
    response = client.delete("/links/doesnotexist")
    assert response.status_code == 404
    assert response.json() == {"detail": "Link not found"}


def test_create_same_url_twice_returns_different_codes(make_link):
    first = make_link("https://example.com")
    second = make_link("https://example.com")
    assert first["code"] != second["code"]


def test_create_link_skips_reserved_and_taken_codes(client, make_link, monkeypatch):
    taken = make_link("https://first.example")["code"]
    codes = iter(["health", taken, "abc123"])
    monkeypatch.setattr("shortlink_api.main.generate_code", lambda: next(codes))
    response = client.post("/links", json={"url": "https://second.example"})
    assert response.status_code == 201
    assert response.json()["code"] == "abc123"
    first = client.get(f"/{taken}", follow_redirects=False)
    assert first.headers["location"] == "https://first.example/"


def test_create_link_returns_503_when_no_free_code(client, monkeypatch):
    monkeypatch.setattr("shortlink_api.main.generate_code", lambda: "health")
    response = client.post("/links", json={"url": "https://second.example"})
    assert response.status_code == 503
    assert response.json() == {"detail": "Could not generate a unique code"}


def test_create_link_accepts_url_of_exactly_2048_chars(client):
    url = "https://example.com/" + "a" * 2028
    assert client.post("/links", json={"url": url}).status_code == 201


def test_create_link_rejects_url_over_2048_chars(client):
    url = "https://example.com/" + "a" * 2029  # 2049 characters
    response = client.post("/links", json={"url": url})
    assert response.status_code == 422


def test_root_redirects_to_docs(client):
    response = client.get("/", follow_redirects=False)
    assert response.status_code == 307
    assert response.headers["location"] == "/docs"
