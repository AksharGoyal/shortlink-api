"""add expires_at to links

Revision ID: 67dc1f08f962
Revises: 34ebafa9f248
Create Date: 2026-12-13 15:03:04.950200

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "67dc1f08f962"
down_revision: str | Sequence[str] | None = "34ebafa9f248"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Give every link an expiry; existing links get 7 days from now."""
    op.execute(
        "ALTER TABLE links ADD COLUMN expires_at timestamptz NOT NULL "
        "DEFAULT now() + interval '7 days'"
    )
    op.execute(
        "ALTER TABLE links ADD CONSTRAINT links_expires_after_created "
        "CHECK (expires_at > created_at)"
    )
    op.execute("CREATE INDEX links_expires_at_idx ON links (expires_at)")


def downgrade() -> None:
    """Drop the expiry, so links never expire."""
    op.execute("ALTER TABLE links DROP COLUMN expires_at")
