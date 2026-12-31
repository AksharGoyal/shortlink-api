"""create rate_limits table

Revision ID: 34ebafa9f248
Revises: 2a994602ede6
Create Date: 2026-12-12 00:13:34.654045

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "34ebafa9f248"
down_revision: str | Sequence[str] | None = "2a994602ede6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the rate_limits table and let the app use it."""
    op.execute("""
        CREATE TABLE rate_limits (
            key          text        NOT NULL CHECK (length(key) <= 64),
            window_start timestamptz NOT NULL,
            count        integer     NOT NULL CHECK (count >= 1),
            PRIMARY KEY (key, window_start)
        )
    """)
    op.execute(
        "CREATE INDEX rate_limits_window_start_idx ON rate_limits (window_start)"
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON rate_limits TO shortlink_app")


def downgrade() -> None:
    """Drop the rate_limits table."""
    op.execute("DROP TABLE rate_limits")
