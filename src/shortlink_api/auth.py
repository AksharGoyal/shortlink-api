"""The admin key check for routes that only the owner may use."""

import os
import secrets
from typing import Annotated

from fastapi import HTTPException, Security
from fastapi.security import APIKeyHeader

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def require_admin(key: Annotated[str | None, Security(api_key_header)]) -> None:
    """Refuse the request with a 401 unless it carries the admin key.

    If ADMIN_API_KEY is not set, every request is refused.
    """
    expected = os.environ.get("ADMIN_API_KEY")
    if (
        not expected
        or key is None
        or not secrets.compare_digest(key.encode(), expected.encode())
    ):  # refuse: no expected key, no key sent, or not equal (constant time)
        raise HTTPException(status_code=401, detail="Invalid or missing API key")
