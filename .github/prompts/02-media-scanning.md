---
mode: agent
description: Scan gallery roots and persist media metadata in SQLite
---

# 01 — Media Scanning

Read `README.md` and `.github/copilot-instructions.md` first. Build on the scaffold from `00-bootstrap.md`; check what exists and extend it.

Scope: discover media files and record them in SQLite. No gallery UI, thumbnails, rating/flag controls, filtering, sorting, or slideshow.

## 1. Media registry (`media/`)

- Replace the fixed extension set with a registry of media types: name, kind (`image` or `video`), extensions, MIME type.
- Register JPEG, PNG, GIF, WebP, MP4 and WebM. Adding a type must not require scanner changes.
- Match extensions case-insensitively. Keep `is_supported_media` working.

## 2. Scanner (`scanning/`)

- Define a small `Scanner` interface and a filesystem implementation that yields one record per supported file: relative POSIX path, filename, kind, size, `mtime_ns`.
- Honor each gallery's `recursive` setting.
- Skip hidden files and directories, and symlinks that resolve outside the gallery root. Don't follow directory symlinks.
- Only read from gallery roots. Never write to them.
- A missing or unreadable root or subdirectory is reported, not fatal.

## 3. Storage (`storage/`)

- Extend the `Storage` interface; keep all database access (ORM or SQL) inside the storage layer.
- `media` table keyed by (gallery name, relative path), with the scanned fields plus `rating` (0–5, default 0, `CHECK` constraint), `flagged` (default false) and `missing` (default false).
- Track the schema version with `PRAGMA user_version`.
- Syncing a gallery is one transaction: insert new files, update changed ones, mark absent ones `missing`, and clear `missing` when a file returns.
- A rescan must never reset `rating` or `flagged`.
- If a root or subdirectory couldn't be read, don't mark the files under it `missing`.

## 4. Config

- Reject duplicate gallery names and more than one `default: true`.
- Expand `~` in paths. Resolve relative gallery paths and `data_dir` against the config file's directory.
- Reject a `data_dir` that is inside a gallery root.

## 5. CLI

- `zeitgeister build` syncs every configured gallery and prints added, updated, missing and total counts for each, plus any warnings.
- Exit non-zero if any gallery root can't be read, after processing the others.
- Leave `run` unchanged. Scanning at server startup and watching for new files come later.

## 6. Tests

Use `tmp_path`. Cover:

- Recursive and non-recursive scans, uppercase extensions, unsupported and hidden files.
- Symlinks pointing outside the root.
- Rescans: new, changed, removed and restored files, with `rating` and `flagged` preserved.
- An unreadable or missing root leaves existing rows intact.
- New config validation errors.

## 7. Verify

```sh
source .venv/bin/activate
pytest
ruff check . && ruff format --check .
```

Run `zeitgeister --config <temp config> build` twice against a temporary gallery and report both outputs.

## 8. Document

Update `README.md`: `build` behavior, path resolution, new validation rules, the `slideshow` keys from `config.example.yaml`, and that renaming a gallery or moving a file starts a new record without its rating or flag. Then propose `02-gallery-web-view`.
