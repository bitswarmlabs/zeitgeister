"""What the gallery and image templates are given, for the live server and the static site."""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from functools import partial
from typing import Any
from urllib.parse import urlencode

from zeitgeister.models import (
    ADMIN_USER_ID,
    Gallery,
    Mark,
    MediaItem,
    ScanScope,
    Section,
    ViewSettings,
    is_under,
)
from zeitgeister.storage import Storage
from zeitgeister.web.listing import ordered_files, paginate, split_directory
from zeitgeister.web.navigation import ancestors, directory_url


def item_count(storage: Storage, gallery: Gallery) -> int:
    """Files the gallery page lists: everything if recursive, else its top directory."""
    scope = ScanScope("", recursive=True)
    marks = storage.marks(gallery.name, scope, ADMIN_USER_ID)
    show_hidden = storage.get_view_settings(gallery.name, ADMIN_USER_ID).show_hidden
    return sum(
        1
        for item in storage.list_media(gallery.name, scope)
        if (gallery.recursive or "/" not in item.path)
        and (show_hidden or not marks.get(item.sha256, Mark()).hidden)
    )


def front_page_sections(
    storage: Storage, galleries: Mapping[str, Gallery]
) -> list[tuple[Section, list[tuple[Gallery, MediaItem | None, int]]]]:
    """Sections by weight then name, each with its galleries and their covers.

    `galleries` are the active ones by name. Sections with none are left out.
    Each gallery comes with the number of items its own page lists.
    """
    grouped = []
    for section, names in storage.list_sections():
        members = sorted(
            (galleries[name] for name in names if name in galleries),
            key=lambda gallery: gallery.sort_key,
        )
        if members:
            grouped.append(
                (
                    section,
                    [
                        (
                            gallery,
                            storage.get_cover(gallery.name),
                            item_count(storage, gallery),
                        )
                        for gallery in members
                    ],
                )
            )
    return grouped


def visible_media[T: MediaItem](
    media: Sequence[T], marks: Mapping[str, Mark], settings: ViewSettings
) -> list[T]:
    """Media that the filter keeps, judged directory by directory."""
    by_directory: defaultdict[str, list[T]] = defaultdict(list)
    for item in media:
        by_directory[item.path.rpartition("/")[0]].append(item)
    return [
        item
        for files in by_directory.values()
        for item in ordered_files(files, marks, settings)
    ]


def directory_context(
    current: Gallery,
    subdir: str,
    *,
    media: Sequence[MediaItem],
    marks: Mapping[str, Mark],
    settings: ViewSettings,
    originals: bool,
    page_argument: str,
    report: Any = None,
    prune: bool = False,
    covers: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Context for gallery.html. `media` is everything at or beneath `subdir`. A recursive gallery lists all of it
    as files; otherwise only the directory's own files. Subgalleries come after the
    files, so they are on the last page.

    With `prune`, files the filter hides are dropped before anything is counted,
    so a directory with nothing left to show gets no tile.
    """
    if prune:
        media = visible_media(media, marks, settings)
    subgalleries, own = split_directory(
        media,
        subdir,
        covers,
        lambda f: settings.show_hidden or not marks.get(f.sha256, Mark()).hidden,
    )
    files = list(media) if current.recursive else own
    shown = ordered_files(files, marks, settings)
    page = paginate(shown, page_argument, current.max_per_page)
    view = "originals" if originals else ""

    def original_url(item: MediaItem) -> str:
        """Where the file appears in an Originals view: its own directory's when it sits in a subgallery."""
        home = item.path.rpartition("/")[0]
        if not current.recursive or home == subdir:
            return directory_url(current, subdir, page.number, "originals")
        prefix = f"{home}/" if home else ""
        there = ordered_files(
            [m for m in media if m.path.startswith(prefix)], marks, settings
        )
        number = 1
        if current.max_per_page and item in there:
            number = there.index(item) // current.max_per_page + 1
        return directory_url(current, home, number, "originals")

    parts = subdir.split("/") if subdir else []
    return {
        "gallery": current,
        "subdir": subdir,
        "heading": parts[-1] if parts else current.title,
        "trail": ancestors(current, parts[:-1]) if parts else [],
        "subgalleries": subgalleries if page.number == page.count else [],
        "empty": not files and not subgalleries,
        "page": page,
        "report": report,
        "marks": marks,
        "covers": covers or {},
        "unmarked": Mark(),
        "settings": settings,
        "shown": len(shown),
        "total": sum(
            1
            for f in files
            if settings.show_hidden or not marks.get(f.sha256, Mark()).hidden
        ),
        # Canonical, so every URL of a page has the same content.
        "here": directory_url(current, subdir, page.number, view),
        "tab": "originals" if originals else "thumbnails",
        "tab_url": partial(directory_url, current, subdir, 1),
        "original_url": original_url,
        "page_url": partial(directory_url, current, subdir, view=view),
        "slideshow_url": directory_url(current, subdir, 1, "slideshow"),
    }


def image_context(
    current: Gallery,
    item: MediaItem,
    *,
    paths: Sequence[str],
    mark: Mark,
    settings: ViewSettings,
    is_cover: bool,
    slideshow: bool = True,
) -> dict[str, Any]:
    """Context for image.html. `paths` are the file's siblings in display order."""
    subdir, _, filename = item.path.rpartition("/")
    position = paths.index(item.path)
    per_page = current.max_per_page
    return {
        "gallery": current,
        "item": item,
        "heading": filename,
        "trail": ancestors(current, subdir.split("/") if subdir else []),
        "previous": paths[position - 1] if position else None,
        "following": paths[position + 1] if position + 1 < len(paths) else None,
        "position": position + 1,
        "total": len(paths),
        "back": directory_url(
            current, subdir, position // per_page + 1 if per_page else 1, "thumbnails"
        ),
        "slideshow_url": (
            directory_url(current, subdir, 1, "slideshow")
            + "?"
            + urlencode({"start": item.path})
            if slideshow
            else None
        ),
        "is_cover": is_cover,
        "mark": mark,
        "settings": settings,
    }


def directories_of(media: Sequence[MediaItem]) -> list[str]:
    """Every directory holding media or lying above it, the root ("") first."""
    found = {""}
    for item in media:
        directory = item.path.rpartition("/")[0]
        while directory and directory not in found:
            found.add(directory)
            directory = directory.rpartition("/")[0]
    return sorted(found)


def files_in[T: MediaItem](media: Sequence[T], directory: str) -> list[T]:
    """Media at or beneath a directory."""
    return [item for item in media if is_under(item.path, directory)]
