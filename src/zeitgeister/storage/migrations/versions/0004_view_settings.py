"""view settings"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def _fk(column: str, target: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column], [target], name=f"fk_view_settings_{column}", ondelete="CASCADE"
    )


def _check(condition: str, name: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(condition, name=op.f(f"ck_view_settings_{name}"))


def upgrade() -> None:
    op.create_table(
        "view_settings",
        sa.Column("id", sa.Integer, nullable=False),
        sa.Column("user_id", sa.Integer, nullable=False),
        sa.Column("gallery_id", sa.Integer, nullable=False),
        sa.Column("min_rating", sa.Integer, nullable=False),
        sa.Column("flagged", sa.String, nullable=False),
        sa.Column("name_contains", sa.String, nullable=False),
        sa.Column("sort", sa.String, nullable=False),
        sa.Column("descending", sa.Boolean, nullable=False),
        sa.Column("updated_at", sa.DateTime, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_view_settings"),
        sa.UniqueConstraint(
            "user_id", "gallery_id", name="uq_view_settings_user_id_gallery_id"
        ),
        _fk("user_id", "users.id"),
        _fk("gallery_id", "galleries.id"),
        _check("min_rating BETWEEN 0 AND 5", "min_rating_range"),
        _check("flagged IN ('any', 'only', 'hide')", "flagged"),
        _check("sort IN ('name', 'rating', 'flagged')", "sort"),
    )


def downgrade() -> None:
    op.drop_table("view_settings")
