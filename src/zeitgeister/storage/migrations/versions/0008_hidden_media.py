"""hidden media and the show hidden filter"""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "hidden_media",
        sa.Column("sha256", sa.String(64), primary_key=True),
    )
    op.add_column(
        "view_settings",
        sa.Column("show_hidden", sa.Boolean, nullable=False, server_default="0"),
    )


def downgrade() -> None:
    with op.batch_alter_table("view_settings") as batch:
        batch.drop_column("show_hidden")
    op.drop_table("hidden_media")
