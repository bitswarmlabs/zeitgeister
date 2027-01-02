"""Locking a gallery's static site, and what a lock forbids."""

from collections.abc import Callable

from flask import Flask, abort, jsonify, make_response, redirect, request, send_file
from werkzeug.wrappers import Response

from zeitgeister.models import Gallery
from zeitgeister.static_site import OutputInsideRootError, VendorError
from zeitgeister.static_site.rebuilder import Rebuilder
from zeitgeister.storage import Storage
from zeitgeister.web.auth import reject_cross_site
from zeitgeister.web.marks import _respond

_BOOLEANS = {"0": False, "1": True}


def register_lock_routes(
    app: Flask,
    storage: Storage,
    rebuilder: Rebuilder,
    active_galleries: Callable[[], dict[str, Gallery]],
) -> None:
    @app.get("/_static/<gallery>")
    def static_state(gallery: str) -> Response:
        if gallery not in active_galleries():
            abort(404)
        response = jsonify(
            locked=storage.is_static_locked(gallery), status=rebuilder.status(gallery)
        )
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/_site/", defaults={"file": ""})
    @app.get("/_site/<path:file>")
    def rendered(file: str) -> Response:
        """The static site as last rendered. Its links are relative, so it works here."""
        root = app.config["ZEITGEISTER_CONFIG"].static_output_dir.resolve()
        target = (root / file).resolve()
        if not target.is_relative_to(root):
            abort(404)
        if target.is_dir():
            if not request.path.endswith("/"):
                return redirect(request.path + "/", 308)
            target = target / "index.html"
        if not target.is_file():
            abort(404)
        response = send_file(target, conditional=True)
        response.cache_control.no_cache = True
        return response

    @app.post("/_lock/<gallery>")
    def lock(gallery: str) -> Response:
        reject_cross_site()
        if gallery not in active_galleries():
            abort(404)
        locked = _BOOLEANS.get(request.form.get("locked", ""))
        if locked is None:
            abort(400)
        if locked:
            # The frozen site must exist before the gallery is frozen.
            try:
                result = rebuilder.render_now(gallery)
            except (OSError, VendorError, OutputInsideRootError) as exc:
                abort(make_response(jsonify(error=str(exc)), 500))
            if result.failures:
                abort(make_response(jsonify(error="; ".join(result.failures)), 500))
            storage.set_static_locked(gallery, True)
        else:
            storage.set_static_locked(gallery, False)
            rebuilder.schedule(gallery)
        return _respond({"locked": locked}, f"/{gallery}/")
