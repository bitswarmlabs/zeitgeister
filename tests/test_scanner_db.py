import os

from zeitgeist import db
from zeitgeist.scanner import scan_root

from .conftest import make_img

EXT = frozenset({".jpg", ".png"})


def test_scan_finds_images_and_skips_junk(config):
    conn = db.connect(config.data_dir / "z.db")
    stats = scan_root(conn, config.roots[0], EXT)
    assert stats["added"] == 3
    rels = [i["relpath"] for i in db.query_images(conn, "Photos", sort="modified", order="asc")]
    assert rels == ["a.jpg", "sub/c.jpg", "b.png"]


def test_rescan_preserves_user_data_and_flags_missing(config, photos):
    conn = db.connect(config.data_dir / "z.db")
    root = config.roots[0]
    scan_root(conn, root, EXT)
    a = next(i for i in db.query_images(conn, "Photos") if i["relpath"] == "a.jpg")
    db.update_meta(conn, a["id"], True, 4)

    os.utime(photos / "a.jpg", (5000, 5000))
    make_img(photos / "new.jpg")
    (photos / "b.png").unlink()
    stats = scan_root(conn, root, EXT)
    assert stats == {"added": 1, "updated": 1, "missing": 1}

    images = {i["relpath"]: i for i in db.query_images(conn, "Photos")}
    assert "b.png" not in images
    assert images["a.jpg"]["favorite"] == 1 and images["a.jpg"]["rating"] == 4
    assert images["a.jpg"]["mtime"] == 5000


def test_unavailable_root_keeps_rows(config, photos):
    conn = db.connect(config.data_dir / "z.db")
    scan_root(conn, config.roots[0], EXT)
    from zeitgeist.config import Root

    scan_root(conn, Root("Photos", photos / "gone"), EXT)
    assert len(db.query_images(conn, "Photos")) == 3


def test_filters_and_directory(config):
    conn = db.connect(config.data_dir / "z.db")
    scan_root(conn, config.roots[0], EXT)
    by = {i["relpath"]: i["id"] for i in db.query_images(conn, "Photos")}
    db.update_meta(conn, by["a.jpg"], True, 2)
    db.update_meta(conn, by["sub/c.jpg"], False, 5)

    assert [i["relpath"] for i in db.query_images(conn, "Photos", favorites=True)] == ["a.jpg"]
    rated = db.query_images(conn, "Photos", min_rating=2, sort="modified", order="asc")
    assert [i["relpath"] for i in rated] == ["a.jpg", "sub/c.jpg"]
    assert [i["relpath"] for i in db.query_images(conn, "Photos", directory="sub")] == ["sub/c.jpg"]
    assert db.list_directories(conn, "Photos") == ["sub"]
