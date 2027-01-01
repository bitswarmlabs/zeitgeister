from flask import Flask, abort, render_template

from zeitgeister.config import Config
from zeitgeister.scanning import InvalidSubdirError, ScanService
from zeitgeister.storage import Storage


def create_app(config: Config, storage: Storage) -> Flask:
    app = Flask(__name__)
    app.config["ZEITGEISTER_CONFIG"] = config
    scans = ScanService(storage)
    # Display names are presentation only, so they come from config, not storage.
    titles = {gallery.name: gallery.title for gallery in config.galleries}

    @app.get("/")
    def index() -> str:
        return render_template("index.html", name=config.name)

    @app.get("/healthz")
    @app.get("/livez")
    @app.get("/readyz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/<gallery>/")
    @app.get("/<gallery>/index.html")
    @app.get("/<gallery>/<path:subdir>/")
    @app.get("/<gallery>/<path:subdir>/index.html")
    def gallery_index(gallery: str, subdir: str = "") -> str:
        active = {item.name: item for item in storage.list_galleries()}
        if gallery not in active:
            abort(404)
        try:
            report = scans.scan(active[gallery], subdir)
        except InvalidSubdirError:
            abort(404)
        if not report.found:
            abort(404)
        return render_template(
            "gallery.html",
            name=config.name,
            gallery=titles.get(gallery, gallery),
            subdir=report.scope.subdir,
            report=report,
            media=storage.list_media(gallery, report.scope),
        )

    return app
