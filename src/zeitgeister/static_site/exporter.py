"""Render the galleries, as user 1 sees them, into a folder of plain files."""

import hashlib
import logging
import os
import shutil
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from threading import Lock

from flask import render_template

from zeitgeister.config import Config, effective_slideshow
from zeitgeister.models import Gallery, Mark, ScanScope
from zeitgeister.static_site.app import StaticApp
from zeitgeister.static_site.links import ASSETS, VENDOR, page_path
from zeitgeister.static_site.manifest import GLOBAL, Entry, Manifest
from zeitgeister.static_site.vendor import download, ensure_vegas
from zeitgeister.storage import Storage
from zeitgeister.thumbnails import ThumbnailService
from zeitgeister.web.auth import ADMIN_USER_ID
from zeitgeister.web.listing import ordered_files
from zeitgeister.web.navigation import directory_url
from zeitgeister.web.pages import (
    directories_of,
    directory_context,
    files_in,
    front_page_sections,
    image_context,
    visible_media,
)
from zeitgeister.web.slideshow import build_playlist

logger = logging.getLogger(__name__)

_STATIC_DIR = Path(__file__).resolve().parent.parent / "web" / "static"
_DROPPED_SLIDE_KEYS = ("rate_url", "flag_url", "rating", "flagged")


class OutputInsideRootError(ValueError):
    pass


@dataclass
class BuildOptions:
    output: Path
    media: str = "copy"
    slideshow: bool = True
    clean: bool = False
    galleries: frozenset[str] | None = None  # None builds every gallery


@dataclass
class BuildResult:
    written: int = 0
    unchanged: int = 0
    removed: int = 0
    media_copied: int = 0
    media_linked: int = 0
    failures: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    bytes: int = 0

    def summary(self) -> str:
        return (
            f"pages and files: {self.written} written, {self.unchanged} unchanged, "
            f"{self.removed} removed; media: {self.media_copied} copied, "
            f"{self.media_linked} linked; {self.bytes / 1_000_000:.1f} MB"
        )


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _file_signature(path: Path) -> str:
    info = path.stat()
    return f"{info.st_size}:{info.st_mtime_ns}"


class StaticSiteBuilder:
    """One build at a time: the manifest and the output folder are shared."""

    def __init__(
        self,
        config: Config,
        storage: Storage,
        *,
        fetch: Callable[[str], bytes] = download,
    ) -> None:
        self.config = config
        self.storage = storage
        self.fetch = fetch
        self.thumbnails = ThumbnailService(
            config.data_dir, **config.thumbnails.model_dump()
        )
        self._lock = Lock()

    def check_output(self, output: Path) -> None:
        resolved = output.resolve()
        for gallery in self.config.galleries:
            if resolved.is_relative_to(gallery.path.resolve()):
                raise OutputInsideRootError(
                    f"{output} is inside the {gallery.name!r} image root"
                )

    def build(self, options: BuildOptions) -> BuildResult:
        with self._lock:
            return self._build(options)

    def _build(self, options: BuildOptions) -> BuildResult:
        output = options.output
        self.check_output(output)
        output.mkdir(parents=True, exist_ok=True)
        active = {g.name for g in self.storage.list_galleries()}
        galleries = [
            g
            for g in self.config.galleries
            if g.name in active
            and (options.galleries is None or g.name in options.galleries)
        ]
        scoped = options.galleries is not None
        old = Manifest.load(output)
        if options.clean:
            self._delete(output, old, set(old.entries))
            old = Manifest()
        app = StaticApp(
            self.config,
            self.storage,
            self.thumbnails,
            media=options.media,
            cache=self.config.media_cache(),
        )
        result = BuildResult()
        failed: set[str] = set()
        pages: dict[str, tuple[bytes, set[str]]] = {}
        in_scope = {g.name for g in galleries} | {GLOBAL}

        def emit(path: str, html: str, owner: str) -> None:
            pages[path] = (html.encode(), {owner})

        try:
            self._front_page(app, emit, active)
            for gallery in galleries:
                try:
                    self._gallery(app, gallery, emit, options)
                except Exception as exc:  # one broken gallery must not stop the rest
                    logger.exception("Rendering %s failed", gallery.name)
                    result.failures.append(f"{gallery.name}: {exc}")
                    failed.add(gallery.name)
        finally:
            result.warnings = app.warnings

        entries: dict[str, Entry] = {}
        for path, (data, owners) in pages.items():
            self._write(output, path, data, old, entries, owners, result)
        self._assets(output, options, old, entries, result)
        self._files(output, app.thumbnail_files, "copy", old, entries, result)
        self._files(output, app.original_files, options.media, old, entries, result)

        # Keep what a scoped build did not look at, and what a failed gallery had.
        for path, entry in old.entries.items():
            if path in entries:
                continue
            if entry.owners & failed or (scoped and not entry.owners & in_scope):
                entries[path] = entry
        stale = set(old.entries) - set(entries)
        result.removed = self._delete(output, old, stale)
        Manifest(entries).save(output)
        return result

    def _front_page(self, app: StaticApp, emit, active: set[str]) -> None:
        current = {g.name: g for g in self.config.galleries if g.name in active}
        sections = front_page_sections(self.storage, current)
        with app.rendering("index.html", GLOBAL):
            emit("index.html", render_template("index.html", sections=sections), GLOBAL)

    def _gallery(self, app: StaticApp, gallery: Gallery, emit, options) -> None:
        name = gallery.name
        scope = ScanScope("", recursive=True)
        media = self.storage.list_media_details(name, scope)
        marks = self.storage.marks(name, scope, ADMIN_USER_ID)
        settings = self.storage.get_view_settings(name, ADMIN_USER_ID)
        shown = visible_media(media, marks, settings)
        covers = self.storage.ensure_covers(name)
        slideshow = effective_slideshow(self.config.slideshow, gallery)
        play = options.slideshow

        for subdir in directories_of(shown):
            values = {"gallery": name, **({"subdir": subdir} if subdir else {})}
            endpoint = "subgallery" if subdir else "gallery"
            inside = files_in(media, subdir)
            for originals in (False, True):
                view = "originals" if originals else "thumbnails"
                number, count = 1, 1
                while number <= count:
                    with app.rendering(
                        page_path(f"{endpoint}_{view}", {**values, "page": number}),
                        name,
                    ):
                        context = directory_context(
                            gallery,
                            subdir,
                            media=inside,
                            marks=marks,
                            settings=settings,
                            originals=originals,
                            page_argument=str(number),
                            prune=True,
                            covers=covers,
                        )
                        context["slideshow_url"] = (
                            context["slideshow_url"] if play else None
                        )
                        html = render_template("gallery.html", **context)
                    count = context["page"].count
                    target = page_path(f"{endpoint}_{view}", {**values, "page": number})
                    emit(target, html, name)
                    if not originals and number == 1:
                        # Same tab, the name a directory link (index.html) points to.
                        emit(page_path(endpoint, values), html, name)
                    number += 1
                    if context["empty"]:
                        break
            self._images(app, gallery, subdir, media, marks, settings, play, emit)
            if play:
                self._slideshow(app, gallery, subdir, slideshow, emit)

    def _images(self, app, gallery, subdir, media, marks, settings, play, emit) -> None:
        files = [m for m in media if m.path.rpartition("/")[0] == subdir]
        paths = [item.path for item in ordered_files(files, marks, settings)]
        by_path = {item.path: item for item in files}
        for path in paths:
            item = by_path[path]
            page = f"{gallery.name}/{path}.html"
            with app.rendering(page, gallery.name):
                context = image_context(
                    gallery,
                    item,
                    paths=paths,
                    mark=marks.get(item.sha256, Mark()),
                    settings=settings,
                    is_cover=False,
                    slideshow=play,
                )
                html = render_template("image.html", here=page, **context)
            emit(page, html, gallery.name)

    def _slideshow(self, app, gallery, subdir, slideshow, emit) -> None:
        values = {"gallery": gallery.name, **({"subdir": subdir} if subdir else {})}
        page = page_path(
            "subgallery_slideshow" if subdir else "gallery_slideshow", values
        )
        with app.rendering(page, gallery.name):
            slides, _ = build_playlist(
                self.storage,
                gallery,
                subdir,
                slideshow.model_copy(update={"shuffle": False}),
                seed=0,
                user_id=ADMIN_USER_ID,
            )
            if not slides:
                return
            playlist = {
                "settings": slideshow.model_dump(),
                "slides": [
                    {
                        key: value
                        for key, value in asdict(slide).items()
                        if key not in _DROPPED_SLIDE_KEYS
                    }
                    for slide in slides
                ],
            }
            html = render_template(
                "slideshow.html",
                gallery=gallery,
                playlist=playlist,
                back=directory_url(gallery, subdir, 1, "thumbnails"),
            )
        emit(page, html, gallery.name)

    # --- writing -----------------------------------------------------------

    def _write(self, output, path, data, old, entries, owners, result) -> None:
        signature = _digest(data)
        entries[path] = Entry(signature, owners)
        target = output / path
        previous = old.entries.get(path)
        if previous and previous.signature == signature and target.is_file():
            result.unchanged += 1
            return
        self._atomic(target, lambda temporary: temporary.write_bytes(data))
        result.written += 1
        result.bytes += len(data)

    def _atomic(self, target: Path, fill: Callable[[Path], None]) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(f".{target.name}.part")
        try:
            fill(temporary)
            os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)

    def _assets(self, output, options, old, entries, result) -> None:
        sources: dict[str, Path] = {
            f"{ASSETS}/{path.relative_to(_STATIC_DIR).as_posix()}": path
            for path in sorted(_STATIC_DIR.rglob("*"))
            if path.is_file()
        }
        if options.slideshow:
            for name, path in ensure_vegas(self.config.data_dir, self.fetch).items():
                folder = "vegas"
                sources[f"{VENDOR}/{folder}/{name}"] = path
        for target, source in sources.items():
            data = source.read_bytes()
            self._write(output, target, data, old, entries, {GLOBAL}, result)

    def _files(self, output, used, mode, old, entries, result) -> None:
        for target, (source, owners) in sorted(used.items()):
            destination = output / target
            signature = _file_signature(source)
            entries[target] = Entry(signature, set(owners))
            previous = old.entries.get(target)
            if previous and previous.signature == signature and destination.is_file():
                result.unchanged += 1
                continue
            if mode == "link" and self._link(source, destination):
                result.media_linked += 1
            else:
                self._atomic(destination, lambda t, s=source: shutil.copyfile(s, t))
                result.media_copied += 1
            result.bytes += source.stat().st_size

    def _link(self, source: Path, destination: Path) -> bool:
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(f".{destination.name}.part")
        temporary.unlink(missing_ok=True)
        try:
            os.link(source, temporary)
            os.replace(temporary, destination)
        except OSError:  # another filesystem, or one without hard links
            temporary.unlink(missing_ok=True)
            return False
        return True

    def _delete(self, output: Path, old: Manifest, stale: set[str]) -> int:
        removed = 0
        for path in sorted(stale):
            target = output / path
            if target.is_file() or target.is_symlink():
                target.unlink()
                removed += 1
            parent = target.parent
            while parent != output and parent.is_dir() and not any(parent.iterdir()):
                parent.rmdir()
                parent = parent.parent
        return removed
