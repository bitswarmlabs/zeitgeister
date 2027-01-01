"""Arrange indexed media into what a gallery page shows."""

from collections.abc import Sequence
from dataclasses import dataclass

from zeitgeister.models import MediaItem, MediaKind


@dataclass(frozen=True)
class Subgallery:
    name: str
    path: str  # relative to the gallery root
    cover: MediaItem | None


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


def paginate(items: Sequence[MediaItem], requested: str, per_page: int) -> Page:
    count = max(1, -(-len(items) // per_page)) if per_page else 1
    try:
        number = min(max(int(requested), 1), count)
    except ValueError:
        number = 1
    if per_page:
        items = items[(number - 1) * per_page : number * per_page]
    return Page(items, number, count)


def split_directory(
    media: Sequence[MediaItem], subdir: str
) -> tuple[list[Subgallery], list[MediaItem]]:
    """Separate a directory's own files from its child directories.

    `media` is everything at or beneath `subdir`.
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
            cover=min(
                (item for item in items if item.kind is MediaKind.IMAGE),
                key=lambda item: item.path,
                default=None,
            ),
        )
        for name, items in sorted(
            children.items(), key=lambda pair: (pair[0].casefold(), pair[0])
        )
    ]
    return subgalleries, files
