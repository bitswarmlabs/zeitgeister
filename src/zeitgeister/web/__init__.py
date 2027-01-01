from datetime import UTC, datetime
from functools import partial

from flask import Flask, abort, render_template, request

from zeitgeister.config import Config
from zeitgeister.models import Gallery, Mark, ScanScope
from zeitgeister.scanning import FilesystemScanner, InvalidSubdirError, ScanService
from zeitgeister.storage import Storage
from zeitgeister.thumbnails import ThumbnailService
from zeitgeister.web.auth import current_user_id
from zeitgeister.web.image import register_image_routes
from zeitgeister.web.listing import ordered_files, paginate, split_directory
from zeitgeister.web.markdown import render_markdown
from zeitgeister.web.marks import register_mark_routes
from zeitgeister.web.media import media_blueprint
from zeitgeister.web.navigation import ancestors, directory_url
from zeitgeister.web.slideshow import register_slideshow_routes


def _utc_minute(mtime_ns: int) -> str:
    moment = datetime.fromtimestamp(mtime_ns // 1_000_000_000, UTC)
    return moment.strftime("%Y-%m-%d %H:%M")


def create_app(config: Config, storage: Storage) -> Flask:
    app = Flask(__name__)
    app.config["ZEITGEISTER_CONFIG"] = config
    scanner = FilesystemScanner()
    scans = ScanService(storage, scanner)
    thumbnails = ThumbnailService(config.data_dir, **config.thumbnails.model_dump())
    app.register_blueprint(media_blueprint(storage, thumbnails))
    app.jinja_env.filters["markdown"] = render_markdown
    app.jinja_env.filters["utc_minute"] = _utc_minute
    app.jinja_env.globals.update(
        site_name=config.name,
        thumbnail_version=thumbnails.version,
    )

    def active_galleries() -> dict[str, Gallery]:
        # Titles, Markdown and paging are only in the config, not in storage.
        active = {gallery.name for gallery in storage.list_galleries()}
        return {g.name: g for g in config.galleries if g.name in active}

    # The lowest decorator registers first, so url_for() builds "/".
    @app.get("/index.html")
    @app.get("/")
    def index() -> str:
        galleries = [
            (gallery, storage.get_cover(name))
            for name, gallery in active_galleries().items()
        ]
        return render_template("index.html", galleries=galleries)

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
        subgalleries, files = split_directory(
            list_media(gallery, ScanScope(subdir, current.recursive)), subdir
        )
        user = current_user_id()
        settings = storage.get_view_settings(gallery, user)
        marks = storage.marks(gallery, ScanScope(subdir, recursive=False), user)
        shown = ordered_files(files, marks, settings)
        page = paginate(shown, request.args.get("page", "1"), current.max_per_page)
        view = "originals" if originals else ""
        parts = subdir.split("/") if subdir else []
        return render_template(
            "gallery.html",
            gallery=current,
            subdir=subdir,
            heading=parts[-1] if parts else current.title,
            trail=ancestors(current, parts[:-1]) if parts else [],
            subgalleries=subgalleries if page.number == 1 else [],
            empty=not files and not subgalleries,
            page=page,
            report=report,
            marks=marks,
            unmarked=Mark(),
            settings=settings,
            shown=len(shown),
            total=len(files),
            # Canonical, so every URL of a page has the same content.
            here=directory_url(current, subdir, page.number, view),
            tab="originals" if originals else "thumbnails",
            tab_url=partial(directory_url, current, subdir, 1),
            page_url=partial(directory_url, current, subdir, view=view),
            slideshow_url=directory_url(current, subdir, 1, "slideshow"),
        )

    register_image_routes(app, storage, scanner, active_galleries)
    register_mark_routes(app, storage, active_galleries)
    register_slideshow_routes(app, config, storage, scans, active_galleries)
    return app
