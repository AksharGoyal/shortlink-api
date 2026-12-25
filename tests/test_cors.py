from datetime import UTC, datetime

from shortlink_api.main import app
from shortlink_api.ratelimit import LIMIT, utc_now

PORTFOLIO = "https://akshargoyal.github.io"
OTHER_SITE = "https://other.example"


def preflight(client, origin: str, method: str = "POST"):
    return client.options(
        "/v1/links",
        headers={"Origin": origin, "Access-Control-Request-Method": method},
    )


def test_preflight_allows_the_portfolio(client):
    response = preflight(client, PORTFOLIO)
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == PORTFOLIO


def test_preflight_rejects_other_sites(client):
    response = preflight(client, OTHER_SITE)
    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


def test_preflight_rejects_delete(client):
    assert preflight(client, PORTFOLIO, "DELETE").status_code == 400


def test_page_can_read_validation_errors(client):
    response = client.post(
        "/v1/links", json={"url": "not a url"}, headers={"Origin": PORTFOLIO}
    )
    assert response.status_code == 422
    assert response.headers["access-control-allow-origin"] == PORTFOLIO


def test_page_can_read_retry_after(client):
    # a fixed time, so the test can't start in one minute and end in the next
    app.dependency_overrides[utc_now] = lambda: datetime(2026, 1, 1, tzinfo=UTC)
    body = {"url": "https://example.com"}
    for _ in range(LIMIT):
        assert client.post("/v1/links", json=body).status_code == 201
    response = client.post("/v1/links", json=body, headers={"Origin": PORTFOLIO})
    assert response.status_code == 429
    assert response.headers["access-control-allow-origin"] == PORTFOLIO
    assert response.headers["access-control-expose-headers"] == "Retry-After"
