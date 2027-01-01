from dataclasses import dataclass
from enum import StrEnum
from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    DirectoryPath,
    Field,
    StrictBool,
    StringConstraints,
)

NonEmptyStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Gallery(Model):
    name: NonEmptyStr
    display_name: NonEmptyStr | None = None
    path: DirectoryPath = Field(description="Existing directory holding the media")
    recursive: StrictBool = False
    default: StrictBool = False

    @property
    def title(self) -> str:
        return self.display_name or self.name


class MediaKind(StrEnum):
    IMAGE = "image"
    VIDEO = "video"


def is_under(path: str, directory: str) -> bool:
    """Whether a relative POSIX path lies beneath a directory ("" is the root)."""
    return directory == "" or path.startswith(f"{directory}/")


@dataclass(frozen=True)
class ScanScope:
    subdir: str
    recursive: bool

    def contains(self, path: str) -> bool:
        if not is_under(path, self.subdir):
            return False
        return self.recursive or path.rpartition("/")[0] == self.subdir


@dataclass(frozen=True)
class ScannedFile:
    path: str  # POSIX, relative to the gallery root
    kind: MediaKind
    mime_type: str
    size: int
    mtime_ns: int


@dataclass(frozen=True)
class ContentInfo:
    """What was learned by reading a new or changed file."""

    sha256: str
    width: int | None = None
    height: int | None = None


@dataclass(frozen=True)
class MediaItem:
    path: str
    kind: MediaKind
    mime_type: str
    sha256: str


@dataclass(frozen=True)
class SyncCounts:
    added: int = 0
    updated: int = 0
    moved: int = 0
    restored: int = 0
    missing: int = 0
    total: int = 0

    @property
    def changed(self) -> bool:
        return any((self.added, self.updated, self.moved, self.restored, self.missing))
