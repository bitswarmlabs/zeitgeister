"""initial data model"""

from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def _pk(table: str, *columns: str) -> sa.PrimaryKeyConstraint:
    return sa.PrimaryKeyConstraint(*columns, name=f"pk_{table}")


def _fk(table: str, column: str, target: str, ondelete: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column], [target], name=f"fk_{table}_{column}", ondelete=ondelete
    )


def _timestamp(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime, nullable=False)


def upgrade() -> None:
    users = op.create_table(
        "users",
        sa.Column("id", sa.Integer, nullable=False),
        sa.Column("username", sa.String, nullable=False),
        _timestamp("created_at"),
        _pk("users", "id"),
        sa.UniqueConstraint("username", name="uq_users_username"),
    )
    now = datetime.now(UTC)
    op.bulk_insert(
        users,
        [
            {"id": 0, "username": "anonymous", "created_at": now},
            {"id": 1, "username": "admin", "created_at": now},
        ],
    )

    op.create_table(
        "galleries",
        sa.Column("id", sa.Integer, nullable=False),
        sa.Column("name", sa.String, nullable=False),
        sa.Column("path", sa.String, nullable=False),
        sa.Column("recursive", sa.Boolean, nullable=False),
        sa.Column("is_default", sa.Boolean, nullable=False),
        sa.Column("active", sa.Boolean, nullable=False),
        _timestamp("created_at"),
        _pk("galleries", "id"),
        sa.UniqueConstraint("name", name="uq_galleries_name"),
    )

    op.create_table(
        "images",
        sa.Column("id", sa.Integer, nullable=False),
        sa.Column("gallery_id", sa.Integer, nullable=False),
        sa.Column("file_path", sa.String, nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("metadata", sa.JSON, nullable=False),
        _timestamp("created_at"),
        _timestamp("updated_at"),
        _pk("images", "id"),
        _fk("images", "gallery_id", "galleries.id", "CASCADE"),
        sa.UniqueConstraint(
            "gallery_id", "file_path", name="uq_images_gallery_id_file_path"
        ),
    )
    op.create_index("ix_images_sha256", "images", ["sha256"])

    op.create_table(
        "labels",
        sa.Column("id", sa.Integer, nullable=False),
        sa.Column("name", sa.String, nullable=False),
        sa.Column("description", sa.String, nullable=False),
        _timestamp("created_at"),
        _pk("labels", "id"),
        sa.UniqueConstraint("name", name="uq_labels_name"),
    )

    op.create_table(
        "image_labels",
        sa.Column("image_sha256", sa.String(64), nullable=False),
        sa.Column("label_id", sa.Integer, nullable=False),
        sa.Column("image_id", sa.Integer, nullable=True),
        _timestamp("created_at"),
        _pk("image_labels", "image_sha256", "label_id"),
        _fk("image_labels", "label_id", "labels.id", "CASCADE"),
        _fk("image_labels", "image_id", "images.id", "SET NULL"),
    )
    op.create_index("ix_image_labels_image_id", "image_labels", ["image_id"])

    op.create_table(
        "image_ratings",
        sa.Column("id", sa.Integer, nullable=False),
        sa.Column("user_id", sa.Integer, nullable=False),
        sa.Column("image_id", sa.Integer, nullable=True),
        sa.Column("image_sha256", sa.String(64), nullable=False),
        sa.Column("rating", sa.Integer, nullable=False),
        sa.Column("flagged", sa.Boolean, nullable=False),
        _timestamp("created_at"),
        _timestamp("updated_at"),
        _pk("image_ratings", "id"),
        _fk("image_ratings", "user_id", "users.id", "CASCADE"),
        _fk("image_ratings", "image_id", "images.id", "SET NULL"),
        sa.UniqueConstraint(
            "user_id", "image_sha256", name="uq_image_ratings_user_id_image_sha256"
        ),
        sa.CheckConstraint(
            "rating BETWEEN 0 AND 5", name="ck_image_ratings_rating_range"
        ),
    )
    op.create_index("ix_image_ratings_image_id", "image_ratings", ["image_id"])
    op.create_index("ix_image_ratings_image_sha256", "image_ratings", ["image_sha256"])


def downgrade() -> None:
    for table in (
        "image_ratings",
        "image_labels",
        "labels",
        "images",
        "galleries",
        "users",
    ):
        op.drop_table(table)
