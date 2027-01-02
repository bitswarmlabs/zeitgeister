"""The page for a single image or video, and choosing a gallery cover."""

import re
from collections.abc import Callable

from flask import Flask, abort, redirect, render_template, request, url_for
from werkzeug.routing import PathConverter
from werkzeug.wrappers import Response

from zeitgeister.models import PAGE_NAMES, Gallery, Mark, MediaKind, ScanScope
from zeitgeister.scanning import Scanner
from zeitgeister.static_site.rebuilder import Rebuilder
from zeitgeister.storage import Storage
from zeitgeister.web.auth import current_user_id, reject_cross_site
from zeitgeister.web.listing import ordered_files
from zeitgeister.web.marks import is_local_path, reject_if_locked
from zeitgeister.web.pages import image_context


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
    rebuilder: Rebuilder,
) -> None:
    # No scan here: only what the index already holds is shown.
    app.url_map.converters["file"] = FileConverter

    @app.get("/<gallery>/<file:file>")
    def image(gallery: str, file: str) -> str | Response:
        current = active_galleries().get(gallery)
        if current is None:
            abort(404)
        item = storage.media_details(gallery, file)
        if item is None:
            if scanner.has_directory(current, file):
                target = url_for("subgallery", gallery=gallery, subdir=file)
                if request.query_string:
                    target += f"?{request.query_string.decode(errors='replace')}"
                return redirect(target, 308)
            abort(404)

        subdir = item.path.rpartition("/")[0]
        scope = ScanScope(subdir, recursive=False)
        marks = storage.marks(gallery, scope, current_user_id())
        settings = storage.get_view_settings(gallery, current_user_id())
        siblings = ordered_files(
            storage.list_media(gallery, scope), marks, settings, keep=item.path
        )
        paths = [sibling.path for sibling in siblings]
        if item.path not in paths:  # removed by a scan since the lookup
            abort(404)
        cover = storage.get_cover(gallery, subdir)
        return render_template(
            "image.html",
            here=url_for("image", gallery=gallery, file=item.path),
            **image_context(
                current,
                item,
                paths=paths,
                mark=marks.get(item.sha256, Mark()),
                settings=settings,
                is_cover=cover is not None and cover.sha256 == item.sha256,
            ),
        )

    def change_cover(gallery: str, file: str, remove: bool) -> Response:
        reject_cross_site()
        if gallery not in active_galleries():
            abort(404)
        reject_if_locked(storage, gallery)
        item = storage.find_media(gallery, file)
        if item is None:
            abort(404)
        if item.kind is not MediaKind.IMAGE:
            abort(400)
        directory = item.path.rpartition("/")[0]
        # A recursive view can show files from below; the cover is for the directory being viewed.
        viewed = request.form.get("dir")
        if viewed is not None and (viewed == "" or item.path.startswith(f"{viewed}/")):
            directory = viewed
        if remove:
            changed = storage.clear_cover(gallery, directory)
        else:
            changed = storage.set_cover(gallery, item.sha256, directory)
        if not changed:
            abort(404)
        # Any gallery showing this directory, and the front page, use the new cover.
        root = str(active_galleries()[gallery].path)
        shared = f"{root}/{directory}" if directory else root
        for other in active_galleries().values():
            base = str(other.path)
            if (
                shared == base
                or shared.startswith(f"{base}/")
                or base.startswith(f"{shared}/")
            ):
                rebuilder.schedule(other.name)
        target = request.form.get("next", "")
        if not is_local_path(target):
            target = url_for("image", gallery=gallery, file=file)
        return redirect(target, 303)

    @app.post("/_cover/<gallery>/<path:file>")
    def cover(gallery: str, file: str) -> Response:
        return change_cover(gallery, file, remove=False)

    @app.post("/_uncover/<gallery>/<path:file>")
    def uncover(gallery: str, file: str) -> Response:
        return change_cover(gallery, file, remove=True)
