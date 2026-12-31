"""Storage for links and rate limit counts, in memory or in Postgres."""

from collections import defaultdict
from datetime import datetime
from typing import NamedTuple, Protocol

import psycopg


class Link(NamedTuple):
    url: str
    expires_at: datetime


class LinkRepository(Protocol):
    """Storage for short links. Every implementation must behave the same way."""

    def get(self, code: str) -> Link | None:
        """Return the link for `code`, expired or not, or None if there is none."""
        ...

    def add(self, code: str, url: str, expires_at: datetime) -> bool:
        """Store a new link and return True, or return False and store nothing if
        `code` is already taken. The check and the insert are one operation, so two
        callers racing for the same code cannot both succeed.

        Preconditions:
            - `code` is valid and not reserved
            - `url` is an http or https address of at most 2048 characters
            - `expires_at` is in the future
        """
        ...

    def delete(self, code: str) -> bool:
        """Delete the link and return True, or return False if it didn't exist."""
        ...

    def list_links(self, limit: int, offset: int) -> list[tuple[str, Link]]:
        """Return up to `limit` (code, link) pairs, oldest first, skipping `offset`.

        Preconditions:
            - `limit` >= 0 and `offset` >= 0
        """
        ...

    def count(self) -> int:
        """Return how many links are stored."""
        ...

    def hit(self, key: str, window_start: datetime) -> int:
        """Count one request for `key` in this window and return the new total.

        Preconditions:
            - `key` is at most 64 characters
        """
        ...

    def purge_rate_limits(self, before: datetime) -> int:
        """Delete counts for windows that started before `before`; return how many."""
        ...

    def purge_expired(self, before: datetime) -> int:
        """Delete links that expired before `before`; return how many."""
        ...


class InMemoryLinkRepository:
    """Keeps links in a dict. Data is lost when the process stops.

    >>> repo = InMemoryLinkRepository()
    >>> repo.add("aB3xY9", "https://example.com", datetime(2027, 1, 8))
    True
    >>> repo.add("aB3xY9", "https://example.org", datetime(2027, 1, 8))
    False
    >>> repo.get("aB3xY9").url
    'https://example.com'
    >>> repo.delete("aB3xY9")
    True
    >>> repo.count()
    0
    """

    def __init__(self) -> None:
        self._links: dict[str, Link] = {}
        self._hits: defaultdict[tuple[str, datetime], int] = defaultdict(int)

    def get(self, code: str) -> Link | None:
        return self._links.get(code)

    def add(self, code: str, url: str, expires_at: datetime) -> bool:
        if code in self._links:
            return False
        self._links[code] = Link(url, expires_at)
        return True

    def delete(self, code: str) -> bool:
        return self._links.pop(code, None) is not None

    def list_links(self, limit: int, offset: int) -> list[tuple[str, Link]]:
        return list(self._links.items())[offset : offset + limit]

    def count(self) -> int:
        return len(self._links)

    def hit(self, key: str, window_start: datetime) -> int:
        self._hits[(key, window_start)] += 1
        return self._hits[(key, window_start)]

    def purge_rate_limits(self, before: datetime) -> int:
        old = [hit for hit in self._hits if hit[1] < before]
        for hit in old:
            del self._hits[hit]
        return len(old)

    def purge_expired(self, before: datetime) -> int:
        old = [code for code, link in self._links.items() if link.expires_at < before]
        for code in old:
            del self._links[code]
        return len(old)


class PostgresLinkRepository:
    """Keeps links in the `links` table.

    It never commits: whoever owns the connection decides when a transaction
    ends, so a request (or a test) can commit or roll back all its work at once.
    """

    def __init__(self, conn: psycopg.Connection) -> None:
        self._conn = conn

    def get(self, code: str) -> Link | None:
        row = self._conn.execute(
            "SELECT url, expires_at FROM links WHERE code = %s", (code,)
        ).fetchone()
        return Link(*row) if row else None

    def add(self, code: str, url: str, expires_at: datetime) -> bool:
        result = self._conn.execute(
            "INSERT INTO links (code, url, expires_at) VALUES (%s, %s, %s) "
            "ON CONFLICT (code) DO NOTHING",
            (code, url, expires_at),
        )
        return result.rowcount == 1

    def delete(self, code: str) -> bool:
        result = self._conn.execute("DELETE FROM links WHERE code = %s", (code,))
        return result.rowcount > 0

    def list_links(self, limit: int, offset: int) -> list[tuple[str, Link]]:
        rows = self._conn.execute(
            "SELECT code, url, expires_at FROM links ORDER BY id LIMIT %s OFFSET %s",
            (limit, offset),
        ).fetchall()
        return [(code, Link(url, expires_at)) for code, url, expires_at in rows]

    def count(self) -> int:
        row = self._conn.execute("SELECT count(*) FROM links").fetchone()
        return row[0] if row else 0

    def hit(self, key: str, window_start: datetime) -> int:
        result = self._conn.execute(
            """
            INSERT INTO rate_limits (key, window_start, count)
            VALUES (%s, %s, 1)
            ON CONFLICT (key, window_start) DO UPDATE
            SET count = rate_limits.count + 1
            RETURNING count
            """,
            (key, window_start),
        )
        row = result.fetchone()
        if row is None:
            raise RuntimeError("rate limit upsert returned no row")
        return row[0]

    def purge_rate_limits(self, before: datetime) -> int:
        result = self._conn.execute(
            "DELETE FROM rate_limits WHERE window_start < %s", (before,)
        )
        return result.rowcount

    def purge_expired(self, before: datetime) -> int:
        result = self._conn.execute(
            "DELETE FROM links WHERE expires_at < %s", (before,)
        )
        return result.rowcount
