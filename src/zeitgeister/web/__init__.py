from collections.abc import Callable
from typing import Any

from flask import (
    Flask,
    Response,
    abort,
    jsonify,
    make_response,
    render_template,
    request,
    send_from_directory,
    url_for,
)
from pydantic import ValidationError

from zeitgeister.config import Config
from zeitgeister.models import Gallery, ScanScope
from zeitgeister.scanning import (
    FilesystemScanner,
    InvalidSubdirError,
    ScanReport,
    ScanService,
)
from zeitgeister.storage import Storage
from zeitgeister.thumbnails import ThumbnailService
from zeitgeister.web.auth import current_user_id, reject_cross_site
from zeitgeister.web.image import register_image_routes
from zeitgeister.web.lock import register_lock_routes
from zeitgeister.web.look import THEME_NAME, LookSettings, theme_urls, themes_dir
from zeitgeister.web.markdown import dom_id, render_markdown, utc_minute
from zeitgeister.web.marks import (
    _respond,
    register_mark_routes,
    reject_if_locked,
)
from zeitgeister.web.media import media_blueprint
from zeitgeister.web.metrics import register_metrics
from zeitgeister.web.pages import directory_context, front_page_sections
from zeitgeister.web.refresh import IndexRefresher
from zeitgeister.web.slideshow import register_slideshow_routes


class _RebuildingScans(ScanService):
    """A scan that found changes brings the unlocked static site up to date."""

    on_change: Callable[[str], None] | None = None

    def scan(self, gallery: Gallery, *args, **kwargs) -> ScanReport:
        report = super().scan(gallery, *args, **kwargs)
        if report.changed and self.on_change:
            self.on_change(gallery.name)
        return report


def create_app(
    config: Config,
    storage: Storage,
    *,
    fetch: Callable[[str], bytes] | None = None,
    background_refresh: bool = True,
) -> Flask:
    # Imported here: the static site imports this package's page helpers.
    from zeitgeister.static_site.exporter import StaticSiteBuilder
    from zeitgeister.static_site.rebuilder import Rebuilder
    from zeitgeister.static_site.vendor import download

    app = Flask(__name__)
    app.config["ZEITGEISTER_CONFIG"] = config
    scanner = FilesystemScanner()
    cache = config.media_cache()
    scans = _RebuildingScans(storage, scanner, cache)
    rebuilder = Rebuilder(
        StaticSiteBuilder(config, storage, fetch=fetch or download),
        storage,
        delay_seconds=config.static.rebuild_delay_seconds,
    )
    scans.on_change = rebuilder.schedule
    app.extensions["zeitgeister_rebuilder"] = rebuilder
    thumbnails = ThumbnailService(config.data_dir, **config.thumbnails.model_dump())
    app.register_blueprint(media_blueprint(storage, thumbnails, cache))
    app.jinja_env.filters["markdown"] = render_markdown
    app.jinja_env.filters["utc_minute"] = utc_minute
    app.jinja_env.filters["dom_id"] = dom_id
    app.jinja_env.globals.update(
        site_name=config.name,
        thumbnail_version=thumbnails.version,
        static_site=False,
        is_locked=storage.is_static_locked,
    )

    app.jinja_env.globals["look_themes"] = lambda: theme_urls(
        lambda filename: url_for("static", filename=filename),
        lambda name: url_for("theme", name=name),
        config.data_dir,
    )

    @app.get("/_themes/<name>.css", endpoint="theme")
    def theme(name: str) -> Response:
        if not THEME_NAME.fullmatch(name):
            abort(404)
        return send_from_directory(
            themes_dir(config.data_dir), f"{name}.css", mimetype="text/css"
        )

    register_metrics(app, storage)
    refresher = IndexRefresher(storage, scans, thumbnails, cache)
    app.extensions["zeitgeister_refresher"] = refresher

    def active_galleries() -> dict[str, Gallery]:
        # Titles, Markdown and paging are only in the config, not in storage.
        active = {gallery.name for gallery in storage.list_galleries()}
        return {g.name: g for g in config.galleries if g.name in active}

    # The lowest decorator registers first, so url_for() builds "/".
    @app.get("/index.html")
    @app.get("/")
    def index() -> str:
        galleries = active_galleries()
        if background_refresh:
            refresher.schedule(galleries.values())
        sections = front_page_sections(storage, galleries)
        return render_template(
            "index.html", sections=sections, refreshing=background_refresh
        )

    @app.get("/_refresh")
    def refresh_state() -> Response:
        response = jsonify(refresher.state())
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.post("/_look/<gallery>")
    def save_look(gallery: str) -> Response:
        reject_cross_site()
        if gallery not in active_galleries():
            abort(404)
        body = request.get_json(silent=True)
        if not isinstance(body, dict) or "look" not in body:
            abort(make_response(jsonify(error='expected {"look": ...}'), 400))
        look = body["look"]
        if look is not None:
            try:
                look = LookSettings.model_validate(look).model_dump()
            except ValidationError as exc:
                abort(make_response(jsonify(error=str(exc.errors()[0]["msg"])), 400))
        storage.set_look(gallery, look)
        return jsonify(look=look)

    @app.context_processor
    def look_context() -> dict[str, Any]:
        gallery = (request.view_args or {}).get("gallery")
        if gallery not in active_galleries():
            return {}
        return {
            "look_saved": storage.get_look(gallery),
            "look_save_url": url_for("save_look", gallery=gallery),
        }

    @app.post("/_reindex/<gallery>")
    def reindex(gallery: str) -> Response:
        reject_cross_site()
        current = active_galleries().get(gallery)
        if current is None:
            abort(404)
        if storage.is_static_locked(gallery):
            abort(make_response(jsonify(error="the gallery is locked"), 409))
        report = scans.scan(current)
        storage.ensure_covers(gallery)
        return _respond({"changed": report.changed}, f"/{gallery}/")

    @app.post("/_delete/<gallery>/<path:file>")
    def delete(gallery: str, file: str) -> Response:
        reject_cross_site()
        current = active_galleries().get(gallery)
        if current is None:
            abort(404)
        reject_if_locked(storage, gallery)
        item = storage.find_media(gallery, file)
        if item is None:
            abort(404)
        root = current.path.resolve()
        target = (root / item.path).resolve()
        if not target.is_relative_to(root) or not target.is_file():
            abort(404)
        target.unlink()
        if cache:
            cache.remove(gallery, item.path)
        for other in active_galleries().values():
            if target.is_relative_to(other.path.resolve()):
                scans.scan(other)
                storage.ensure_covers(other.name)
        fallback = url_for("gallery", gallery=gallery)
        return _respond({"deleted": item.path}, fallback)

    @app.get("/healthz")
    @app.get("/livez")
    @app.get("/readyz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/<gallery>/", endpoint="gallery")
    @app.get("/<gallery>/index.html", endpoint="gallery_html")
    @app.get("/<gallery>/<path:subdir>/", endpoint="subgallery")
    @app.get("/<gallery>/<path:subdir>/index.html", endpoint="subgallery_html")
    @app.get("/<gallery>/thumbnails.html", endpoint="gallery_thumbnails")
    @app.get("/<gallery>/originals.html", endpoint="gallery_originals")
    @app.get(
        "/<gallery>/<path:subdir>/thumbnails.html", endpoint="subgallery_thumbnails"
    )
    @app.get("/<gallery>/<path:subdir>/originals.html", endpoint="subgallery_originals")
    def gallery_page(gallery: str, subdir: str = "") -> str:
        current = active_galleries().get(gallery)
        if current is None:
            abort(404)
        try:
            report = scans.scan(current, subdir)
        except InvalidSubdirError:
            abort(404)
        if not report.found:
            abort(404)
        subdir = report.scope.subdir
        originals = request.endpoint.endswith("_originals")
        list_media = storage.list_media_details if originals else storage.list_media
        user = current_user_id()
        return render_template(
            "gallery.html",
            **directory_context(
                current,
                subdir,
                media=list_media(gallery, ScanScope(subdir, recursive=True)),
                marks=storage.marks(gallery, ScanScope(subdir, recursive=True), user),
                settings=storage.get_view_settings(gallery, user),
                originals=originals,
                page_argument=request.args.get("page", "1"),
                report=report,
                covers=storage.ensure_covers(gallery),
            ),
        )

    register_image_routes(app, storage, scanner, active_galleries, rebuilder)
    register_mark_routes(app, storage, active_galleries, rebuilder)
    register_lock_routes(app, storage, rebuilder, active_galleries)
    register_slideshow_routes(app, config, storage, scans, active_galleries)
    return app
