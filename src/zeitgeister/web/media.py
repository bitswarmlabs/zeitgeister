"""Serve original files and thumbnails. Only indexed files are ever opened."""

import logging
import re
from pathlib import Path

from flask import Blueprint, Response, abort, send_file

from zeitgeister.cache import MediaCache
from zeitgeister.storage import Storage
from zeitgeister.thumbnails import ThumbnailError, ThumbnailService

logger = logging.getLogger(__name__)
SHA256 = re.compile(r"[0-9a-f]{64}")


def _inside(root: Path, relative: str) -> Path:
    """Resolve a file, refusing anything that ends up outside the gallery root."""
    root = root.resolve()
    target = (root / relative).resolve()
    if not target.is_relative_to(root) or not target.is_file():
        abort(404)
    return target


def media_blueprint(
    storage: Storage, thumbnails: ThumbnailService, cache: MediaCache | None = None
) -> Blueprint:
    blueprint = Blueprint("media", __name__)

    @blueprint.get("/_media/<gallery>/<path:file>")
    def original(gallery: str, file: str) -> Response:
        item = storage.find_media(gallery, file)
        if item is None:
            abort(404)
        root = next(g.path for g in storage.list_galleries() if g.name == gallery)
        path = _inside(root, item.path)
        if cache:
            cached = cache.lookup(root, item.path)
            logger.debug(
                "%s/%s: serving from the %s",
                gallery,
                item.path,
                "cache" if cached else "source",
            )
            path = cached or path
        try:
            response = send_file(path, mimetype=item.mime_type, conditional=True)
        except OSError:
            abort(404)
        response.cache_control.no_cache = True
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @blueprint.get("/_thumb/<sha256>.webp")
    def thumbnail(sha256: str) -> Response:
        if not SHA256.fullmatch(sha256):
            abort(404)
        source = storage.find_image_source(sha256)
        if source is None:
            abort(404)
        try:
            original = _inside(*source)
            if cache:
                cached = cache.lookup(*source)
                logger.debug(
                    "thumbnail %s: reading the original from the %s",
                    sha256[:12],
                    "cache" if cached else "source",
                )
                original = cached or original
            path = thumbnails.ensure(sha256, original)
        except ThumbnailError:
            abort(404)
        # send_file would resolve a relative data_dir against the package.
        response = send_file(path.resolve(), mimetype="image/webp", conditional=True)
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response

    return blueprint
