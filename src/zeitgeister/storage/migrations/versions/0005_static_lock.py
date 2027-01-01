"""static site lock"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "galleries",
        sa.Column(
            "static_locked", sa.Boolean, nullable=False, server_default=sa.false()
        ),
    )


def downgrade() -> None:
    with op.batch_alter_table("galleries") as batch:
        batch.drop_column("static_locked")
