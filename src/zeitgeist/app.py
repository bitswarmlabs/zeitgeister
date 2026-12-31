import threading
from pathlib import Path

from flask import Flask, abort, jsonify, request, send_file, send_from_directory
from PIL import Image, ImageOps

from . import db
from .config import Config
from .scanner import scan_all

STATIC = Path(__file__).parent / "static"
THUMB_WIDTHS = (400, 800, 1600)


def create_app(config: Config, scan_on_start: bool = True) -> Flask:
    app = Flask(__name__, static_folder=None)
    conn = db.connect(config.data_dir / "zeitgeist.db")
    lock = threading.Lock()  # one shared sqlite connection
    roots = {r.name: r for r in config.roots}
    thumb_dir = config.data_dir / "thumbs"

    def rescan():
        with lock:
            return scan_all(conn, config)

    if scan_on_start:
        rescan()

    def get_image(image_id: int):
        with lock:
            row = conn.execute(
                "SELECT root, relpath, mtime FROM images WHERE id=? AND missing=0", (image_id,)
            ).fetchone()
        if not row or row["root"] not in roots:
            abort(404)
        root = roots[row["root"]].path
        full = (root / row["relpath"]).resolve()
        if not full.is_relative_to(root) or not full.is_file():
            abort(404)
        return full, row["mtime"]

    @app.get("/")
    def index():
        return send_from_directory(STATIC, "index.html")

    @app.get("/static/<path:name>")
    def static_files(name):
        return send_from_directory(STATIC, name)

    @app.get("/api/config")
    def api_config():
        with lock:
            return jsonify(
                roots=[
                    {"name": n, "directories": db.list_directories(conn, n)} for n in roots
                ],
                seconds_per_image=config.seconds_per_image,
            )

    @app.post("/api/rescan")
    def api_rescan():
        return jsonify(rescan())

    @app.get("/api/images")
    def api_images():
        root = request.args.get("root", "")
        if root not in roots:
            return jsonify(error="unknown root"), 404
        try:
            min_rating = int(request.args.get("min_rating", 0))
            with lock:
                images = db.query_images(
                    conn,
                    root,
                    request.args.get("dir", ""),
                    request.args.get("sort", "added"),
                    request.args.get("order", "desc"),
                    request.args.get("favorites") in ("1", "true"),
                    min_rating,
                )
        except ValueError as e:
            return jsonify(error=str(e)), 400
        return jsonify(images=images)

    @app.post("/api/images/<int:image_id>")
    def api_update(image_id):
        body = request.get_json(silent=True) or {}
        favorite = body.get("favorite")
        rating = body.get("rating")
        if favorite is not None and not isinstance(favorite, bool):
            return jsonify(error="favorite must be boolean"), 400
        if rating is not None and (not isinstance(rating, int) or isinstance(rating, bool)):
            return jsonify(error="rating must be integer"), 400
        try:
            with lock:
                result = db.update_meta(conn, image_id, favorite, rating)
        except ValueError as e:
            return jsonify(error=str(e)), 400
        if result is None:
            return jsonify(error="not found"), 404
        return jsonify(result)

    @app.get("/image/<int:image_id>")
    def image_original(image_id):
        full, _ = get_image(image_id)
        return send_file(full, max_age=3600)

    @app.get("/thumb/<int:image_id>")
    def image_thumb(image_id):
        full, mtime = get_image(image_id)
        want = request.args.get("w", type=int, default=THUMB_WIDTHS[1])
        width = next((w for w in THUMB_WIDTHS if w >= want), THUMB_WIDTHS[-1])
        out = thumb_dir / f"{image_id}_{width}_{int(mtime)}.jpg"
        if not out.exists():
            try:
                with Image.open(full) as im:
                    im = ImageOps.exif_transpose(im)
                    if im.width <= width:
                        return send_file(full, max_age=3600)
                    im.thumbnail((width, width * 10))
                    out.parent.mkdir(parents=True, exist_ok=True)
                    im.convert("RGB").save(out, "JPEG", quality=85)
            except OSError:
                abort(404)
        return send_file(out, max_age=86400)

    return app
