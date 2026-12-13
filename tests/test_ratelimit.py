from datetime import UTC, datetime

from starlette.requests import Request

from shortlink_api.ratelimit import client_key, retry_after, window_start


def make_request(
    cf_ip: str | None = None, client_host: str = "198.51.100.1"
) -> Request:
    headers = [] if cf_ip is None else [(b"cf-connecting-ip", cf_ip.encode())]
    return Request({"type": "http", "headers": headers, "client": (client_host, 1234)})


def test_ipv4_is_used_as_is():
    assert client_key(make_request(cf_ip="203.0.113.7")) == "203.0.113.7"


def test_ipv6_addresses_in_same_block_share_a_key():
    a = make_request(cf_ip="2001:db8:1:2::aaaa")
    b = make_request(cf_ip="2001:db8:1:2::bbbb")
    assert client_key(a) == client_key(b) == "2001:db8:1:2::/64"


def test_falls_back_to_client_host_without_header():
    assert client_key(make_request(client_host="203.0.113.50")) == "203.0.113.50"


def test_non_ip_client_host_gets_shared_key():
    assert client_key(make_request(client_host="testclient")) == "unknown"


def test_non_ip_header_gets_shared_key_whatever_its_length():
    assert client_key(make_request(cf_ip="x" * 100)) == "unknown"


def test_request_without_client_gets_shared_key():
    request = Request({"type": "http", "headers": [], "client": None})
    assert client_key(request) == "unknown"


def test_window_start_drops_seconds():
    now = datetime(2026, 12, 13, 10, 0, 42, 500, tzinfo=UTC)
    assert window_start(now) == datetime(2026, 12, 13, 10, 0, tzinfo=UTC)


def test_retry_after_counts_to_next_minute():
    assert retry_after(datetime(2026, 12, 13, 10, 0, 42, tzinfo=UTC)) == 18


def test_retry_after_is_at_least_one_second():
    assert retry_after(datetime(2026, 12, 13, 10, 0, 59, 900_000, tzinfo=UTC)) == 1
