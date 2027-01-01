"""media index with image and video details

Downgrading drops all video rows, because version 1 cannot represent them.
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("updated_at", sa.DateTime, nullable=False),
    ]


def _fk(table: str, column: str, target: str, ondelete: str | None = None):
    return sa.ForeignKeyConstraint(
        [column], [target], name=f"fk_{table}_{column}", ondelete=ondelete
    )


def _details(table: str, *columns: sa.Column, name: str | None = None) -> None:
    op.create_table(
        name or table,
        sa.Column("mid", sa.Integer, nullable=False, autoincrement=False),
        sa.Column("width", sa.Integer, nullable=True),
        sa.Column("height", sa.Integer, nullable=True),
        *columns,
        sa.Column("metadata", sa.JSON, nullable=False),
        sa.PrimaryKeyConstraint("mid", name=f"pk_{table}"),
        _fk(table, "mid", "media.mid", "CASCADE"),
    )


def _relink(table: str, old: str, new: str, target: str) -> None:
    """Rename a nullable link column and point it at another table."""
    target_table, target_column = target.split(".")
    with op.batch_alter_table(table) as batch:
        batch.drop_index(f"ix_{table}_{old}")
        batch.drop_constraint(f"fk_{table}_{old}", type_="foreignkey")
        batch.alter_column(old, new_column_name=new)
    # Batch mode only knows the new column name once the rename is done.
    with op.batch_alter_table(table) as batch:
        batch.create_foreign_key(
            f"fk_{table}_{new}",
            target_table,
            [new],
            [target_column],
            ondelete="SET NULL",
        )
    op.create_index(f"ix_{table}_{new}", table, [new])


def upgrade() -> None:
    op.create_table(
        "media",
        sa.Column("mid", sa.Integer, nullable=False),
        sa.Column("gid", sa.Integer, nullable=False),
        sa.Column("uid", sa.Integer, nullable=False),
        sa.Column("type", sa.String, nullable=False),
        sa.Column("file_path", sa.String, nullable=False),
        sa.Column("mime_type", sa.String, nullable=False),
        sa.Column("size", sa.Integer, nullable=False),
        sa.Column("mtime_ns", sa.Integer, nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("missing", sa.Boolean, nullable=False),
        *_timestamps(),
        sa.PrimaryKeyConstraint("mid", name="pk_media"),
        _fk("media", "gid", "galleries.id", "CASCADE"),
        _fk("media", "uid", "users.id"),
        sa.UniqueConstraint("gid", "file_path", name="uq_media_gid_file_path"),
        sa.CheckConstraint("type IN ('image', 'video')", name="ck_media_type"),
    )
    op.create_index("ix_media_sha256", "media", ["sha256"])
    op.create_index("ix_media_gid_missing", "media", ["gid", "missing"])

    # Zero size and mtime make the next scan rehash these files.
    op.execute(
        """
        INSERT INTO media (mid, gid, uid, type, file_path, mime_type, size, mtime_ns,
                           sha256, missing, created_at, updated_at)
        SELECT id, gallery_id, 1, 'image', file_path,
               CASE
                   WHEN lower(file_path) LIKE '%.png' THEN 'image/png'
                   WHEN lower(file_path) LIKE '%.gif' THEN 'image/gif'
                   WHEN lower(file_path) LIKE '%.webp' THEN 'image/webp'
                   ELSE 'image/jpeg'
               END,
               0, 0, sha256, 0, created_at, updated_at
        FROM images
        """
    )

    _relink("image_ratings", "image_id", "media_id", "media.mid")
    _relink("image_labels", "image_id", "media_id", "media.mid")

    _details("images", name="images_new")
    op.execute("INSERT INTO images_new (mid, metadata) SELECT id, metadata FROM images")
    op.drop_table("images")
    op.rename_table("images_new", "images")

    _details("videos", sa.Column("duration_ms", sa.Integer, nullable=True))


def downgrade() -> None:
    for table in ("image_ratings", "image_labels"):
        op.execute(
            f"UPDATE {table} SET media_id = NULL WHERE media_id IN "
            "(SELECT mid FROM media WHERE type != 'image')"
        )

    op.create_table(
        "images_old",
        sa.Column("id", sa.Integer, nullable=False),
        sa.Column("gallery_id", sa.Integer, nullable=False),
        sa.Column("file_path", sa.String, nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("metadata", sa.JSON, nullable=False),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name="pk_images"),
        _fk("images", "gallery_id", "galleries.id", "CASCADE"),
        sa.UniqueConstraint(
            "gallery_id", "file_path", name="uq_images_gallery_id_file_path"
        ),
    )
    op.execute(
        """
        INSERT INTO images_old
        SELECT media.mid, media.gid, media.file_path, media.sha256,
               coalesce(images.metadata, '{}'), media.created_at, media.updated_at
        FROM media LEFT JOIN images ON images.mid = media.mid
        WHERE media.type = 'image'
        """
    )
    op.drop_table("images")
    op.rename_table("images_old", "images")
    op.create_index("ix_images_sha256", "images", ["sha256"])

    _relink("image_ratings", "media_id", "image_id", "images.id")
    _relink("image_labels", "media_id", "image_id", "images.id")

    op.drop_table("videos")
    op.drop_table("media")
