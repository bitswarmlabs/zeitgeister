"""ORM mapping of the current schema. Changes here need a new migration."""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    CheckConstraint,
    ForeignKey,
    Index,
    MetaData,
    String,
    Text,
    UniqueConstraint,
    false,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(unique=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class GalleryRecord(Base):
    __tablename__ = "galleries"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True)
    path: Mapped[str]
    recursive: Mapped[bool] = mapped_column(default=False)
    is_default: Mapped[bool] = mapped_column(default=False)
    # False once a gallery leaves the config; its rows are kept.
    active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    weight: Mapped[int] = mapped_column(default=0, server_default="0")
    sort_value: Mapped[str] = mapped_column(default="", server_default="")
    # While locked, the gallery's static pages are frozen.
    static_locked: Mapped[bool] = mapped_column(default=False, server_default=false())
    # JSON of the permanently saved theme and colour filter; None means the defaults.
    look: Mapped[str | None] = mapped_column(Text, default=None)


class SectionRecord(Base):
    __tablename__ = "sections"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(unique=True)  # the `id` in the config
    name: Mapped[str]
    is_default: Mapped[bool] = mapped_column(default=False)
    weight: Mapped[int] = mapped_column(default=0)
    # False once a section leaves the config; its rows are kept.
    active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class GallerySection(Base):
    """Membership: a gallery can be in many sections and a section holds many galleries."""

    __tablename__ = "gallery_sections"

    gallery_id: Mapped[int] = mapped_column(
        ForeignKey("galleries.id", ondelete="CASCADE"), primary_key=True
    )
    section_id: Mapped[int] = mapped_column(
        ForeignKey("sections.id", ondelete="CASCADE"), primary_key=True, index=True
    )


class DirectoryCover(Base):
    """Chosen cover per directory, so every gallery showing it agrees."""

    __tablename__ = "directory_covers"

    path: Mapped[str] = mapped_column(primary_key=True)  # absolute directory
    # Content hash, so the chosen cover survives renames and moves.
    cover_sha256: Mapped[str] = mapped_column(String(64))


class Media(Base):
    """Index of every media file; type-specific details live in Image and Video."""

    __tablename__ = "media"
    __table_args__ = (
        UniqueConstraint("gid", "file_path"),
        CheckConstraint("type IN ('image', 'video')", name="type"),
        Index("ix_media_gid_missing", "gid", "missing"),
    )

    mid: Mapped[int] = mapped_column(primary_key=True)
    gid: Mapped[int] = mapped_column(ForeignKey("galleries.id", ondelete="CASCADE"))
    uid: Mapped[int] = mapped_column(ForeignKey("users.id"), default=1)
    type: Mapped[str]
    file_path: Mapped[str]
    mime_type: Mapped[str]
    size: Mapped[int]
    mtime_ns: Mapped[int]
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    missing: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)


class _Details:
    mid: Mapped[int] = mapped_column(
        ForeignKey("media.mid", ondelete="CASCADE"),
        primary_key=True,
        autoincrement=False,
    )
    width: Mapped[int | None]
    height: Mapped[int | None]


class Image(_Details, Base):
    __tablename__ = "images"

    # `metadata` is reserved by SQLAlchemy for the attribute name only.
    image_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSON, default=dict
    )


class Video(_Details, Base):
    __tablename__ = "videos"

    duration_ms: Mapped[int | None]
    video_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSON, default=dict
    )


class Label(Base):
    __tablename__ = "labels"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True)
    description: Mapped[str] = mapped_column(default="")
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class ImageLabel(Base):
    """Keyed by content hash, so labels outlive moves and renames."""

    __tablename__ = "image_labels"

    image_sha256: Mapped[str] = mapped_column(String(64), primary_key=True)
    label_id: Mapped[int] = mapped_column(
        ForeignKey("labels.id", ondelete="CASCADE"), primary_key=True
    )
    media_id: Mapped[int | None] = mapped_column(
        ForeignKey("media.mid", ondelete="SET NULL"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class ViewSetting(Base):
    """A user's filter and sort choices for one gallery."""

    __tablename__ = "view_settings"
    __table_args__ = (
        UniqueConstraint("user_id", "gallery_id"),
        CheckConstraint("min_rating BETWEEN 0 AND 5", name="min_rating_range"),
        CheckConstraint("flagged IN ('any', 'only', 'hide')", name="flagged"),
        CheckConstraint(
            "sort IN ('name', 'rating', 'flagged', 'added', 'modified')", name="sort"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    gallery_id: Mapped[int] = mapped_column(
        ForeignKey("galleries.id", ondelete="CASCADE")
    )
    min_rating: Mapped[int] = mapped_column(default=0)
    flagged: Mapped[str] = mapped_column(default="any")
    name_contains: Mapped[str] = mapped_column(default="")
    sort: Mapped[str] = mapped_column(default="name")
    descending: Mapped[bool] = mapped_column(default=False)
    show_hidden: Mapped[bool] = mapped_column(default=False, server_default=false())
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)


class HiddenMedia(Base):
    """Content hidden from one gallery's pages and slideshows, for everyone.

    Keyed by content hash, so a renamed or moved file stays hidden in its gallery, while
    a copy in another gallery is not hidden there.
    """

    __tablename__ = "hidden_media"

    gid: Mapped[int] = mapped_column(
        ForeignKey("galleries.id", ondelete="CASCADE"), primary_key=True
    )
    sha256: Mapped[str] = mapped_column(String(64), primary_key=True)


class ImageRating(Base):
    """One user's rating and flag for a piece of content."""

    __tablename__ = "image_ratings"
    __table_args__ = (
        UniqueConstraint("user_id", "image_sha256"),
        CheckConstraint("rating BETWEEN 0 AND 5", name="rating_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    media_id: Mapped[int | None] = mapped_column(
        ForeignKey("media.mid", ondelete="SET NULL"), index=True
    )
    image_sha256: Mapped[str] = mapped_column(String(64), index=True)
    rating: Mapped[int] = mapped_column(default=0)
    flagged: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)
