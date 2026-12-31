"""Short codes: what they look like and how they are made."""

import re
import secrets
import string

ALPHABET = string.ascii_letters + string.digits
CODE_LENGTH = 6
MAX_ATTEMPTS = 10
RESERVED_CODES = {"health", "links", "docs", "redoc", "openapi.json"}
CODE_PATTERN = re.compile(f"[A-Za-z0-9]{{{CODE_LENGTH}}}")  # matches the links CHECK


def is_valid_code(code: str) -> bool:
    """Return True if and only if code has the shape of a short code.

    It says nothing about whether a link with that code exists.

    >>> is_valid_code("aB3xY9")
    True
    >>> is_valid_code("aB3xY")
    False
    >>> is_valid_code("aB3-Y9")
    False
    """
    return CODE_PATTERN.fullmatch(code) is not None


def generate_code() -> str:
    """Return a random short code. It may be reserved or already taken.

    >>> is_valid_code(generate_code())
    True
    """
    return "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))
