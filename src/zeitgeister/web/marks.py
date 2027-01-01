"""Write endpoints for ratings, flags and view settings."""

from collections.abc import Callable
from dataclasses import asdict

from flask import Flask, abort, jsonify, redirect, request, url_for
from werkzeug.wrappers import Response

from zeitgeister.models import Gallery, Mark, ViewSettings
from zeitgeister.storage import Storage
from zeitgeister.web.auth import current_user_id, reject_cross_site

_RATINGS = {str(number): number for number in range(6)}
_BOOLEANS = {"0": False, "1": True}


def _is_local_path(target: str) -> bool:
    # Browsers treat "\" as "/" and drop control characters, so refuse both.
    return (
        target.startswith("/")
        and not target.startswith("//")
        and "\\" not in target
        and target.isprintable()
    )


def _respond(data: dict[str, object], fallback: str) -> Response:
    if "application/json" in request.headers.get("Accept", ""):
        return jsonify(data)
    target = request.form.get("next", "")
    return redirect(target if _is_local_path(target) else fallback, 303)


def _submitted_settings() -> ViewSettings:
    form = request.form
    action = form.get("action", "apply")
    if action == "reset":
        return ViewSettings()
    if action != "apply":
        abort(400)
    defaults = ViewSettings()
    try:
        return ViewSettings(
            min_rating=_RATINGS[form.get("min_rating", "0")],
            flagged=form.get("flagged", defaults.flagged),
            name_contains=form.get("name_contains", "").strip(),
            sort=form.get("sort", defaults.sort),
            descending=_BOOLEANS[form.get("descending", "0")],
        )
    except KeyError, ValueError:
        abort(400)


def register_mark_routes(
    app: Flask,
    storage: Storage,
    active_galleries: Callable[[], dict[str, Gallery]],
) -> None:
    def gallery_or_404(name: str) -> Gallery:
        reject_cross_site()
        gallery = active_galleries().get(name)
        if gallery is None:
            abort(404)
        return gallery

    def write_mark(
        gallery: Gallery,
        file: str,
        field: str,
        values: dict[str, int] | dict[str, bool],
        store: Callable[..., Mark | None],
    ) -> Response:
        value = values.get(request.form.get(field, ""))
        if value is None:
            abort(400)
        # Same rule as the image page for a once-recursive gallery.
        if not gallery.recursive and "/" in file:
            abort(404)
        mark = store(gallery.name, file, value, current_user_id())
        if mark is None:
            abort(404)
        fallback = url_for("image", gallery=gallery.name, file=file)
        return _respond(asdict(mark), fallback)

    @app.post("/_rate/<gallery>/<path:file>")
    def rate(gallery: str, file: str) -> Response:
        current = gallery_or_404(gallery)
        return write_mark(current, file, "rating", _RATINGS, storage.set_rating)

    @app.post("/_flag/<gallery>/<path:file>")
    def flag(gallery: str, file: str) -> Response:
        current = gallery_or_404(gallery)
        return write_mark(current, file, "flagged", _BOOLEANS, storage.set_flag)

    @app.post("/_view/<gallery>")
    def view(gallery: str) -> Response:
        current = gallery_or_404(gallery)
        settings = _submitted_settings()
        if not storage.set_view_settings(current.name, settings, current_user_id()):
            abort(404)
        return _respond(asdict(settings), url_for("gallery", gallery=current.name))
