"""grant app role access to links

Revision ID: 2a994602ede6
Revises: 4810e9def14e
Create Date: 2026-12-10 22:54:49.105768

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "2a994602ede6"
down_revision: str | Sequence[str] | None = "4810e9def14e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Let the app read, add and delete links."""
    op.execute("GRANT SELECT, INSERT, DELETE ON links TO shortlink_app")


def downgrade() -> None:
    """Take the app's access to links away."""
    op.execute("REVOKE SELECT, INSERT, DELETE ON links FROM shortlink_app")
