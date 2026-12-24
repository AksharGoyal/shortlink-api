import os
from collections.abc import Iterator
from typing import LiteralString

import psycopg
import pytest
from psycopg import errors
from psycopg.conninfo import make_conninfo


@pytest.mark.parametrize(
    "sql",
    [
        "DROP TABLE links",
        "TRUNCATE links",
        "UPDATE links SET url = 'https://evil.example/'",
    ],
)
def test_app_role_cannot_change_schema_or_rewrite_links(
    test_database_url: str, sql: LiteralString
) -> None:
    with (
        psycopg.connect(test_database_url, autocommit=True) as conn,
        pytest.raises(errors.InsufficientPrivilege),
    ):
        conn.execute(sql)


@pytest.fixture
def backup_conn(test_database_url: str) -> Iterator[psycopg.Connection]:
    url = make_conninfo(test_database_url, user="shortlink_backup", password="backup")
    with psycopg.connect(url, autocommit=True) as conn:
        yield conn


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM links",
        "SELECT * FROM rate_limits",
        "SELECT * FROM alembic_version",
        "SELECT last_value FROM links_id_seq",  # pg_dump saves the next id too
    ],
)
def test_backup_role_can_read_everything(
    backup_conn: psycopg.Connection, sql: LiteralString
) -> None:
    backup_conn.execute(sql)


@pytest.mark.parametrize(
    "sql",
    [
        "INSERT INTO links (code, url) VALUES ('abc123', 'https://example.com/')",
        "UPDATE links SET url = 'https://evil.example/'",
        "DELETE FROM links",
        "DELETE FROM rate_limits",
        "TRUNCATE links",
        "DROP TABLE links",
        "CREATE TABLE extra (id int)",
    ],
)
def test_backup_role_cannot_change_anything(
    backup_conn: psycopg.Connection, sql: LiteralString
) -> None:
    with pytest.raises(errors.InsufficientPrivilege):
        backup_conn.execute(sql)


def test_backup_role_can_read_tables_added_later(test_database_url: str) -> None:
    with psycopg.connect(os.environ["TEST_MIGRATION_DATABASE_URL"]) as conn:
        conn.execute(
            "CREATE TABLE added_later (id bigint GENERATED ALWAYS AS IDENTITY)"
        )
        row = conn.execute(
            "SELECT has_table_privilege('shortlink_backup', 'added_later', 'SELECT'),"
            " has_sequence_privilege('shortlink_backup', 'added_later_id_seq', 'SELECT')"
        ).fetchone()
        conn.rollback()
    assert row == (True, True)
