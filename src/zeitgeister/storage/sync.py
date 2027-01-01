"""Apply a scan to the media index. Runs inside the caller's transaction."""

from collections import defaultdict
from collections.abc import Collection

from sqlalchemy import exists, func, select, update
from sqlalchemy.orm import Session

from zeitgeister.models import (
    ContentInfo,
    MediaKind,
    ScannedFile,
    ScanScope,
    SyncCounts,
    is_under,
)
from zeitgeister.storage.schema import (
    GalleryRecord,
    Image,
    ImageLabel,
    ImageRating,
    Media,
    Video,
)


def apply_scan(
    session: Session,
    gid: int,
    scope: ScanScope,
    files: Collection[ScannedFile],
    hashed: dict[str, ContentInfo],
    unreadable_dirs: Collection[str],
    skipped: Collection[str],
) -> SyncCounts:
    rows = {
        row.file_path: row
        for row in session.scalars(
            select(Media).where(Media.gid == gid).order_by(Media.mid)
        )
    }
    present = {file.path for file in files} | set(skipped)

    newly_missing: set[int] = set()
    for path, row in rows.items():
        if (
            not row.missing
            and path not in present
            and scope.contains(path)
            and not any(is_under(path, directory) for directory in unreadable_dirs)
        ):
            row.missing = True
            newly_missing.add(row.mid)

    # Missing rows that a new path with the same content may take over.
    movable: defaultdict[tuple[str, str], list[Media]] = defaultdict(list)
    for path, row in rows.items():
        if row.missing and path not in present:
            movable[row.sha256, row.type].append(row)

    added = updated = moved = restored = 0
    for file in files:
        if file.path in skipped:
            continue
        info = hashed.get(file.path)
        row = rows.get(file.path)
        if row is None:
            if info is None:
                continue
            candidates = movable.get((info.sha256, file.kind.value))
            if candidates:
                row = candidates.pop(0)
                newly_missing.discard(row.mid)
                row.missing = False
                _update(row, file, info)
                moved += 1
            else:
                row = Media(gid=gid, missing=False)
                _update(row, file, info)
                session.add(row)
                session.flush()
                _save_details(session, row.mid, file.kind, info)
                added += 1
            continue

        changed = info is not None and (
            (row.size, row.mtime_ns, row.sha256, row.type, row.mime_type)
            != (file.size, file.mtime_ns, info.sha256, file.kind, file.mime_type)
        )
        if row.missing:
            row.missing = False
            restored += 1
        elif changed:
            updated += 1
        if changed:
            _update(row, file, info)
            _save_details(session, row.mid, file.kind, info)

    session.flush()
    _relink(session)
    total = session.scalars(
        select(Media.file_path).where(Media.gid == gid, ~Media.missing)
    )
    return SyncCounts(
        added=added,
        updated=updated,
        moved=moved,
        restored=restored,
        missing=len(newly_missing),
        total=sum(scope.contains(path) for path in total),
    )


def _update(row: Media, file: ScannedFile, info: ContentInfo) -> None:
    row.file_path = file.path
    row.type = file.kind.value
    row.mime_type = file.mime_type
    row.size = file.size
    row.mtime_ns = file.mtime_ns
    row.sha256 = info.sha256


def _save_details(
    session: Session, mid: int, kind: MediaKind, info: ContentInfo
) -> None:
    """Keep exactly one details row, in the table matching the media type."""
    model, other = (Image, Video) if kind is MediaKind.IMAGE else (Video, Image)
    if stale := session.get(other, mid):
        session.delete(stale)
    details = session.get(model, mid)
    if details is None:
        details = model(mid=mid)
        session.add(details)
    details.width = info.width
    details.height = info.height


def _relink(session: Session) -> None:
    """Point ratings and labels at a present media row holding their content."""
    for model in (ImageRating, ImageLabel):
        same_content = Media.sha256 == model.image_sha256
        linked = (Media.mid == model.media_id) & same_content
        present = (
            select(Media.mid)
            .join(GalleryRecord, GalleryRecord.id == Media.gid)
            .where(same_content, ~Media.missing, GalleryRecord.active)
            .order_by(Media.mid)
            .limit(1)
        )
        values = {
            "media_id": func.coalesce(
                present.scalar_subquery(),
                select(Media.mid).where(linked).scalar_subquery(),
            )
        }
        if model is ImageRating:
            values["updated_at"] = ImageRating.updated_at  # not a user edit
        session.execute(
            update(model)
            .where(~exists(select(Media.mid).where(linked, ~Media.missing)))
            .values(values)
            .execution_options(synchronize_session=False)
        )
