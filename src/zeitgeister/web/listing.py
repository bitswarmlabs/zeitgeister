"""Arrange indexed media into what a gallery page shows."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from zeitgeister.models import Mark, MediaItem, MediaKind, ViewSettings


@dataclass(frozen=True)
class Subgallery:
    name: str
    path: str  # relative to the gallery root
    cover: MediaItem | None
    count: int = 0  # files beneath it, not counting any excluded


@dataclass(frozen=True)
class Page:
    items: Sequence[MediaItem]
    number: int
    count: int

    @property
    def links(self) -> list[int | None]:
        """Page numbers to link to; None marks a gap."""
        near = range(self.number - 2, self.number + 3)
        shown = sorted({1, self.count, *(n for n in near if 1 <= n <= self.count)})
        links: list[int | None] = []
        for number in shown:
            if links and number - (links[-1] or 0) > 1:
                links.append(None)
            links.append(number)
        return links


def ordered_files(
    items: Sequence[MediaItem],
    marks: Mapping[str, Mark],
    settings: ViewSettings,
    *,
    keep: str | None = None,
) -> list[MediaItem]:
    """Filter and sort a directory's files. `keep` is a path never filtered out."""
    needle = settings.name_contains.casefold()

    def mark(item: MediaItem) -> Mark:
        return marks.get(item.sha256, Mark())

    def matches(item: MediaItem) -> bool:
        flagged = mark(item).flagged
        return (
            (settings.show_hidden or not mark(item).hidden)
            and mark(item).rating >= settings.min_rating
            and (settings.flagged != "only" or flagged)
            and (settings.flagged != "hide" or not flagged)
            and needle in _name(item).casefold()
        )

    shown = sorted(
        (item for item in items if item.path == keep or matches(item)),
        key=lambda item: (_name(item).casefold(), _name(item)),
        reverse=settings.sort == "name" and settings.descending,
    )
    if settings.sort != "name":
        # Stable even when reversed, so ties stay in filename order.
        shown.sort(
            key=lambda item: _sort_value(item, mark(item), settings.sort),
            reverse=settings.descending,
        )
    return shown


def _sort_value(item: MediaItem, mark: Mark, key: str) -> float:
    if key == "added":
        return getattr(item, "added_at", 0.0)
    if key == "modified":
        return getattr(item, "mtime_ns", 0)
    return getattr(mark, key)


def _name(item: MediaItem) -> str:
    return item.path.rpartition("/")[2]


def paginate(items: Sequence[MediaItem], requested: str, per_page: int) -> Page:
    count = max(1, -(-len(items) // per_page)) if per_page else 1
    try:
        number = min(max(int(requested), 1), count)
    except ValueError:
        number = 1
    if per_page:
        items = items[(number - 1) * per_page : number * per_page]
    return Page(items, number, count)


def _cover(items: Sequence[MediaItem], chosen: str | None) -> MediaItem | None:
    images = sorted(
        (item for item in items if item.kind is MediaKind.IMAGE),
        key=lambda item: item.path,
    )
    return next(
        (i for i in images if i.sha256 == chosen), images[0] if images else None
    )


def split_directory(
    media: Sequence[MediaItem],
    subdir: str,
    covers: Mapping[str, str] | None = None,
    counted: Callable[[MediaItem], bool] = lambda item: True,
) -> tuple[list[Subgallery], list[MediaItem]]:
    """Separate a directory's own files from its child directories.

    `media` is everything at or beneath `subdir`. `covers` maps directory paths to
    the content hash chosen as their cover; without a usable choice, the first image.
    Only files for which `counted` is true are counted.
    """
    prefix = f"{subdir}/" if subdir else ""
    files: list[MediaItem] = []
    children: dict[str, list[MediaItem]] = {}
    for item in media:
        head, slash, _ = item.path.removeprefix(prefix).partition("/")
        if slash:
            children.setdefault(head, []).append(item)
        else:
            files.append(item)
    subgalleries = [
        Subgallery(
            name=name,
            path=f"{prefix}{name}",
            cover=_cover(items, (covers or {}).get(f"{prefix}{name}")),
            count=sum(1 for item in items if counted(item)),
        )
        for name, items in sorted(
            children.items(), key=lambda pair: (pair[0].casefold(), pair[0])
        )
    ]
    return subgalleries, files
