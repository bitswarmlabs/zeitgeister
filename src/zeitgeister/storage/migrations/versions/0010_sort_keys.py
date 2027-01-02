"""sort by date added and date modified"""

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def _table(sorts: str) -> sa.Table:
    """view_settings as it is after 0009, with the given sort values allowed."""
    fk = {"ondelete": "CASCADE"}
    return sa.Table(
        "view_settings",
        sa.MetaData(),
        sa.Column("id", sa.Integer, nullable=False),
        sa.Column("user_id", sa.Integer, nullable=False),
        sa.Column("gallery_id", sa.Integer, nullable=False),
        sa.Column("min_rating", sa.Integer, nullable=False),
        sa.Column("flagged", sa.String, nullable=False),
        sa.Column("name_contains", sa.String, nullable=False),
        sa.Column("sort", sa.String, nullable=False),
        sa.Column("descending", sa.Boolean, nullable=False),
        sa.Column("updated_at", sa.DateTime, nullable=False),
        sa.Column("show_hidden", sa.Boolean, nullable=False, server_default="0"),
        sa.PrimaryKeyConstraint("id", name="pk_view_settings"),
        sa.UniqueConstraint(
            "user_id", "gallery_id", name="uq_view_settings_user_id_gallery_id"
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_view_settings_user_id", **fk
        ),
        sa.ForeignKeyConstraint(
            ["gallery_id"], ["galleries.id"], name="fk_view_settings_gallery_id", **fk
        ),
        sa.CheckConstraint(
            "min_rating BETWEEN 0 AND 5", name=op.f("ck_view_settings_min_rating_range")
        ),
        sa.CheckConstraint(
            "flagged IN ('any', 'only', 'hide')", name=op.f("ck_view_settings_flagged")
        ),
        sa.CheckConstraint(f"sort IN ({sorts})", name=op.f("ck_view_settings_sort")),
    )


def _rebuild(sorts: str) -> None:
    # SQLite can't alter a CHECK in place, so the table is rebuilt from its definition.
    with op.batch_alter_table(
        "view_settings", copy_from=_table(sorts), recreate="always"
    ):
        pass


def upgrade() -> None:
    _rebuild("'name', 'rating', 'flagged', 'added', 'modified'")


def downgrade() -> None:
    op.execute(
        "UPDATE view_settings SET sort = 'name' WHERE sort IN ('added', 'modified')"
    )
    _rebuild("'name', 'rating', 'flagged'")
