"""create links table

Revision ID: 4810e9def14e
Revises:
Create Date: 2026-12-06 00:11:01.184511

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "4810e9def14e"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the links table."""
    op.execute(
        """
        CREATE TABLE links (
            id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            code       text NOT NULL UNIQUE CHECK (code ~ '^[A-Za-z0-9]{6}$'),
            url        text NOT NULL CHECK (url ~ '^https?://') CHECK (length(url) <= 2048),
            created_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT code_not_reserved
                CHECK (code NOT IN ('health', 'links', 'docs', 'redoc', 'openapi.json'))
        )
        """
    )


def downgrade() -> None:
    """Drop the links table."""
    op.execute("DROP TABLE links")
