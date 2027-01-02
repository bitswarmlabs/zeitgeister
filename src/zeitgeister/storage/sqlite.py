import json
import logging
import random
from collections.abc import Collection, Sequence
from dataclasses import asdict, fields
from datetime import datetime
from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config as AlembicConfig
from alembic.script import ScriptDirectory
from alembic.util import CommandError
from sqlalchemy import (
    Engine,
    Select,
    create_engine,
    delete,
    event,
    func,
    inspect,
    or_,
    select,
    text,
)
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from zeitgeister.models import (
    DEFAULT_SECTION,
    ContentInfo,
    Gallery,
    Mark,
    MediaDetails,
    MediaItem,
    MediaKind,
    ScannedFile,
    ScanScope,
    Section,
    SyncCounts,
    ViewSettings,
)
from zeitgeister.storage import sync
from zeitgeister.storage.base import (
    JournalEntry,
    MigrationError,
    Storage,
    resulting_version,
)
from zeitgeister.storage.schema import (
    DirectoryCover,
    GalleryRecord,
    GallerySection,
    HiddenMedia,
    Image,
    ImageRating,
    Media,
    SectionRecord,
    Video,
    ViewSetting,
)

MIGRATIONS_DIR = Path(__file__).parent / "migrations"

logger = logging.getLogger(__name__)


def _engine(url: str, *, foreign_keys: bool) -> Engine:
    engine = create_engine(url)

    # pysqlite skips BEGIN before DDL; issue it ourselves so migrations are atomic.
    @event.listens_for(engine, "connect")
    def _connect(dbapi_connection, _record) -> None:
        dbapi_connection.isolation_level = None
        state = "ON" if foreign_keys else "OFF"
        dbapi_connection.execute(f"PRAGMA foreign_keys={state}")

    @event.listens_for(engine, "begin")
    def _begin(connection) -> None:
        options = connection.get_execution_options()
        connection.exec_driver_sql(options.get("sqlite_begin", "BEGIN"))

    return engine


def _images_by_directory(rows) -> dict[str, set[str]]:
    """Content hashes of the images at or beneath each directory, "" being the root."""
    beneath: dict[str, set[str]] = {}
    for file_path, sha256 in rows:
        parts = file_path.split("/")[:-1]
        for depth in range(len(parts) + 1):
            beneath.setdefault("/".join(parts[:depth]), set()).add(sha256)
    return beneath


class SqliteStorage(Storage):
    def __init__(self, database_url: str) -> None:
        self.database_url = database_url
        self.database_path = Path(make_url(database_url).database)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.engine = _engine(database_url, foreign_keys=True)

    def _alembic_config(self) -> AlembicConfig:
        config = AlembicConfig()
        config.set_main_option("script_location", str(MIGRATIONS_DIR))
        return config

    def _alembic(self, operation, revision: str) -> None:
        config = self._alembic_config()
        # Table rebuilds during a migration must not trigger cascades.
        engine = _engine(self.database_url, foreign_keys=False)
        try:
            with engine.connect() as connection:
                config.attributes["connection"] = connection
                operation(config, revision)
        except CommandError:
            raise
        except Exception as exc:
            # Each migration is its own transaction, so the failed one left no trace.
            message = (
                f"Migration failed; database is at user_version "
                f"{self.current_version()}: {exc}"
            )
            logger.exception(message)
            raise MigrationError(message) from exc
        finally:
            engine.dispose()

    def current_version(self) -> int:
        entries = self.history()
        return entries[-1].user_version if entries else 0

    def migrate(self, revision: str = "head") -> None:
        current = self.current_version()
        head = ScriptDirectory.from_config(self._alembic_config()).get_current_head()
        latest = int(head)
        if current > latest:
            message = (
                f"Database user_version {current} is newer than this application "
                f"supports ({latest}); upgrade zeitgeister"
            )
            logger.error(message)
            raise MigrationError(message)
        if current < latest:
            logger.info("Migrating database from user_version %s", current)
        self._alembic(command.upgrade, revision)

    def rollback(self, revision: str = "-1") -> None:
        self._alembic(command.downgrade, revision)

    def history(self) -> list[JournalEntry]:
        if not inspect(self.engine).has_table("migrations"):
            return []
        query = text("SELECT * FROM migrations ORDER BY id")
        with self.engine.connect() as connection:
            return [
                JournalEntry(
                    id=row["id"],
                    revision=row["revision"],
                    name=row["name"],
                    action=row["action"],
                    applied_at=datetime.fromisoformat(row["applied_at"]),
                    # Absent until an older journal has been upgraded.
                    user_version=row.get(
                        "user_version",
                        resulting_version(row["revision"], row["action"]),
                    ),
                )
                for row in connection.execute(query).mappings()
            ]

    def sync_galleries(
        self, galleries: list[Gallery], sections: Sequence[Section] = ()
    ) -> None:
        sections = list(sections)
        if not any(section.is_default for section in sections):
            sections.append(DEFAULT_SECTION)
        default = next(section.id for section in sections if section.is_default)
        with Session(self.engine) as session, session.begin():
            records = {
                record.name: record for record in session.scalars(select(GalleryRecord))
            }
            for record in records.values():
                record.active = False
            for gallery in galleries:
                record = records.get(gallery.name)
                if record is None:
                    record = GalleryRecord(name=gallery.name)
                    session.add(record)
                record.path = str(gallery.path)
                record.recursive = gallery.recursive
                record.is_default = gallery.default
                record.weight = gallery.weight
                record.sort_value = gallery.sort_value
                record.active = True
            session.flush()
            self._sync_sections(session, galleries, sections, default)

    @staticmethod
    def _sync_sections(
        session: Session,
        galleries: list[Gallery],
        sections: list[Section],
        default: str,
    ) -> None:
        stored = {r.slug: r for r in session.scalars(select(SectionRecord))}
        for record in stored.values():
            record.active = False
        for section in sections:
            record = stored.get(section.id)
            if record is None:
                record = SectionRecord(slug=section.id)
                session.add(record)
                stored[section.id] = record
            record.name = section.name
            record.is_default = section.is_default
            record.weight = section.weight
            record.active = True
        session.flush()

        galleries_by_name = {r.name: r for r in session.scalars(select(GalleryRecord))}
        session.execute(delete(GallerySection))
        for gallery in galleries:
            chosen = gallery.sections if gallery.sections is not None else [default]
            for slug in dict.fromkeys(chosen):
                session.add(
                    GallerySection(
                        gallery_id=galleries_by_name[gallery.name].id,
                        section_id=stored[slug].id,
                    )
                )

    def list_sections(self) -> list[tuple[Section, list[str]]]:
        """Active sections by weight then name, with their active galleries' names."""
        with Session(self.engine) as session:
            members: dict[int, list[str]] = {}
            rows = session.execute(
                select(GallerySection.section_id, GalleryRecord.name)
                .join(GalleryRecord, GalleryRecord.id == GallerySection.gallery_id)
                .where(GalleryRecord.active)
            )
            for section_id, name in rows:
                members.setdefault(section_id, []).append(name)
            found = [
                (
                    Section(
                        id=record.slug,
                        name=record.name,
                        is_default=record.is_default,
                        weight=record.weight,
                    ),
                    sorted(members.get(record.id, [])),
                )
                for record in session.scalars(
                    select(SectionRecord).where(SectionRecord.active)
                )
            ]
        return sorted(found, key=lambda pair: pair[0].sort_key)

    def list_galleries(self) -> list[Gallery]:
        query = (
            select(GalleryRecord)
            .where(GalleryRecord.active)
            .order_by(GalleryRecord.weight, GalleryRecord.sort_value, GalleryRecord.id)
        )
        with Session(self.engine) as session:
            slugs: dict[int, list[str]] = {}
            for gallery_id, slug in session.execute(
                select(GallerySection.gallery_id, SectionRecord.slug)
                .join(SectionRecord, SectionRecord.id == GallerySection.section_id)
                .order_by(SectionRecord.id)
            ):
                slugs.setdefault(gallery_id, []).append(slug)
            # Stored rows were validated on the way in; a folder may since have gone.
            return [
                Gallery.model_construct(
                    name=record.name,
                    path=Path(record.path),
                    recursive=record.recursive,
                    default=record.is_default,
                    weight=record.weight,
                    sections=slugs.get(record.id),
                )
                for record in session.scalars(query)
            ]

    def media_stats(self, gallery: str, scope: ScanScope) -> dict[str, tuple[int, int]]:
        with Session(self.engine) as session:
            rows = session.execute(
                select(Media.file_path, Media.size, Media.mtime_ns)
                .join(GalleryRecord, GalleryRecord.id == Media.gid)
                .where(GalleryRecord.name == gallery)
            )
            return {
                path: (size, mtime_ns)
                for path, size, mtime_ns in rows
                if scope.contains(path)
            }

    def apply_scan(
        self,
        gallery: str,
        scope: ScanScope,
        files: Collection[ScannedFile],
        hashed: dict[str, ContentInfo],
        *,
        unreadable_dirs: Collection[str] = (),
        skipped: Collection[str] = (),
    ) -> SyncCounts:
        # Take the write lock up front: upgrading a read lock fails without waiting.
        engine = self.engine.execution_options(sqlite_begin="BEGIN IMMEDIATE")
        with Session(engine) as session, session.begin():
            gid = session.scalar(
                select(GalleryRecord.id).where(
                    GalleryRecord.name == gallery, GalleryRecord.active
                )
            )
            if gid is None:
                raise LookupError(f"No active gallery named {gallery!r}")
            return sync.apply_scan(
                session, gid, scope, files, hashed, unreadable_dirs, skipped
            )

    def list_media(self, gallery: str, scope: ScanScope) -> list[MediaItem]:
        query = self._present_media(gallery)
        with Session(self.engine) as session:
            items = [
                _item(row)
                for row in session.scalars(query)
                if scope.contains(row.file_path)
            ]
        return sorted(items, key=_filename_order)

    def list_media_details(self, gallery: str, scope: ScanScope) -> list[MediaDetails]:
        query = self._present_details(gallery)
        with Session(self.engine) as session:
            items = [
                _details(*found)
                for found in session.execute(query)
                if scope.contains(found[0].file_path)
            ]
        return sorted(items, key=_filename_order)

    def first_image(self, gallery: str) -> MediaItem | None:
        query = (
            self._present_media(gallery)
            .where(Media.type == MediaKind.IMAGE.value)
            .order_by(Media.file_path)
            .limit(1)
        )
        with Session(self.engine) as session:
            row = session.scalar(query)
            return _item(row) if row else None

    def find_media(self, gallery: str, path: str) -> MediaItem | None:
        query = self._present_media(gallery).where(Media.file_path == path)
        with Session(self.engine) as session:
            row = session.scalar(query)
            return _item(row) if row else None

    def media_details(self, gallery: str, path: str) -> MediaDetails | None:
        query = self._present_details(gallery).where(Media.file_path == path)
        with Session(self.engine) as session:
            found = session.execute(query).first()
            return _details(*found) if found else None

    def covers(self, gallery: str) -> dict[str, str]:
        with Session(self.engine) as session:
            root = session.scalar(
                select(GalleryRecord.path).where(
                    GalleryRecord.name == gallery, GalleryRecord.active
                )
            )
            if root is None:
                return {}
            root = root.rstrip("/")
            return {
                row.path.removeprefix(root).lstrip("/"): row.cover_sha256
                for row in session.scalars(select(DirectoryCover))
                if row.path == root or row.path.startswith(f"{root}/")
            }

    def ensure_covers(self, gallery: str) -> dict[str, str]:
        """Covers by directory, picking one at random wherever there is none usable.

        A directory has no usable cover when none was chosen, or the chosen image was
        deleted. The pick is stored, so it stays put.
        """
        chosen = self.covers(gallery)
        with Session(self.engine) as session:
            root = session.scalar(
                select(GalleryRecord.path).where(
                    GalleryRecord.name == gallery, GalleryRecord.active
                )
            )
            rows = session.execute(
                self._present_media(gallery)
                .where(Media.type == MediaKind.IMAGE.value)
                .with_only_columns(Media.file_path, Media.sha256)
            ).all()
        if root is None:
            return chosen
        beneath = _images_by_directory(rows)
        picks = {
            directory: random.choice(sorted(hashes))
            for directory, hashes in beneath.items()
            if chosen.get(directory) not in hashes
        }
        if picks:
            self._store_covers(root, picks)
            chosen.update(picks)
        return chosen

    def _store_covers(self, root: str, covers: dict[str, str]) -> None:
        root = root.rstrip("/")
        engine = self.engine.execution_options(sqlite_begin="BEGIN IMMEDIATE")
        with Session(engine) as session, session.begin():
            for directory, sha256 in covers.items():
                session.merge(
                    DirectoryCover(
                        path=f"{root}/{directory}" if directory else root,
                        cover_sha256=sha256,
                    )
                )

    def clear_cover(self, gallery: str, subdir: str = "") -> bool:
        """Drop the chosen cover of a directory for another, picked at random."""
        before = self.covers(gallery).get(subdir)
        with Session(self.engine) as session:
            root = session.scalar(
                select(GalleryRecord.path).where(
                    GalleryRecord.name == gallery, GalleryRecord.active
                )
            )
            rows = session.execute(
                self._present_media(gallery)
                .where(Media.type == MediaKind.IMAGE.value)
                .with_only_columns(Media.file_path, Media.sha256)
            ).all()
        if root is None:
            return False
        hashes = _images_by_directory(rows).get(subdir, set())
        others = hashes - {before} if before else hashes
        if not hashes:
            return False
        self._store_covers(root, {subdir: random.choice(sorted(others or hashes))})
        return True

    def get_cover(self, gallery: str, subdir: str = "") -> MediaItem | None:
        chosen = self.ensure_covers(gallery).get(subdir)
        scope = ScanScope(subdir, recursive=True)
        images = [
            item
            for item in self.list_media(gallery, scope)
            if item.kind is MediaKind.IMAGE
        ]
        for item in images:
            if item.sha256 == chosen:
                return item
        if not subdir:
            return self.first_image(gallery)
        return min(images, key=lambda item: item.path, default=None)

    def set_cover(self, gallery: str, sha256: str, subdir: str = "") -> bool:
        scope = ScanScope(subdir, recursive=True)
        engine = self.engine.execution_options(sqlite_begin="BEGIN IMMEDIATE")
        with Session(engine) as session, session.begin():
            rows = session.execute(
                self._present_media(gallery)
                .where(
                    Media.type == MediaKind.IMAGE.value,
                    Media.sha256 == sha256,
                )
                .with_only_columns(Media.file_path, GalleryRecord.path)
            ).all()
            if not any(scope.contains(path) for path, _ in rows):
                return False
            root = rows[0].path.rstrip("/")
            session.merge(
                DirectoryCover(
                    path=f"{root}/{subdir}" if subdir else root,
                    cover_sha256=sha256,
                )
            )
            return True

    def find_image_source(self, sha256: str) -> tuple[Path, str] | None:
        query = (
            select(GalleryRecord.path, Media.file_path)
            .join(GalleryRecord, GalleryRecord.id == Media.gid)
            .where(
                Media.sha256 == sha256,
                Media.type == MediaKind.IMAGE.value,
                ~Media.missing,
                GalleryRecord.active,
            )
            .order_by(Media.mid)
            .limit(1)
        )
        with Session(self.engine) as session:
            row = session.execute(query).first()
            return (Path(row.path), row.file_path) if row else None

    def _present_media(self, gallery: str) -> Select[tuple[Media]]:
        return (
            select(Media)
            .join(GalleryRecord, GalleryRecord.id == Media.gid)
            .where(GalleryRecord.name == gallery, GalleryRecord.active, ~Media.missing)
        )

    def marks(self, gallery: str, scope: ScanScope, user_id: int) -> dict[str, Mark]:
        query = (
            self._present_media(gallery)
            .outerjoin(
                ImageRating,
                (ImageRating.image_sha256 == Media.sha256)
                & (ImageRating.user_id == user_id),
            )
            .outerjoin(
                HiddenMedia,
                (HiddenMedia.sha256 == Media.sha256) & (HiddenMedia.gid == Media.gid),
            )
            .with_only_columns(
                Media.file_path,
                Media.sha256,
                ImageRating.rating,
                ImageRating.flagged,
                HiddenMedia.sha256.is_not(None),
            )
            .where(or_(ImageRating.id.is_not(None), HiddenMedia.sha256.is_not(None)))
        )
        with Session(self.engine) as session:
            return {
                sha256: Mark(rating or 0, bool(flagged), bool(hidden))
                for path, sha256, rating, flagged, hidden in session.execute(query)
                if scope.contains(path)
            }

    def set_rating(
        self, gallery: str, path: str, rating: int, user_id: int
    ) -> Mark | None:
        if rating not in range(6):
            raise ValueError(f"rating must be 0-5, not {rating!r}")
        return self._set_mark(gallery, path, user_id, "rating", rating)

    def set_flag(
        self, gallery: str, path: str, flagged: bool, user_id: int
    ) -> Mark | None:
        return self._set_mark(gallery, path, user_id, "flagged", flagged)

    def _set_mark(
        self, gallery: str, path: str, user_id: int, field: str, value: int | bool
    ) -> Mark | None:
        engine = self.engine.execution_options(sqlite_begin="BEGIN IMMEDIATE")
        with Session(engine) as session, session.begin():
            media = session.scalar(
                self._present_media(gallery).where(Media.file_path == path)
            )
            if media is None:
                return None
            record = session.scalar(
                select(ImageRating).where(
                    ImageRating.user_id == user_id,
                    ImageRating.image_sha256 == media.sha256,
                )
            )
            if record is None:
                record = ImageRating(
                    user_id=user_id,
                    image_sha256=media.sha256,
                    rating=0,
                    flagged=False,
                )
                session.add(record)
            record.media_id = media.mid
            setattr(record, field, value)
            hidden = session.get(HiddenMedia, (media.gid, media.sha256)) is not None
            return Mark(record.rating, record.flagged, hidden)

    def set_hidden(
        self, gallery: str, path: str, hidden: bool, user_id: int
    ) -> Mark | None:
        engine = self.engine.execution_options(sqlite_begin="BEGIN IMMEDIATE")
        with Session(engine) as session, session.begin():
            media = session.scalar(
                self._present_media(gallery).where(Media.file_path == path)
            )
            if media is None:
                return None
            record = session.get(HiddenMedia, (media.gid, media.sha256))
            if hidden and record is None:
                session.add(HiddenMedia(gid=media.gid, sha256=media.sha256))
            elif not hidden and record is not None:
                session.delete(record)
            rating = session.scalar(
                select(ImageRating).where(
                    ImageRating.user_id == user_id,
                    ImageRating.image_sha256 == media.sha256,
                )
            )
            return Mark(
                rating.rating if rating else 0,
                bool(rating and rating.flagged),
                hidden,
            )

    def get_view_settings(self, gallery: str, user_id: int) -> ViewSettings:
        query = (
            select(ViewSetting)
            .join(GalleryRecord, GalleryRecord.id == ViewSetting.gallery_id)
            .where(GalleryRecord.name == gallery, ViewSetting.user_id == user_id)
        )
        with Session(self.engine) as session:
            row = session.scalar(query)
            if row is None:
                return ViewSettings()
            return ViewSettings(
                **{f.name: getattr(row, f.name) for f in fields(ViewSettings)}
            )

    def set_view_settings(
        self, gallery: str, settings: ViewSettings, user_id: int
    ) -> bool:
        engine = self.engine.execution_options(sqlite_begin="BEGIN IMMEDIATE")
        with Session(engine) as session, session.begin():
            gid = session.scalar(
                select(GalleryRecord.id).where(
                    GalleryRecord.name == gallery, GalleryRecord.active
                )
            )
            if gid is None:
                return False
            row = session.scalar(
                select(ViewSetting).where(
                    ViewSetting.user_id == user_id, ViewSetting.gallery_id == gid
                )
            )
            if row is None:
                row = ViewSetting(user_id=user_id, gallery_id=gid)
                session.add(row)
            for name, value in asdict(settings).items():
                setattr(row, name, value)
            return True

    def _present_details(
        self, gallery: str
    ) -> Select[tuple[Media, int | None, int | None]]:
        return (
            self._present_media(gallery)
            .add_columns(
                func.coalesce(Image.width, Video.width),
                func.coalesce(Image.height, Video.height),
            )
            .outerjoin(Image, Image.mid == Media.mid)
            .outerjoin(Video, Video.mid == Media.mid)
        )

    def is_static_locked(self, gallery: str) -> bool:
        with Session(self.engine) as session:
            return bool(
                session.scalar(
                    select(GalleryRecord.static_locked).where(
                        GalleryRecord.name == gallery, GalleryRecord.active
                    )
                )
            )

    def set_static_locked(self, gallery: str, locked: bool) -> bool:
        with Session(self.engine) as session, session.begin():
            record = session.scalar(
                select(GalleryRecord).where(
                    GalleryRecord.name == gallery, GalleryRecord.active
                )
            )
            if record is None:
                return False
            record.static_locked = locked
            return True

    def get_look(self, gallery: str) -> dict[str, Any] | None:
        with Session(self.engine) as session:
            stored = session.scalar(
                select(GalleryRecord.look).where(
                    GalleryRecord.name == gallery, GalleryRecord.active
                )
            )
        return json.loads(stored) if stored else None

    def set_look(self, gallery: str, look: dict[str, Any] | None) -> bool:
        with Session(self.engine) as session, session.begin():
            record = session.scalar(
                select(GalleryRecord).where(
                    GalleryRecord.name == gallery, GalleryRecord.active
                )
            )
            if record is None:
                return False
            record.look = None if look is None else json.dumps(look)
            return True

    def close(self) -> None:
        self.engine.dispose()


def _filename_order(item: MediaItem) -> tuple[str, str]:
    return item.path.rpartition("/")[2].casefold(), item.path


def _details(row: Media, width: int | None, height: int | None) -> MediaDetails:
    return MediaDetails(
        **vars(_item(row)),
        size=row.size,
        mtime_ns=row.mtime_ns,
        added_at=row.created_at.timestamp(),
        width=width,
        height=height,
    )


def _item(row: Media) -> MediaItem:
    return MediaItem(
        path=row.file_path,
        kind=MediaKind(row.type),
        mime_type=row.mime_type,
        sha256=row.sha256,
    )
