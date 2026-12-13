import os
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path
from typing import Any, LiteralString

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from psycopg import errors

ALEMBIC = Config(str(Path(__file__).parent.parent / "alembic.ini"))
BEFORE_EXPIRY = "34ebafa9f248"


@pytest.fixture
def migrator(
    test_database_url: str, monkeypatch: pytest.MonkeyPatch
) -> Iterator[psycopg.Connection]:
    url = os.environ["TEST_MIGRATION_DATABASE_URL"]
    monkeypatch.setenv("MIGRATION_DATABASE_URL", url)
    with psycopg.connect(url, autocommit=True) as conn:
        try:
            yield conn
        finally:
            command.upgrade(ALEMBIC, "head")
            conn.execute("DELETE FROM links WHERE code = 'old001'")


def scalar(conn: psycopg.Connection, sql: LiteralString) -> Any:
    row = conn.execute(sql).fetchone()
    assert row is not None
    return row[0]


def test_existing_links_expire_7_days_after_migration(
    migrator: psycopg.Connection,
) -> None:
    command.downgrade(ALEMBIC, BEFORE_EXPIRY)
    migrator.execute(
        "INSERT INTO links (code, url, created_at) "
        "VALUES ('old001', 'https://example.com/', now() - interval '30 days')"
    )

    started = scalar(migrator, "SELECT now()")
    command.upgrade(ALEMBIC, "head")
    finished = scalar(migrator, "SELECT now()")

    expires_at = scalar(migrator, "SELECT expires_at FROM links WHERE code = 'old001'")
    week = timedelta(days=7)
    assert started + week <= expires_at <= finished + week


def test_insert_without_expiry_gets_7_days(test_database_url: str) -> None:
    with psycopg.connect(test_database_url) as conn:
        try:
            sql = (
                "INSERT INTO links (code, url) VALUES ('new001', 'https://example.com/') "
                "RETURNING expires_at = now() + interval '7 days'"
            )
            assert scalar(conn, sql) is True
        finally:
            conn.rollback()


@pytest.mark.parametrize("expires_at", ["now()", "now() - interval '1 second'"])
def test_expiry_must_be_after_creation(
    test_database_url: str, expires_at: LiteralString
) -> None:
    with psycopg.connect(test_database_url) as conn:
        try:
            with pytest.raises(errors.CheckViolation):
                conn.execute(
                    "INSERT INTO links (code, url, expires_at) "
                    "VALUES ('bad001', 'https://example.com/', " + expires_at + ")"
                )
        finally:
            conn.rollback()


def test_all_migrations_downgrade_and_upgrade(migrator: psycopg.Connection) -> None:
    command.downgrade(ALEMBIC, "base")
    assert scalar(migrator, "SELECT to_regclass('links')") is None
    command.upgrade(ALEMBIC, "head")
    assert scalar(migrator, "SELECT to_regclass('links')") is not None
