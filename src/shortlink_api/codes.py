import re
import secrets
import string

ALPHABET = string.ascii_letters + string.digits
CODE_LENGTH = 6
MAX_ATTEMPTS = 10
RESERVED_CODES = {"health", "links", "docs", "redoc", "openapi.json"}
CODE_PATTERN = re.compile(f"[A-Za-z0-9]{{{CODE_LENGTH}}}")  # matches the links CHECK


def is_valid_code(code: str) -> bool:
    return CODE_PATTERN.fullmatch(code) is not None


def generate_code() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))
