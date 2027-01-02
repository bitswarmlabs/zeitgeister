"""per-gallery look (theme and colour filter)"""

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("galleries", sa.Column("look", sa.Text, nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("galleries") as batch:
        batch.drop_column("look")
