from typing import Protocol

import psycopg


class LinkRepository(Protocol):
    """Storage for short links. Every implementation must behave the same way."""

    def get(self, code: str) -> str | None:
        """Return the URL for `code`, or None if there is no such link."""
        ...

    def add(self, code: str, url: str) -> bool:
        """Store a new link and return True, or return False and store nothing if
        `code` is already taken. The check and the insert are one operation, so two
        callers racing for the same code cannot both succeed. The caller makes sure
        `code` is valid."""
        ...

    def delete(self, code: str) -> bool:
        """Delete the link and return True, or return False if it didn't exist."""
        ...

    def list_links(self, limit: int, offset: int) -> list[tuple[str, str]]:
        """Return up to `limit` (code, url) pairs, oldest first, skipping `offset`."""
        ...

    def count(self) -> int:
        """Return how many links are stored."""
        ...


class InMemoryLinkRepository:
    """Keeps links in a dict. Data is lost when the process stops."""

    def __init__(self) -> None:
        self._links: dict[str, str] = {}

    def get(self, code: str) -> str | None:
        return self._links.get(code)

    def add(self, code: str, url: str) -> bool:
        if code in self._links:
            return False
        self._links[code] = url
        return True

    def delete(self, code: str) -> bool:
        return self._links.pop(code, None) is not None

    def list_links(self, limit: int, offset: int) -> list[tuple[str, str]]:
        links = list(self._links.items())
        return links[offset : offset + limit]

    def count(self) -> int:
        return len(self._links)


class PostgresLinkRepository:
    """Keeps links in the `links` table.

    It never commits: whoever owns the connection decides when a transaction
    ends, so a request (or a test) can commit or roll back all its work at once.
    """

    def __init__(self, conn: psycopg.Connection) -> None:
        self._conn = conn

    def get(self, code: str) -> str | None:
        row = self._conn.execute(
            "SELECT url FROM links WHERE code = %s", (code,)
        ).fetchone()
        return row[0] if row else None

    def add(self, code: str, url: str) -> bool:
        result = self._conn.execute(
            "INSERT INTO links (code, url) VALUES (%s, %s) ON CONFLICT (code) DO NOTHING",
            (code, url),
        )
        return result.rowcount == 1

    def delete(self, code: str) -> bool:
        result = self._conn.execute("DELETE FROM links WHERE code = %s", (code,))
        return result.rowcount > 0

    def list_links(self, limit: int, offset: int) -> list[tuple[str, str]]:
        rows = self._conn.execute(
            "SELECT code, url FROM links ORDER BY id LIMIT %s OFFSET %s",
            (limit, offset),
        ).fetchall()
        return [(code, url) for code, url in rows]

    def count(self) -> int:
        row = self._conn.execute("SELECT count(*) FROM links").fetchone()
        return row[0] if row else 0
