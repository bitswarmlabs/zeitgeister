"""sections of galleries"""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "sections",
        sa.Column("id", sa.Integer, nullable=False),
        sa.Column("slug", sa.String, nullable=False),
        sa.Column("name", sa.String, nullable=False),
        sa.Column("is_default", sa.Boolean, nullable=False),
        sa.Column("weight", sa.Integer, nullable=False),
        sa.Column("active", sa.Boolean, nullable=False),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_sections"),
        sa.UniqueConstraint("slug", name="uq_sections_slug"),
    )
    op.create_table(
        "gallery_sections",
        sa.Column("gallery_id", sa.Integer, nullable=False),
        sa.Column("section_id", sa.Integer, nullable=False),
        sa.PrimaryKeyConstraint("gallery_id", "section_id", name="pk_gallery_sections"),
        sa.ForeignKeyConstraint(
            ["gallery_id"],
            ["galleries.id"],
            name="fk_gallery_sections_gallery_id",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["section_id"],
            ["sections.id"],
            name="fk_gallery_sections_section_id",
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ix_gallery_sections_section_id", "gallery_sections", ["section_id"]
    )


def downgrade() -> None:
    op.drop_table("gallery_sections")
    op.drop_table("sections")
