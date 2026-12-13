import ipaddress
from datetime import UTC, datetime

from fastapi import Request

LIMIT = 10


def client_key(request: Request) -> str:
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
    return datetime.now(UTC)


def window_start(now: datetime) -> datetime:
    return now.replace(second=0, microsecond=0)


def retry_after(now: datetime) -> int:
    return 60 - now.second
