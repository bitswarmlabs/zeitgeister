from abc import ABC, abstractmethod
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from zeitgeister.models import (
    ContentInfo,
    Gallery,
    Mark,
    MediaDetails,
    MediaItem,
    ScannedFile,
    ScanScope,
    Section,
    SyncCounts,
    ViewSettings,
)


@dataclass(frozen=True)
class JournalEntry:
    id: int
    revision: str
    name: str
    action: str
    applied_at: datetime
    user_version: int


class MigrationError(RuntimeError):
    pass


def resulting_version(revision: str, action: str) -> int:
    """Schema `user_version` after `action`; revisions are numbered 0001, 0002, ..."""
    return int(revision) if action == "upgrade" else int(revision) - 1


class Storage(ABC):
    @abstractmethod
    def current_version(self) -> int: ...

    @abstractmethod
    def migrate(self, revision: str = "head") -> None: ...

    @abstractmethod
    def rollback(self, revision: str = "-1") -> None: ...

    @abstractmethod
    def history(self) -> list[JournalEntry]: ...

    @abstractmethod
    def sync_galleries(
        self, galleries: list[Gallery], sections: Sequence[Section] = ()
    ) -> None:
        """Record the configured galleries and sections, and who is in which.

        A gallery without `sections` joins the default section; with none given,
        that is a built-in "Default".
        """

    @abstractmethod
    def list_sections(self) -> list[tuple[Section, list[str]]]:
        """Active sections by weight then name, each with its active galleries' names."""

    @abstractmethod
    def list_galleries(self) -> list[Gallery]: ...

    @abstractmethod
    def media_stats(self, gallery: str, scope: ScanScope) -> dict[str, tuple[int, int]]:
        """Stored (size, mtime_ns) by path, for every media row in scope."""

    @abstractmethod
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
        """Record a scan of an active gallery in one transaction.

        `hashed` must cover every file that is new or whose stats changed.
        """

    @abstractmethod
    def list_media(self, gallery: str, scope: ScanScope) -> list[MediaItem]:
        """Present media in scope, ordered by filename."""

    @abstractmethod
    def list_media_details(self, gallery: str, scope: ScanScope) -> list[MediaDetails]:
        """Like `list_media`, with size, mtime and dimensions."""

    @abstractmethod
    def first_image(self, gallery: str) -> MediaItem | None:
        """The present image with the smallest path in an active gallery."""

    @abstractmethod
    def find_media(self, gallery: str, path: str) -> MediaItem | None:
        """A present media row of an active gallery."""

    @abstractmethod
    def media_details(self, gallery: str, path: str) -> MediaDetails | None:
        """Like `find_media`, with size, mtime and dimensions."""

    @abstractmethod
    def covers(self, gallery: str) -> dict[str, str]:
        """Chosen cover hashes of the gallery's directories, by path relative to its root."""

    @abstractmethod
    def ensure_covers(self, gallery: str) -> dict[str, str]:
        """Covers by directory; a directory without a usable one gets a random image."""

    @abstractmethod
    def clear_cover(self, gallery: str, subdir: str = "") -> bool:
        """Replace a directory's chosen cover with another image picked at random."""

    @abstractmethod
    def get_cover(self, gallery: str, subdir: str = "") -> MediaItem | None:
        """A directory's chosen cover if still a present image, else its first image."""

    @abstractmethod
    def set_cover(self, gallery: str, sha256: str, subdir: str = "") -> bool:
        """Choose a present image under a directory of an active gallery.

        The choice belongs to the directory itself, so it holds in every gallery that
        shows it. False if there is no such image.
        """

    @abstractmethod
    def find_image_source(self, sha256: str) -> tuple[Path, str] | None:
        """Gallery root and relative path of a present image with this hash."""

    @abstractmethod
    def marks(self, gallery: str, scope: ScanScope, user_id: int) -> dict[str, Mark]:
        """A user's ratings and flags, and what is hidden, by content hash, for present media in scope."""

    @abstractmethod
    def set_rating(
        self, gallery: str, path: str, rating: int, user_id: int
    ) -> Mark | None:
        """Rate a present file (0 clears); None if there is no such file."""

    @abstractmethod
    def set_flag(
        self, gallery: str, path: str, flagged: bool, user_id: int
    ) -> Mark | None:
        """Flag or unflag a present file; None if there is no such file."""

    @abstractmethod
    def set_hidden(
        self, gallery: str, path: str, hidden: bool, user_id: int
    ) -> Mark | None:
        """Hide or show a present file for everyone; None if there is no such file."""

    @abstractmethod
    def get_view_settings(self, gallery: str, user_id: int) -> ViewSettings:
        """The stored settings, or the defaults."""

    @abstractmethod
    def set_view_settings(
        self, gallery: str, settings: ViewSettings, user_id: int
    ) -> bool:
        """Store settings for an active gallery; False if there is none."""

    @abstractmethod
    def is_static_locked(self, gallery: str) -> bool:
        """Whether the gallery's static pages are frozen."""

    @abstractmethod
    def set_static_locked(self, gallery: str, locked: bool) -> bool:
        """Lock or unlock an active gallery; False if there is none."""

    @abstractmethod
    def get_look(self, gallery: str) -> dict[str, Any] | None:
        """The gallery's permanently saved look, or None."""

    @abstractmethod
    def set_look(self, gallery: str, look: dict[str, Any] | None) -> bool:
        """Save (or with None, clear) the look of an active gallery; False if there is none."""

    @abstractmethod
    def close(self) -> None: ...
