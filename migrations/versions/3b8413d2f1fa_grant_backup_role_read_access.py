"""grant backup role read access

Revision ID: 3b8413d2f1fa
Revises: 67dc1f08f962
Create Date: 2026-12-24 17:28:07.347601

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "3b8413d2f1fa"
down_revision: str | Sequence[str] | None = "67dc1f08f962"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Let the backup role read every table and sequence, now and in future."""
    op.execute("GRANT SELECT ON ALL TABLES IN SCHEMA public TO shortlink_backup")
    op.execute("GRANT SELECT ON ALL SEQUENCES IN SCHEMA public TO shortlink_backup")
    op.execute(
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
        "GRANT SELECT ON TABLES TO shortlink_backup"
    )
    op.execute(
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
        "GRANT SELECT ON SEQUENCES TO shortlink_backup"
    )


def downgrade() -> None:
    """Take the backup role's read access away."""
    op.execute("REVOKE SELECT ON ALL TABLES IN SCHEMA public FROM shortlink_backup")
    op.execute("REVOKE SELECT ON ALL SEQUENCES IN SCHEMA public FROM shortlink_backup")
    op.execute(
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
        "REVOKE SELECT ON TABLES FROM shortlink_backup"
    )
    op.execute(
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
        "REVOKE SELECT ON SEQUENCES FROM shortlink_backup"
    )
