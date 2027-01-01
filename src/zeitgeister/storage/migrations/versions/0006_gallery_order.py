"""gallery weight and sort value"""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "galleries",
        sa.Column("weight", sa.Integer, nullable=False, server_default="0"),
    )
    op.add_column(
        "galleries",
        sa.Column("sort_value", sa.String, nullable=False, server_default=""),
    )
    # Filled in with the right value the next time the config is synced.
    op.execute("UPDATE galleries SET sort_value = lower(name)")


def downgrade() -> None:
    with op.batch_alter_table("galleries") as batch:
        batch.drop_column("sort_value")
        batch.drop_column("weight")
