"""covers keyed by directory"""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "directory_covers",
        sa.Column("path", sa.String, primary_key=True),
        sa.Column("cover_sha256", sa.String(64), nullable=False),
    )
    op.execute(
        "INSERT INTO directory_covers (path, cover_sha256) "
        "SELECT rtrim(path, '/'), cover_sha256 FROM galleries "
        "WHERE cover_sha256 IS NOT NULL"
    )
    with op.batch_alter_table("galleries") as batch:
        batch.drop_column("cover_sha256")


def downgrade() -> None:
    op.add_column("galleries", sa.Column("cover_sha256", sa.String(64), nullable=True))
    op.execute(
        "UPDATE galleries SET cover_sha256 = (SELECT cover_sha256 "
        "FROM directory_covers WHERE directory_covers.path = rtrim(galleries.path, '/'))"
    )
    op.drop_table("directory_covers")
