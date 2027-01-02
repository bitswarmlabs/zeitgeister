import re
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
    field_validator,
)

NonEmptyStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]

GALLERY_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")
RESERVED_NAMES = frozenset({"static", "livez", "readyz", "healthz", "prometheus"})
# Page URLs inside a directory, so no subdirectory may use them.
PAGE_NAMES = frozenset(
    {"index.html", "thumbnails.html", "originals.html", "slideshow.html"}
)

# Every edit is made as this user until there are accounts.
ADMIN_USER_ID = 1

FLAG_FILTERS = ("any", "only", "hide")
SORT_KEYS = ("name", "rating", "flagged", "added", "modified")


@dataclass(frozen=True)
class Mark:
    rating: int = 0  # 0 is unrated
    flagged: bool = False
    hidden: bool = False  # shared by all users


@dataclass(frozen=True)
class ViewSettings:
    """One user's sticky filter and sort choices for a gallery."""

    min_rating: int = 0
    flagged: str = "any"
    name_contains: str = ""
    sort: str = "name"
    descending: bool = False
    show_hidden: bool = False

    def __post_init__(self) -> None:
        if self.min_rating not in range(6):
            raise ValueError(f"min_rating must be 0-5, not {self.min_rating!r}")
        if self.flagged not in FLAG_FILTERS:
            raise ValueError(f"flagged must be one of {FLAG_FILTERS}")
        if self.sort not in SORT_KEYS:
            raise ValueError(f"sort must be one of {SORT_KEYS}")

    @property
    def filtering(self) -> bool:
        return bool(
            self.min_rating
            or self.flagged != "any"
            or self.name_contains
            or self.show_hidden
        )


class Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class SlideshowOverrides(Model):
    """Slideshow settings a gallery changes; the rest come from the global ones."""

    seconds_per_slide: int | None = Field(default=None, gt=0, strict=True)
    pan_speed: float | None = Field(default=None, gt=0, strict=True)
    max_zoom: float | None = Field(default=None, ge=1, strict=True)
    transition_seconds: float | None = Field(default=None, ge=0, strict=True)
    shuffle: StrictBool | None = None
    include_videos: StrictBool | None = None
    loop: StrictBool | None = None


class Section(Model):
    """A group of galleries on the front page. A gallery may be in several."""

    id: NonEmptyStr
    name: NonEmptyStr
    is_default: StrictBool = False  # holds galleries that name no sections
    weight: int = Field(default=0, strict=True)  # lower comes first

    @field_validator("id")
    @classmethod
    def _slug(cls, value: str) -> str:
        if not GALLERY_NAME.fullmatch(value):
            raise ValueError(
                f"{value!r} is not an identifier: use letters, digits, '-' and '_', "
                "starting with a letter or digit"
            )
        return value

    @property
    def sort_key(self) -> tuple[int, str, str]:
        return self.weight, self.name.lower(), self.name


DEFAULT_SECTION = Section(id="default", name="Default", is_default=True)


class Gallery(Model):
    name: NonEmptyStr
    display_name: NonEmptyStr | None = None
    path: DirectoryPath = Field(description="Existing directory holding the media")
    recursive: StrictBool = False
    default: StrictBool = False
    teaser: str | None = None  # Markdown
    body: str | None = None  # Markdown
    max_per_page: int = Field(default=0, ge=0, strict=True)  # 0 is unlimited
    weight: int = Field(default=0, strict=True)  # lower comes first on the front page
    slideshow: SlideshowOverrides | None = None
    # Ids of the sections it belongs to; None means the default section.
    sections: list[NonEmptyStr] | None = Field(default=None, min_length=1)

    @field_validator("sections")
    @classmethod
    def _unique_sections(cls, value: list[str] | None) -> list[str] | None:
        if value and len(set(value)) != len(value):
            raise ValueError("a section is listed more than once")
        return value

    @field_validator("name")
    @classmethod
    def _url_segment(cls, value: str) -> str:
        if not GALLERY_NAME.fullmatch(value):
            raise ValueError(
                f"{value!r} is not a URL segment: use letters, digits, '-' and '_', "
                "starting with a letter or digit"
            )
        if value in RESERVED_NAMES:
            raise ValueError(f"{value!r} is a reserved gallery name")
        return value

    @property
    def title(self) -> str:
        return self.display_name or self.name

    @property
    def sort_value(self) -> str:
        return self.title.lower()

    @property
    def sort_key(self) -> tuple[int, str]:
        return self.weight, self.sort_value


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
class MediaDetails(MediaItem):
    size: int
    mtime_ns: int
    added_at: float = 0.0  # when the file was first indexed, as a timestamp
    width: int | None = None
    height: int | None = None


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
