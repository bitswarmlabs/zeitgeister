"""A Flask app that renders the live templates with links to files instead of routes."""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from flask import Flask

from zeitgeister.cache import MediaCache
from zeitgeister.config import Config
from zeitgeister.static_site.links import (
    ASSETS,
    MEDIA,
    THUMBNAILS,
    VENDOR,
    WRITE_ENDPOINTS,
    page_path,
    relative_url,
)
from zeitgeister.storage import Storage
from zeitgeister.thumbnails import ThumbnailError, ThumbnailService
from zeitgeister.web.look import theme_urls
from zeitgeister.web.markdown import dom_id, render_markdown, utc_minute

logger = logging.getLogger(__name__)

PLACEHOLDER = f"{ASSETS}/img/placeholder.svg"


def _resolve(root: Path, relative: str) -> Path | None:
    """A file inside a gallery root, or None if it is missing or escapes the root."""
    root = root.resolve()
    target = (root / relative).resolve()
    return target if target.is_relative_to(root) and target.is_file() else None


class StaticApp(Flask):
    """Renders pages as if served from the file `page`, and notes every file they use."""

    def __init__(
        self,
        config: Config,
        storage: Storage,
        thumbnails: ThumbnailService,
        *,
        media: str,
        cache: MediaCache | None = None,
    ) -> None:
        super().__init__("zeitgeister.web")
        self.storage = storage
        self.thumbnails = thumbnails
        self.media_mode = media
        self.cache = cache
        self.roots = {gallery.name: gallery.path for gallery in config.galleries}
        self.page = "index.html"
        self.owner = ""
        # Sources by output path, with the galleries that use each.
        self.thumbnail_files: dict[str, tuple[Path, set[str]]] = {}
        self.original_files: dict[str, tuple[Path, set[str]]] = {}
        self.warnings: list[str] = []
        self._thumbnail_paths: dict[str, Path | None] = {}
        self.jinja_env.filters["markdown"] = render_markdown
        self.jinja_env.filters["utc_minute"] = utc_minute
        self.jinja_env.filters["dom_id"] = dom_id
        self.jinja_env.globals["look_themes"] = lambda: theme_urls(
            lambda filename: self.url_for("static", filename=filename)
        )
        self.jinja_env.globals.update(
            site_name=config.name,
            thumbnail_version=thumbnails.version,
            static_site=True,
        )

    @contextmanager
    def rendering(self, page: str, owner: str) -> Iterator[None]:
        """Build and render the page at output path `page`, counted for `owner`."""
        self.page, self.owner = page, owner
        with self.app_context():
            yield

    def url_for(  # type: ignore[override]
        self,
        endpoint: str,
        *,
        _anchor: str | None = None,
        _method: str | None = None,
        _scheme: str | None = None,
        _external: bool | None = None,
        **values: Any,
    ) -> str:
        if endpoint == "static":
            target = f"{ASSETS}/{values['filename']}"
        elif endpoint == "vendor":
            target = f"{VENDOR}/{values['filename']}"
        elif endpoint == "media.thumbnail":
            target = self._thumbnail(values["sha256"])
        elif endpoint == "media.original":
            target = self._original(values["gallery"], values["file"])
        elif endpoint in WRITE_ENDPOINTS:
            return ""  # there is nothing to write to in a static site
        else:
            target = page_path(endpoint, values)
        return relative_url(self.page, target)

    def _find(self, root: Path, relative: str) -> Path | None:
        """A file inside a gallery root, preferring the cached copy."""
        source = _resolve(root, relative)
        if source is not None and self.cache:
            return self.cache.lookup(root, relative) or source
        return source

    def _thumbnail(self, sha256: str) -> str:
        if sha256 not in self._thumbnail_paths:
            self._thumbnail_paths[sha256] = self._make_thumbnail(sha256)
        path = self._thumbnail_paths[sha256]
        if path is None:
            return PLACEHOLDER
        target = f"{THUMBNAILS}/{sha256}.webp"
        self.thumbnail_files.setdefault(target, (path, set()))[1].add(self.owner)
        return target

    def _make_thumbnail(self, sha256: str) -> Path | None:
        source = self.storage.find_image_source(sha256)
        original = self._find(*source) if source else None
        if original is None:
            self.warnings.append(f"no readable image for thumbnail {sha256[:12]}")
            return None
        try:
            return self.thumbnails.ensure(sha256, original)
        except ThumbnailError as exc:
            self.warnings.append(str(exc))
            return None

    def _original(self, gallery: str, file: str) -> str:
        item = self.storage.find_media(gallery, file)
        if self.media_mode == "skip":
            if item is not None and item.kind.value == "image":
                return self._thumbnail(item.sha256)
            return PLACEHOLDER
        path = self._find(self.roots[gallery], file)
        if path is None:
            self.warnings.append(f"{gallery}/{file}: file is missing or unreadable")
            return PLACEHOLDER
        target = f"{MEDIA}/{gallery}/{file}"
        self.original_files.setdefault(target, (path, set()))[1].add(self.owner)
        return target
