from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from shortlink_api.main import app, get_repo
from shortlink_api.ratelimit import LIMIT, utc_now, window_start
from shortlink_api.repository import InMemoryLinkRepository


def test_create_link_returns_201_with_code(client):
    response = client.post("/v1/links", json={"url": "https://example.com"})
    assert response.status_code == 201
    body = response.json()
    assert body["url"] == "https://example.com/"
    assert len(body["code"]) == 6


@pytest.mark.parametrize("bad_url", ["not a url", "ftp://example.com", "htp://x"])
def test_create_link_rejects_invalid_url(client, bad_url):
    response = client.post("/v1/links", json={"url": bad_url})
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
    assert response.json()["detail"] == "Link not found"


def test_list_links_returns_items_and_total(client, make_link, admin_headers):
    make_link("https://a.example")
    make_link("https://b.example")
    response = client.get("/v1/links", headers=admin_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert [item["url"] for item in body["items"]] == [
        "https://a.example/",
        "https://b.example/",
    ]


@pytest.mark.parametrize("bad_limit", [0, -5, 101])
def test_list_links_rejects_out_of_range_limit(client, bad_limit, admin_headers):
    response = client.get(
        "/v1/links", params={"limit": bad_limit}, headers=admin_headers
    )
    assert response.status_code == 422


def test_list_links_rejects_offset_too_big_for_postgres(client, admin_headers):
    response = client.get("/v1/links", params={"offset": 2**63}, headers=admin_headers)
    assert response.status_code == 422


def test_list_links_paginates_with_limit_and_offset(client, make_link, admin_headers):
    for url in ["https://a.example", "https://b.example", "https://c.example"]:
        make_link(url)
    response = client.get(
        "/v1/links", params={"limit": 1, "offset": 1}, headers=admin_headers
    )
    assert response.status_code == 200
    body = response.json()
    assert [item["url"] for item in body["items"]] == ["https://b.example/"]
    assert body["total"] == 3


def test_list_links_offset_past_end_returns_empty_page(
    client, make_link, admin_headers
):
    for url in ["https://a.example", "https://b.example"]:
        make_link(url)
    response = client.get(
        "/v1/links", params={"limit": 1, "offset": 5}, headers=admin_headers
    )
    assert response.status_code == 200
    body = response.json()
    assert body["items"] == []
    assert body["total"] == 2


def test_delete_link_returns_204_and_removes_it(client, make_link, admin_headers):
    code = make_link("https://example.com")["code"]
    response = client.delete(f"/v1/links/{code}", headers=admin_headers)
    assert response.status_code == 204
    assert client.get(f"/{code}", follow_redirects=False).status_code == 404


def test_delete_unknown_link_returns_404(client, admin_headers):
    response = client.delete("/v1/links/doesnotexist", headers=admin_headers)
    assert response.status_code == 404
    assert response.json()["detail"] == "Link not found"


def test_create_same_url_twice_returns_different_codes(make_link):
    first = make_link("https://example.com")
    second = make_link("https://example.com")
    assert first["code"] != second["code"]


def test_create_link_skips_reserved_and_taken_codes(client, make_link, monkeypatch):
    taken = make_link("https://first.example")["code"]
    codes = iter(["health", taken, "abc123"])
    monkeypatch.setattr("shortlink_api.main.generate_code", lambda: next(codes))
    response = client.post("/v1/links", json={"url": "https://second.example"})
    assert response.status_code == 201
    assert response.json()["code"] == "abc123"
    first = client.get(f"/{taken}", follow_redirects=False)
    assert first.headers["location"] == "https://first.example/"


def test_create_link_returns_503_when_no_free_code(client, monkeypatch):
    monkeypatch.setattr("shortlink_api.main.generate_code", lambda: "health")
    response = client.post("/v1/links", json={"url": "https://second.example"})
    assert response.status_code == 503
    assert response.json()["detail"] == "Could not generate a unique code"


def test_create_link_accepts_url_of_exactly_2048_chars(client):
    url = "https://example.com/" + "a" * 2028
    assert client.post("/v1/links", json={"url": url}).status_code == 201


def test_create_link_rejects_url_over_2048_chars(client):
    url = "https://example.com/" + "a" * 2029  # 2049 characters
    response = client.post("/v1/links", json={"url": url})
    assert response.status_code == 422


def test_root_redirects_to_docs(client):
    response = client.get("/", follow_redirects=False)
    assert response.status_code == 307
    assert response.headers["location"] == "/docs"


@pytest.mark.usefixtures("admin_headers")  # configures the server's key
def test_delete_without_key(client):
    response = client.delete("/v1/links/abc123")
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid or missing API key"


@pytest.mark.usefixtures("admin_headers")  # configures the server's key
def test_delete_with_invalid_key(client):
    response = client.delete("/v1/links/abc123", headers={"X-API-Key": "wrong-key"})
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid or missing API key"


@pytest.mark.usefixtures("admin_headers")  # configures the server's key
def test_list_without_key(client):
    response = client.get("/v1/links")
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid or missing API key"


def test_admin_routes_refuse_when_key_not_configured(client, monkeypatch):
    monkeypatch.delenv("ADMIN_API_KEY", raising=False)
    response = client.delete("/v1/links/abc123", headers={"X-API-Key": "anything"})
    assert response.status_code == 401


def test_app_refuses_to_start_without_database_url(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("STORAGE", raising=False)
    with pytest.raises(RuntimeError, match="DATABASE_URL"), TestClient(app):
        pass


T0 = datetime(2026, 12, 13, 10, 0, 30, tzinfo=UTC)
T1 = datetime(2026, 12, 13, 10, 1, 5, tzinfo=UTC)


def freeze_time(at: datetime) -> None:
    app.dependency_overrides[utc_now] = lambda: at


def post_link(client, ip="203.0.113.7"):
    return client.post(
        "/v1/links",
        json={"url": "https://example.com"},
        headers={"CF-Connecting-IP": ip},
    )


def test_create_link_returns_429_over_the_limit(client):
    freeze_time(T0)
    for _ in range(LIMIT):
        assert post_link(client).status_code == 201
    response = post_link(client)
    assert response.status_code == 429
    assert response.headers["retry-after"] == "30"


def test_rate_limit_is_per_client(client):
    freeze_time(T0)
    for _ in range(LIMIT):
        post_link(client)
    assert post_link(client).status_code == 429
    assert post_link(client, ip="203.0.113.8").status_code == 201


def test_rate_limit_resets_next_minute(client):
    freeze_time(T0)
    for _ in range(LIMIT):
        post_link(client)
    assert post_link(client).status_code == 429
    freeze_time(T1)
    assert post_link(client).status_code == 201


def test_rate_limit_purges_old_windows(client):
    repo = InMemoryLinkRepository()
    app.dependency_overrides[get_repo] = lambda: repo
    freeze_time(T0)
    post_link(client)
    freeze_time(T1)
    post_link(client)
    assert repo.purge_rate_limits(window_start(T1)) == 0


def test_create_link_expires_in_7_days_by_default(client):
    freeze_time(T0)
    assert (
        post_link(client).json()["expires_at"] == (T0 + timedelta(days=7)).isoformat()
    )


def test_create_link_accepts_expires_in_days(client):
    freeze_time(T0)
    response = client.post(
        "/v1/links", json={"url": "https://example.com", "expires_in_days": 30}
    )
    assert response.json()["expires_at"] == (T0 + timedelta(days=30)).isoformat()


@pytest.mark.parametrize("days", [0, 366, -1])
def test_create_link_rejects_out_of_range_expiry(client, days):
    response = client.post(
        "/v1/links", json={"url": "https://example.com", "expires_in_days": days}
    )
    assert response.status_code == 422


def test_link_works_until_it_expires(client):
    freeze_time(T0)
    code = post_link(client).json()["code"]
    freeze_time(T0 + timedelta(days=7) - timedelta(seconds=1))
    assert client.get(f"/{code}", follow_redirects=False).status_code == 302


def test_expired_link_returns_410(client):
    freeze_time(T0)
    code = post_link(client).json()["code"]
    freeze_time(T0 + timedelta(days=7))
    assert client.get(f"/{code}", follow_redirects=False).status_code == 410


def test_expired_link_is_kept_for_30_days(client):
    freeze_time(T0)
    code = post_link(client).json()["code"]
    freeze_time(T0 + timedelta(days=7 + 30))
    post_link(client, ip="203.0.113.9")
    assert client.get(f"/{code}", follow_redirects=False).status_code == 410


def test_expired_links_are_purged_after_30_days(client):
    freeze_time(T0)
    code = post_link(client).json()["code"]
    freeze_time(T0 + timedelta(days=7 + 30, seconds=1))
    post_link(client, ip="203.0.113.9")
    assert client.get(f"/{code}", follow_redirects=False).status_code == 404


def test_api_routes_are_versioned(client):
    paths = set(client.get("/openapi.json").json()["paths"])
    assert paths == {"/health", "/v1/links", "/v1/links/{code}", "/{code}"}


def test_unversioned_api_routes_are_gone(client, admin_headers):
    assert client.post("/links", json={"url": "https://example.com"}).status_code == 405
    assert client.get("/links", headers=admin_headers).status_code == 404
    assert client.delete("/links/abc123", headers=admin_headers).status_code == 404


def assert_problem(response, status: int, title: str, detail: str | None = None):
    assert response.status_code == status
    assert response.headers["content-type"] == "application/problem+json"
    body = response.json()
    assert body["type"] == "about:blank"
    assert body["title"] == title
    assert body["status"] == status
    if detail is not None:
        assert body["detail"] == detail
    return body


def test_unknown_code_is_a_problem(client):
    response = client.get("/zzzzzz", follow_redirects=False)
    assert_problem(response, 404, "Not Found", "Link not found")


def test_expired_link_is_a_problem(client):
    freeze_time(T0)
    code = post_link(client).json()["code"]
    freeze_time(T0 + timedelta(days=7))
    response = client.get(f"/{code}", follow_redirects=False)
    assert_problem(response, 410, "Gone", "Link expired")


@pytest.mark.usefixtures("admin_headers")
def test_missing_api_key_is_a_problem(client):
    response = client.get("/v1/links")
    assert_problem(response, 401, "Unauthorized", "Invalid or missing API key")


def test_rate_limit_is_a_problem_and_keeps_retry_after(client):
    freeze_time(T0)
    for _ in range(LIMIT):
        post_link(client)
    response = post_link(client)
    assert_problem(response, 429, "Too Many Requests")
    assert response.headers["retry-after"] == "30"


def test_no_free_code_is_a_problem(client, monkeypatch):
    monkeypatch.setattr("shortlink_api.main.generate_code", lambda: "health")
    response = client.post("/v1/links", json={"url": "https://example.com"})
    assert_problem(response, 503, "Service Unavailable")


def test_wrong_method_is_a_problem(client):
    response = client.put("/v1/links")
    assert_problem(response, 405, "Method Not Allowed")


def test_validation_error_is_a_problem_naming_the_field(client):
    response = client.post("/v1/links", json={"url": "not a url"})
    body = assert_problem(response, 422, "Unprocessable Content")
    assert [error["field"] for error in body["errors"]] == ["url"]
    assert body["errors"][0]["message"]


def test_crash_is_a_problem_without_internals(monkeypatch):
    monkeypatch.setenv("STORAGE", "memory")

    def boom():
        raise RuntimeError("secret internals")

    monkeypatch.setattr("shortlink_api.main.generate_code", boom)
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.post("/v1/links", json={"url": "https://example.com"})
    body = assert_problem(response, 500, "Internal Server Error")
    assert "secret" not in response.text
    assert "detail" not in body


def test_short_link_answers_head(client, make_link):
    code = make_link("https://example.com")["code"]
    response = client.head(f"/{code}", follow_redirects=False)
    assert response.status_code == 302
    assert response.headers["location"] == "https://example.com/"


def test_head_on_expired_and_unknown_links(client):
    freeze_time(T0)
    code = post_link(client).json()["code"]
    freeze_time(T0 + timedelta(days=7))
    assert client.head(f"/{code}", follow_redirects=False).status_code == 410
    assert client.head("/zzzzzz", follow_redirects=False).status_code == 404


def test_head_is_not_in_the_docs(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert set(paths["/{code}"]) == {"get"}


@pytest.mark.parametrize(
    "path", ["/favicon.ico", "/wp-admin", "/abc12", "/abc1234", "/abc-12"]
)
def test_impossible_codes_are_404_without_a_lookup(client, monkeypatch, path):
    repo = app.dependency_overrides[get_repo]()
    looked_up = []
    monkeypatch.setattr(repo, "get", looked_up.append)
    response = client.get(path, follow_redirects=False)
    assert_problem(response, 404, "Not Found", "Link not found")
    assert looked_up == []


def test_list_links_items_include_expires_at(client, make_link, admin_headers):
    created = make_link("https://a.example")
    response = client.get("/v1/links", headers=admin_headers)
    assert response.json()["items"] == [created]


DOCUMENTED_ERRORS = [
    ("/v1/links", "post", {422, 429, 503}),
    ("/v1/links", "get", {401, 422, 503}),
    ("/v1/links/{code}", "delete", {401, 404, 503}),
    ("/{code}", "get", {404, 410, 503}),
]


@pytest.mark.parametrize(("path", "method", "statuses"), DOCUMENTED_ERRORS)
def test_error_responses_are_documented_as_problem_details(
    client, path, method, statuses
):
    responses = client.get("/openapi.json").json()["paths"][path][method]["responses"]
    for status in statuses:
        content = responses[str(status)]["content"]
        assert list(content) == ["application/problem+json"], status
        assert content["application/problem+json"]["schema"]["title"] == "Problem"


def test_default_validation_error_is_not_documented(client):
    assert "HTTPValidationError" not in client.get("/openapi.json").text
