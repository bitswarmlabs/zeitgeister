---
mode: agent
description: Build the front page, gallery and subgallery views, media file serving and thumbnails
---

# 03 — Gallery View

Read `README.md` (Status, Open Questions, Gallery Navigation, Thumbnail Generation) and `.github/copilot-instructions.md` first. This builds on `00`–`02`, which are implemented: check the current code and extend it rather than re-creating anything.

Scope: a browsable gallery. Serve the original files, generate thumbnails, and render the front page and gallery/subgallery views, each with a **Thumbnails** tab and an **Originals** tab, plus breadcrumbs and pagination. No image view page, ratings, flags, filter/sort controls, slideshow, themes, HTML caching, "Make Cover" or Prometheus. Those come later.

## What already exists (do not redo)

- `Gallery` (`name`, `display_name`, `path`, `recursive`, `default`, `.title`), `Config`, and the `scanning/` package with `ScanService`, `ScanScope` and `ScanReport`.
- Storage: `media`, `images`, `videos` tables; `list_galleries`, `list_media(gallery, scope)` returning `MediaItem` (`path`, `kind`, `mime_type`, `sha256`), `apply_scan`.
- `web/create_app(config, storage)`: `/` (placeholder front page), health endpoints, and `/<gallery>/`, `/<gallery>/index.html`, `/<gallery>/<subdir>/` and `/<gallery>/<subdir>/index.html`, which scan on access and render a plain `gallery.html` listing.
- `web/static/css/style.css`, and the existing Docker and Skaffold setups, which mount `/data`.

## Decisions for this stage

These settle the README's Open Questions for serving, thumbnails and the data directory. Update the README to match.

- **Original files:** `GET /_media/<gallery>/<path:file>`. The `_` prefix keeps these URLs clear of gallery names, which must not start with `_`. The future image page keeps `/<gallery>/<image>`.
- **Thumbnails:** `GET /_thumb/<sha256>.webp`, addressed by content hash, so renames and moves keep the same thumbnail and responses can be cached forever.
- **Data directory:** a new config key `data_dir`, for generated files. Thumbnails live in `<data_dir>/thumbnails/`.
- **Video posters:** not generated (Pillow can't read video). Videos show a static placeholder tile with a "video" badge. Poster frames are a later stage.
- **Tabs:** every gallery and subgallery directory has two views, a thumbnail grid and a vertical list of originals. Their URLs are `/<gallery>/thumbnails.html` and `/<gallery>/originals.html`, and `/<gallery>/<subdir>/thumbnails.html` and `/<gallery>/<subdir>/originals.html`. The existing `index.html` (and the trailing-slash URL) shows the Thumbnails tab, with content identical to `thumbnails.html`. The names `index.html`, `thumbnails.html` and `originals.html` therefore can't be used for a subdirectory.
- **Scanning:** all three URLs scan the directory on access, exactly as `index.html` does, so none of them can show stale data.
- **Defaults:** sort by filename, case-insensitive. The gallery's cover is its first image by path. `default: true` still has no effect.

## 1. Config and models

- `Gallery` gains `teaser` and `body` (optional Markdown strings) and `max_per_page` (integer `>= 0`, default 0 for unlimited).
- Validate `Gallery.name` as a URL segment: `^[A-Za-z0-9][A-Za-z0-9_-]*$`, and not one of the reserved names `static`, `livez`, `readyz`, `healthz`, `prometheus`. Reject duplicate `display_name` values. Clear error messages, and update any existing test that uses an invalid name.
- New top-level `data_dir` (default `/data`, like `database_url`). Reject one that lies inside a gallery root. Relative paths resolve against the working directory, as for other paths.
- New `thumbnails` section: `max_width` and `max_height` (positive integers, default 320 each), and `quality` (1–100, default 80). Add a comment that these move into the theme when theming lands.
- Update `config.example.yaml`, `run/config.yaml` and the README configuration section. Example values must validate.

## 2. Thumbnails (`thumbnails/`)

A `ThumbnailService(data_dir, max_width, max_height, quality)` with no Flask import:

- `ensure(sha256, source: Path) -> Path` returns the path of `<data_dir>/thumbnails/<sha256[:2]>/<sha256>-<w>x<h>.webp`, creating it when missing. The size is part of the name so changing the limits regenerates.
- Fit within the max box keeping aspect ratio, never upscale, apply EXIF orientation, and convert to RGB or RGBA as needed. Animated images use their first frame. For JPEG, use `Image.draft` to decode cheaply.
- Write atomically (temp file in the same directory, then rename), and take a per-hash lock so concurrent requests don't generate the same file twice.
- Read the source only; never write to a gallery root. Bad or oversized images raise a specific `ThumbnailError` (keep Pillow's decompression-bomb protection on) and are logged, not fatal.

## 3. Storage

Add a frozen dataclass `MediaDetails` to `models.py` (a `MediaItem` plus `size`, `mtime_ns`, and `width`/`height`, which may be `None`). Add to the `Storage` interface and `SqliteStorage`, all read-only:

- `list_media_details(gallery: str, scope: ScanScope) -> list[MediaDetails]`: like `list_media`, with size, mtime and dimensions (from `images` or `videos`). Used by the Originals tab.
- `first_image(gallery: str) -> MediaItem | None`: the non-missing image with the smallest path in an active gallery.
- `find_media(gallery: str, path: str) -> MediaItem | None`: a non-missing row of an active gallery.
- `find_image_source(sha256: str) -> tuple[Path, str] | None`: a gallery root and relative path for a non-missing image with that hash, in an active gallery.

## 4. Serving (`web/`)

Flask code stays in `web/`.

- `/_media/<gallery>/<path:file>`: serve only a file the index knows (`find_media`), so hidden and unsupported files are never served. Resolve the path, and 404 if it is not inside the gallery root (symlink escape) or the file is gone. Support conditional and `Range` requests (videos need them), the stored MIME type, and `Cache-Control: no-cache`.
- `/_thumb/<sha256>.webp`: validate the hash as 64 lowercase hex characters, look up the source with `find_image_source`, and serve `ThumbnailService.ensure(...)`. Send `Cache-Control: public, max-age=31536000, immutable`. Unknown hash or `ThumbnailError` returns 404.
- Never trust the URL: no path outside a gallery root is ever opened.

## 5. Front page

- `/` and `/index.html` (currently only `/` works) show a grid of the active galleries: cover thumbnail (`first_image`, or a placeholder when the gallery has no scanned images), `title`, and `teaser` rendered as Markdown. Each links to its gallery view.
- The front page does not scan. Galleries not yet scanned show the placeholder until their page is visited.

## 6. Gallery and subgallery views

Keep scan-on-access and the existing 404 rules. Render with Jinja templates in `web/templates/` (a shared `base.html` plus partials). The Thumbnails and Originals tabs share everything below except the media area, so share one route function and one page layout, and switch only the media partial.

- **Routes:** `/<gallery>/`, `/<gallery>/index.html`, `/<gallery>/thumbnails.html`, `/<gallery>/originals.html`, and the same four for `/<gallery>/<subdir>/`. Use distinct endpoint names so `url_for` can build each. An unknown gallery, invalid subdirectory or non-recursive subdirectory is a 404 on every one of them.
- **Tab bar:** directly under the heading, a `<nav aria-label="View">` with two links, **Thumbnails** (`thumbnails.html`) and **Originals** (`originals.html`), for the current directory. Mark the active tab with `aria-current="page"` and a style; `index.html` marks Thumbnails. Tab links drop `?page`.
- **Header:** breadcrumb (`Home` › gallery title › each subdirectory segment, the last one not a link), then `body` rendered as Markdown on the gallery root only.
- **Subgalleries:** the immediate child directories that contain non-missing media (directly or deeper), as tiles using the first image beneath each as its thumbnail, with the directory name. Only for `recursive` galleries. Each links to that directory's Thumbnails view (its trailing-slash URL). Shown on both tabs.
- **Thumbnails tab, media grid:** the files directly in this directory (list with a non-recursive scope), sorted by filename. Images show their thumbnail; videos show the placeholder tile with a "video" badge. Each tile shows the filename and links to its original at `/_media/...` for now (the image page replaces this later). Use `loading="lazy"` and explicit CSS sizing so the layout doesn't jump.
- **Originals tab, media list:** the same files in the same order (`list_media_details`), stacked vertically, one per row. Each row has the media on the left and a metadata block on the right: filename, type (MIME), file size in a human-readable form, dimensions (images, when known) and the modified date (from `mtime_ns`, shown in UTC as `YYYY-MM-DD HH:MM`). An image is the original file from `/_media/...` sized by CSS to fit the row's width (`max-width: 100%; height: auto`), using `loading="lazy"` and its `width`/`height` attributes when known so the layout doesn't jump. A video is the placeholder image with a "video" badge, as on the Thumbnails tab. The media links to its original, like tiles do. On narrow screens the metadata moves below the media.
- **Pagination:** applies to both tabs with the same `?page=N` rules. When `max_per_page > 0` and there are more items, paginate. Show previous/next, numbered links and "Page X of Y", below the media area, with links that stay on the current tab. A non-numeric or too-small `page` means 1; a too-large one means the last page. Show subgallery tiles on page 1 only.
- **Counts and warnings** from the scan report stay visible in a small footer, not the main content.
- Keep scan warnings, empty state ("No media found"), and the unreadable-root 200 behavior.
- Markdown: render with `markdown-it-py` with raw HTML disabled, so config text can't inject markup. Add the dependency to `pyproject.toml`.
- Everything interpolated into HTML is escaped (Jinja autoescape); build URLs with `url_for` or quote path segments.

## 7. Styling

Extend `style.css` only: a responsive CSS grid for tiles, a breadcrumb, a tab bar, the Originals rows and their metadata block, a pagination bar, a video badge, and a placeholder tile. Light and dark via `prefers-color-scheme`. Keep it small and don't build the theming system yet. Add a static placeholder image (SVG) under `web/static/`.

## 8. Tests

Use `tmp_path` and the Flask test client, with real tiny images made by Pillow. Cover:

- Config: invalid, reserved and duplicate names, duplicate `display_name`, `max_per_page` and `thumbnails` bounds, and `data_dir` inside a gallery root.
- Thumbnails: size limits and aspect ratio, no upscaling, EXIF orientation, a name that includes the hash and size, cached on the second call, a corrupt file raising `ThumbnailError`, and nothing written in the gallery root.
- `/_media`: serves a known file; 404 for unknown, missing, hidden and unsupported files, for `..` and encoded traversal, and for a symlink leaving the root; `Range` returns 206.
- `/_thumb`: a valid hash serves WebP with the immutable header; a malformed or unknown hash, and a video hash, return 404; a renamed file keeps its URL.
- Front page: `/` and `/index.html` list galleries with title, rendered teaser and cover or placeholder; raw HTML in a teaser is escaped.
- Storage: `list_media_details` returns size, mtime and dimensions for images, with `None` dimensions for videos, and only present files in scope.
- Gallery view: breadcrumb, subgallery tiles, direct files only, video badge, sort order, body shown on the root only, pagination (page boundaries, invalid `page`), empty state and the unreadable-root warning.
- Tabs: `index.html`, the trailing-slash URL and `thumbnails.html` return identical content; `originals.html` lists the same files in the same order; the tab bar links to both views with the right `aria-current`; the same URLs work under a subdirectory and 404 for a non-recursive gallery's subdirectory or an unknown gallery; each of the three URLs scans (a file added on disk appears on a first request to `originals.html`).
- Originals tab: image rows use `/_media/...` with lazy loading and width/height attributes; a video row shows the placeholder and badge; filename, type, human-readable size, dimensions and modified date are shown and HTML-escaped; pagination and subgallery tiles behave as on the Thumbnails tab and stay on the current tab.

## 9. Verify

```sh
source .venv/bin/activate
pip install -e ".[dev]"
pytest
ruff check . && ruff format --check .
```

Then run `zeitgeister --config <temp config> run` against a temporary recursive gallery containing a few generated images, a fake `.mp4` and a subdirectory. With `curl`, report: `/`, the gallery page, `thumbnails.html` and `originals.html` for the gallery and a subgallery, a `/_media/...` request (including one with a `Range` header), a `/_thumb/...` request (status, type and headers), and a traversal attempt. Confirm that nothing was written inside the gallery root. Open the pages in a browser and check that the layout renders (use the IDE browser tools if available).

## 10. Document

Update `README.md`:

- Status table (front page, media serving, thumbnails, gallery view with Thumbnails and Originals tabs, breadcrumbs and pagination done; image view, "Make Cover" and video posters not started).
- Endpoints: `/`, `/index.html`, `/<gallery>/thumbnails.html`, `/<gallery>/originals.html` (and the subgallery forms, noting that `index.html` is the Thumbnails tab, all three scan, and those three names can't be subdirectories), `/_media/...`, `/_thumb/...`. Note `/index.html` now works, and remove it from the known gaps along with the name-validation gap.
- Configuration: `data_dir`, `thumbnails`, the new gallery keys, the name rules and reserved names.
- Source layout (`thumbnails/`), Web Assets, and the Docker and Skaffold notes about `data_dir`.
- Move the resolved items out of Open Questions (serving URLs, data directory, the thumbnail sizes and format; keep video posters open).

Then propose the next prompt: `04-image-view` (the `/<gallery>/<image>` page, "Make Cover", and the floating toolbar), followed by `05-ratings-filter-sort`.
