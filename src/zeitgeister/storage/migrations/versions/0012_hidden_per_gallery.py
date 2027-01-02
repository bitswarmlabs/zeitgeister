"""hidden media belongs to a gallery"""

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "hidden_media_new",
        sa.Column(
            "gid",
            sa.Integer,
            sa.ForeignKey("galleries.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("sha256", sa.String(64), primary_key=True),
    )
    # What was hidden for everyone stays hidden in each gallery that holds it now.
    op.execute(
        "INSERT INTO hidden_media_new (gid, sha256) "
        "SELECT DISTINCT media.gid, media.sha256 FROM media "
        "JOIN hidden_media ON hidden_media.sha256 = media.sha256"
    )
    op.drop_table("hidden_media")
    op.rename_table("hidden_media_new", "hidden_media")


def downgrade() -> None:
    op.create_table(
        "hidden_media_old",
        sa.Column("sha256", sa.String(64), primary_key=True),
    )
    op.execute(
        "INSERT INTO hidden_media_old (sha256) SELECT DISTINCT sha256 FROM hidden_media"
    )
    op.drop_table("hidden_media")
    op.rename_table("hidden_media_old", "hidden_media")
