---
mode: agent
description: Scan a gallery's source directory when its index.html is requested and record each media file
---

# 02 — Media Scanning

Read `README.md` (especially "Media Scanning") and `.github/copilot-instructions.md` first. This builds on `00-bootstrap.md` and `01-datamodel.md`, which are already implemented: check the current code and extend it rather than re-creating anything.

Scope: scan a gallery's source directory **when its `index.html` is accessed** and record every media file in the database. The page only needs to list what was found. No thumbnails, rating/flag controls, filtering, sorting, themes, HTML caching, pagination or slideshow.

## What already exists (do not redo)

- `Config`/`Gallery` (Pydantic), with `database_url` and unique gallery names validated.
- SQLAlchemy ORM in `storage/schema.py`: `galleries` (with `active`), `users`, `images` (`gallery_id`, `file_path`, `sha256`, `metadata` JSON, unique on `gallery_id + file_path`), and `image_ratings` / `image_labels` (keyed by `sha256`, with a nullable `image_id`).
- Alembic migrations in `storage/migrations/versions/` (currently `0001`). The revision number is the `user_version`, and a test checks the ORM matches the migrations.
- `SqliteStorage` behind the `Storage` interface; `run` and `build` already migrate and sync galleries (`_prepare_database`).
- `media/` has a fixed extension set and `is_supported_media`. `web/` has the app factory and `/livez`, `/readyz`, `/healthz`.

## 1. Data model (migration `0002`)

Three tables describe media. `media` is the index of every file; `images` and `videos` hold the type-specific details.

```
galleries.id  ==  media.gid
media.mid     ==  images.mid   when media.type = 'image'
media.mid     ==  videos.mid   when media.type = 'video'
```

- `media`: `mid` (PK), `gid` (FK `galleries.id`, cascade), `uid` (PK, FK `users.uid`), `type` (`'image'` or `'video'`, `CHECK`), `file_path` (relative POSIX path), `mime_type`, `size`, `mtime_ns`, `sha256` (indexed), `missing` (default false), `created_at`, `updated_at`. Unique on (`gid`, `file_path`); index (`gid`, `missing`).
- `images`: `mid` (PK, FK `media.mid`, cascade), `gid` (PK, FK `gallery.gid`), `uid` (PK, FK `users.uid`) `width`, `height` (nullable), `hash`, `source_path`,  `metadata` JSON.
- `videos` (new): `mid` (PK, FK `media.mid`, cascade), `width`, `height`, `duration_ms` (all nullable), `metadata` JSON.
- A row in `images` exists only for a `media` row of type `image`, and likewise for `videos`. Enforce this in the storage layer (and in tests); a composite FK on (`mid`, `type`) is welcome if SQLite handles it cleanly.
- `image_ratings` and `image_labels`: rename `image_id` to `media_id`, FK to `media.mid` with `ON DELETE SET NULL`. They stay keyed by `sha256` (and `user_id`), so ratings and flags apply to images and videos and survive renames and moves. Never store rating or flag on `media`, `images` or `videos`.

Migration rules:

- Move the existing `images` rows into `media` (type `image`), keeping each old `id` as its `mid`. Use `size = 0` and `mtime_ns = 0` for them so the next scan rehashes them; derive `mime_type` from the extension.
- Rebuild `images` with `mid` as its PK, and carry over `metadata`.
- The downgrade reverses this, and drops video rows (say so in the migration docstring).
- Update `storage/schema.py` with the ORM for all three tables (`Media`, `Image`, `Video`). The migration/ORM consistency test must pass, and upgrade-with-data and rollback must be tested.

## 2. Media registry (`media/`)

- Replace the fixed extension set with a registry of media types: name, kind (`image` or `video`), extensions, MIME type.
- Register JPEG, PNG, GIF, WebP, MP4 and WebM. Adding a type must not require scanner changes.
- Match extensions case-insensitively. Keep `is_supported_media` working, backed by the registry.

## 3. Scanner (`scanning/`)

- A small `Scanner` interface and a filesystem implementation. `scan(gallery, subdir="")` yields one record per supported file: relative POSIX path (relative to the gallery root), kind, MIME type, size, `mtime_ns`. It does not hash, and does not import Flask or SQLAlchemy.
- `subdir` is relative to the gallery root. Reject anything that is absolute, contains `..`, has a hidden segment, or resolves outside the root or through a symlink.
- The scan covers only the top of `subdir` when the gallery has `recursive: false`, and `subdir` and everything beneath it when `recursive: true`. For a non-recursive gallery any non-empty `subdir` is not a valid subgallery.
- Skip hidden files and directories (names starting with `.`). Don't follow directory symlinks. Skip file symlinks that resolve outside the root.
- Only read from gallery roots; never write to them.
- A missing or unreadable directory becomes a warning carrying its path, not an exception. The result lists unreadable directories so storage knows which rows it must not mark missing.
- The result also records its scope (`subdir` and whether it was recursive), which storage uses to limit what can be marked missing.

## 4. Sync (`scanning/` service and `storage/`)

A `ScanService` orchestrates a scan using only the `Storage` interface (no SQLAlchemy in it):

1. Scan the directory.
2. Ask storage for the stored `size` and `mtime_ns` of every `media` row in the scope.
3. Hash (SHA-256, streamed in 1 MiB chunks) only new files and those whose `size` or `mtime_ns` changed. A file that can't be read is a warning and is skipped.
4. Hand the result to storage, which applies it in **one short transaction**. Hashing happens before it so the SQLite write lock is not held during slow reads.

Storage rules inside that transaction, for rows in scope only:

- **New path:** insert `media` plus its `images` or `videos` row (dimensions from the image header via Pillow; failures are ignored. Leave video dimensions empty).
- **Unchanged path:** clear `missing` if set (restored).
- **Changed path:** update the fields and hash, and refresh the `images`/`videos` row.
- **Path no longer present:** set `missing`, unless it lies under an unreadable directory; then leave it alone. Never delete rows.
- **Move or rename:** when a new path's hash matches a `missing` row of the same gallery and type, update that row's `file_path` rather than inserting. Count it as moved.
- A rescan never changes ratings, flags or labels. Keep `media_id` on their rows pointing at a current `media` row of that content.
- Identical files at different paths stay separate `media` rows that share a hash, and so share ratings.
- Rows of inactive galleries are left alone.

`ScanService` returns counts (added, updated, moved, restored, missing, total), the warnings, and whether anything changed (a later stage uses this to invalidate cached HTML). Serialize scans per gallery with a lock so concurrent requests don't scan the same gallery twice at once.

Extend the `Storage` interface for all of this and add a query that lists a gallery's non-missing `media` rows ordered by filename.

## 5. Web (`web/`)

- `GET /<gallery>/index.html` scans the gallery root, then renders a minimal page listing the gallery name, the media filenames and types, the counts, and any warnings.
- `GET /<gallery>/<subdir>/index.html` does the same for that subdirectory. `index.html` is the default for a directory, so `/<gallery>/` and `/<gallery>/<subdir>/` work too.
- An unknown or inactive gallery, or an invalid subdirectory, is a 404. An unreadable root still returns 200 with the warning shown.
- Flask code stays in `web/`; it only calls `ScanService` and the `Storage` query. Leave `/`, `/livez`, `/readyz` and `/healthz` unchanged.
- A scan runs on every request for one of these pages. Don't add a scan cache or interval yet.

## 6. Config

- Reject more than one gallery with `default: true`.
- Reject a `database_url` whose file lies inside a gallery root, since generated data must never be written to an image root. Compare resolved paths.
- Leave path resolution as documented: relative paths resolve against the current working directory and `~` is not expanded.

## 7. CLI

- `zeitgeister build` (after it migrates and syncs galleries, as now) runs the same `ScanService` over every active gallery root and prints, per gallery, the added, updated, moved, restored, missing and total counts, then any warnings.
- Exit non-zero if any gallery root can't be read, after processing the others.
- `run` is unchanged apart from serving the new pages.

## 8. Tests

Use `tmp_path` and the Flask test client. Cover:

- Recursive and non-recursive scans, subdirectory scans, uppercase extensions, unsupported and hidden files.
- Symlinks: one outside the root is skipped, one inside is kept. Rejected `subdir` values (`..`, absolute, hidden, symlink escape).
- Accessing `/<gallery>/index.html` records the files in `media` with the right `images`/`videos` rows and shows them; a second request with no changes adds nothing and doesn't rehash.
- A new, changed, removed and restored file, with rating and flag preserved. A subgallery scan marks missing only files under that subdirectory.
- A rename or move keeps its rating and flag and counts as moved, not added plus missing.
- Duplicate content at two paths shares a rating.
- An unreadable directory leaves its existing rows unmarked; a 404 for an unknown gallery.
- Migration `0002` upgrades from `0001` with existing data and rolls back cleanly.
- The new config validation errors.

## 9. Verify

```sh
source .venv/bin/activate
pytest
ruff check . && ruff format --check .
```

Then run `zeitgeister --config <temp config> run` against a temporary gallery. Request `/<gallery>/index.html` with `curl`, add, rename and remove a file, request it again, and report the `media` rows each time. Also run `zeitgeister --config <temp config> build` and report its output.

## 10. Document

Update `README.md`: the Database table (`media`, `images`, `videos`, and `media_id` in ratings/labels), migration `0002`, the `build` output, the new validation rules, the source layout (`scanning/`), and how missing files and moves behave. Then propose the next prompt.
