"""Rate limiting: who a request is counted under, and in which minute."""

import ipaddress
from datetime import UTC, datetime

from fastapi import Request

LIMIT = 10


def client_key(request: Request) -> str:
    """Return the key that this client's requests are counted under.

    IPv6 clients share a key with their /64 network, since one client usually
    has all of it. Clients without a valid address share the key "unknown".

    >>> headers = [(b"cf-connecting-ip", b"203.0.113.7")]
    >>> client_key(Request({"type": "http", "headers": headers}))
    '203.0.113.7'
    >>> headers = [(b"cf-connecting-ip", b"2001:db8:1:2:3:4:5:6")]
    >>> client_key(Request({"type": "http", "headers": headers}))
    '2001:db8:1:2::/64'
    >>> client_key(Request({"type": "http", "headers": []}))
    'unknown'
    """
    # cf-connecting-ip, not X-Forwarded-For: Cloudflare sets it, clients can't fake it
    raw = request.headers.get("cf-connecting-ip") or (
        request.client.host if request.client else "unknown"
    )
    try:
        ip = ipaddress.ip_address(raw)
    except ValueError:
        return "unknown"
    if ip.version == 6:
        return str(ipaddress.ip_network(f"{ip}/64", strict=False))
    return str(ip)


def utc_now() -> datetime:
    """Return the current time in UTC. Tests replace it to control the clock."""
    return datetime.now(UTC)


def window_start(now: datetime) -> datetime:
    """Return the start of the minute that now falls in.

    >>> window_start(datetime(2027, 1, 1, 9, 30, 45, tzinfo=UTC)).isoformat()
    '2027-01-01T09:30:00+00:00'
    """
    return now.replace(second=0, microsecond=0)


def retry_after(now: datetime) -> int:
    """Return how many seconds are left until the next window starts.

    >>> retry_after(datetime(2027, 1, 1, 9, 30, 45, tzinfo=UTC))
    15
    >>> retry_after(datetime(2027, 1, 1, 9, 30, 0, tzinfo=UTC))
    60
    """
    return 60 - now.second
