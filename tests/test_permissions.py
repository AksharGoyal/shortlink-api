from typing import LiteralString

import psycopg
import pytest
from psycopg import errors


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
