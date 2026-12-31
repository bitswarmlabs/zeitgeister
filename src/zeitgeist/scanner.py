import os
import sqlite3
import time

from PIL import Image, ImageOps, UnidentifiedImageError

from .config import Config, Root


def _dimensions(path: str) -> tuple[int, int] | None:
    try:
        with Image.open(path) as im:
            w, h = im.size
            if ImageOps.exif_transpose(im).size != (w, h):
                w, h = h, w
            return (w, h) if w > 0 and h > 0 else None
    except (UnidentifiedImageError, OSError, ValueError):
        return None


def _walk(root: Root, extensions: frozenset[str]):
    for dirpath, dirnames, filenames in os.walk(root.path, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
        for fn in sorted(filenames):
            if fn.startswith(".") or os.path.splitext(fn)[1].lower() not in extensions:
                continue
            full = os.path.join(dirpath, fn)
            yield os.path.relpath(full, root.path).replace(os.sep, "/"), full


def scan_root(conn: sqlite3.Connection, root: Root, extensions: frozenset[str]) -> dict:
    """Sync one root into the DB. Ratings/favorites/added_at survive rescans."""
    stats = {"added": 0, "updated": 0, "missing": 0}
    if not root.path.is_dir():
        return stats  # unmounted drive: leave rows untouched
    existing = {
        r["relpath"]: r
        for r in conn.execute(
            "SELECT relpath, mtime, missing FROM images WHERE root = ?", (root.name,)
        )
    }
    seen = set()
    now = time.time()
    for relpath, full in _walk(root, extensions):
        try:
            mtime = os.stat(full).st_mtime
        except OSError:
            continue
        seen.add(relpath)
        row = existing.get(relpath)
        if row and row["mtime"] == mtime and not row["missing"]:
            continue
        dims = _dimensions(full)
        if dims is None:
            continue
        if row:
            conn.execute(
                "UPDATE images SET width=?, height=?, mtime=?, missing=0 "
                "WHERE root=? AND relpath=?",
                (*dims, mtime, root.name, relpath),
            )
            stats["updated"] += 1
        else:
            conn.execute(
                "INSERT INTO images (root, relpath, width, height, mtime, added_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (root.name, relpath, *dims, mtime, now),
            )
            stats["added"] += 1
    gone = [p for p, r in existing.items() if p not in seen and not r["missing"]]
    conn.executemany(
        "UPDATE images SET missing=1 WHERE root=? AND relpath=?", [(root.name, p) for p in gone]
    )
    stats["missing"] = len(gone)
    conn.commit()
    return stats


def scan_all(conn: sqlite3.Connection, config: Config) -> dict:
    return {r.name: scan_root(conn, r, config.extensions) for r in config.roots}
