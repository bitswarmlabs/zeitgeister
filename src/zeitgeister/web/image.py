"""The page for a single image or video, and choosing a gallery cover."""

import re
from collections.abc import Callable
from urllib.parse import urlencode

from flask import Flask, abort, redirect, render_template, request, url_for
from werkzeug.routing import PathConverter
from werkzeug.wrappers import Response

from zeitgeister.models import PAGE_NAMES, Gallery, Mark, MediaKind, ScanScope
from zeitgeister.scanning import Scanner
from zeitgeister.storage import Storage
from zeitgeister.web.auth import current_user_id, reject_cross_site
from zeitgeister.web.listing import ordered_files
from zeitgeister.web.navigation import ancestors, directory_url


class FileConverter(PathConverter):
    """A path that can't be a directory page.

    Without this, werkzeug redirects `/<gallery>/<name>` to `<name>/` before the
    image route is tried.
    """

    regex = (
        rf"(?!(?:.*/)?(?:{'|'.join(map(re.escape, sorted(PAGE_NAMES)))})$)"
        r"[^/].*?(?<!/)"
    )
    weight = 100  # tried before PathConverter's 200


def register_image_routes(
    app: Flask,
    storage: Storage,
    scanner: Scanner,
    active_galleries: Callable[[], dict[str, Gallery]],
) -> None:
    # No scan here: only what the index already holds is shown.
    app.url_map.converters["file"] = FileConverter

    @app.get("/<gallery>/<file:file>")
    def image(gallery: str, file: str) -> str | Response:
        current = active_galleries().get(gallery)
        if current is None:
            abort(404)
        # A non-recursive gallery may still index files from when it was recursive.
        shown = current.recursive or "/" not in file
        item = storage.media_details(gallery, file) if shown else None
        if item is None:
            if current.recursive and scanner.has_directory(current, file):
                target = url_for("subgallery", gallery=gallery, subdir=file)
                if request.query_string:
                    target += f"?{request.query_string.decode(errors='replace')}"
                return redirect(target, 308)
            abort(404)

        subdir, _, filename = item.path.rpartition("/")
        scope = ScanScope(subdir, recursive=False)
        marks = storage.marks(gallery, scope, current_user_id())
        settings = storage.get_view_settings(gallery, current_user_id())
        siblings = ordered_files(
            storage.list_media(gallery, scope), marks, settings, keep=item.path
        )
        paths = [sibling.path for sibling in siblings]
        if item.path not in paths:  # removed by a scan since the lookup
            abort(404)
        position = paths.index(item.path)
        per_page = current.max_per_page
        cover = storage.get_cover(gallery)
        return render_template(
            "image.html",
            gallery=current,
            item=item,
            heading=filename,
            trail=ancestors(current, subdir.split("/") if subdir else []),
            previous=paths[position - 1] if position else None,
            following=paths[position + 1] if position + 1 < len(paths) else None,
            position=position + 1,
            total=len(paths),
            back=directory_url(
                current,
                subdir,
                position // per_page + 1 if per_page else 1,
                "thumbnails",
            ),
            slideshow_url=directory_url(current, subdir, 1, "slideshow")
            + "?"
            + urlencode({"start": item.path}),
            is_cover=cover is not None and cover.sha256 == item.sha256,
            mark=marks.get(item.sha256, Mark()),
            settings=settings,
            here=url_for("image", gallery=gallery, file=item.path),
        )

    @app.post("/_cover/<gallery>/<path:file>")
    def cover(gallery: str, file: str) -> Response:
        reject_cross_site()
        if gallery not in active_galleries():
            abort(404)
        item = storage.find_media(gallery, file)
        if item is None:
            abort(404)
        if item.kind is not MediaKind.IMAGE:
            abort(400)
        if not storage.set_cover(gallery, item.sha256):
            abort(404)
        return redirect(url_for("image", gallery=gallery, file=file), 303)
