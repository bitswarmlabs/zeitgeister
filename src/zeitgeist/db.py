import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS images (
    id INTEGER PRIMARY KEY,
    root TEXT NOT NULL,
    relpath TEXT NOT NULL,
    width INTEGER NOT NULL,
    height INTEGER NOT NULL,
    mtime REAL NOT NULL,
    added_at REAL NOT NULL,
    favorite INTEGER NOT NULL DEFAULT 0 CHECK (favorite IN (0, 1)),
    rating INTEGER NOT NULL DEFAULT 0 CHECK (rating BETWEEN 0 AND 5),
    missing INTEGER NOT NULL DEFAULT 0,
    UNIQUE (root, relpath)
);
CREATE INDEX IF NOT EXISTS idx_images_root ON images (root, missing);
"""

SORT_COLUMNS = {"modified": "mtime", "added": "added_at"}


def connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(SCHEMA)
    return conn


def _like_escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def query_images(
    conn: sqlite3.Connection,
    root: str,
    directory: str = "",
    sort: str = "added",
    order: str = "desc",
    favorites: bool = False,
    min_rating: int = 0,
) -> list[dict]:
    if sort not in SORT_COLUMNS:
        raise ValueError(f"invalid sort: {sort}")
    if order not in ("asc", "desc"):
        raise ValueError(f"invalid order: {order}")
    sql = (
        "SELECT id, relpath, width, height, mtime, added_at, favorite, rating "
        "FROM images WHERE root = ? AND missing = 0"
    )
    args: list = [root]
    directory = directory.strip("/")
    if directory:
        sql += " AND relpath LIKE ? ESCAPE '\\'"
        args.append(_like_escape(directory) + "/%")
    if favorites:
        sql += " AND favorite = 1"
    if min_rating > 0:
        sql += " AND rating >= ?"
        args.append(min_rating)
    sql += f" ORDER BY {SORT_COLUMNS[sort]} {order.upper()}, id {order.upper()}"
    return [dict(r) for r in conn.execute(sql, args)]


def list_directories(conn: sqlite3.Connection, root: str) -> list[str]:
    dirs: set[str] = set()
    for (relpath,) in conn.execute(
        "SELECT relpath FROM images WHERE root = ? AND missing = 0", (root,)
    ):
        parts = relpath.split("/")[:-1]
        for i in range(1, len(parts) + 1):
            dirs.add("/".join(parts[:i]))
    return sorted(dirs)


def update_meta(
    conn: sqlite3.Connection, image_id: int, favorite: bool | None, rating: int | None
) -> dict | None:
    if rating is not None and not 0 <= rating <= 5:
        raise ValueError("rating must be 0-5")
    sets, args = [], []
    if favorite is not None:
        sets.append("favorite = ?")
        args.append(int(favorite))
    if rating is not None:
        sets.append("rating = ?")
        args.append(rating)
    if sets:
        conn.execute(f"UPDATE images SET {', '.join(sets)} WHERE id = ?", [*args, image_id])
        conn.commit()
    row = conn.execute(
        "SELECT id, favorite, rating FROM images WHERE id = ?", (image_id,)
    ).fetchone()
    return dict(row) if row else None
