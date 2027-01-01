---
mode: agent
description: Add the Thumbnails/Originals tabs to the already-built gallery and subgallery views
---

# 03b — Originals Tab

Read `README.md` (Status, Gallery View, Primary Application Endpoints) and `.github/copilot-instructions.md` first. `03-gallery-view.md` and `04-image-view.md` are already applied, and `03-gallery-view.md` has since been amended to add **Thumbnails** and **Originals** tabs. This prompt brings the existing code in line with that amendment. Read sections 3, 6, 7 and 8 of `03-gallery-view.md` for the full intent, then check the current code and extend it rather than re-creating anything.

Scope: the tabs and the Originals list only. No ratings, flags, filter/sort controls, slideshow, themes or HTML caching.

## What already exists (do not redo)

- `web/__init__.py` with the `gallery`, `gallery_html`, `subgallery` and `subgallery_html` endpoints (scan on access), sharing one view function and `gallery.html`, which lists subgallery tiles and a paginated thumbnail grid. Tiles link to the image page (`image` endpoint, from `04`).
- `web/listing.py` (`split_directory`, `paginate`), `web/media.py` (`/_media/...`, `/_thumb/...`), `partials/` (breadcrumb, tile, pagination, toolbar), the image page with previous/next and a back link, and `MediaDetails` and `media_details()` (one file).
- `list_media(gallery, scope)` returns `MediaItem` without size, mtime or dimensions.

## Decisions

- **URLs:** `/<gallery>/thumbnails.html`, `/<gallery>/originals.html`, and `/<gallery>/<subdir>/thumbnails.html`, `/<gallery>/<subdir>/originals.html`. `index.html` and the trailing-slash URLs keep working and show the Thumbnails tab, with content identical to `thumbnails.html`. The names `index.html`, `thumbnails.html` and `originals.html` can't be subdirectories.
- **Scanning:** all of these URLs scan on access. The 404 rules are unchanged on every one.
- **Originals rows:** each links to the **image page** (as Thumbnails tiles already do), not to `/_media`.
- **Back link:** the image page's "Back to gallery" link goes to the directory's `thumbnails.html`, on the page that contains the file. It doesn't remember which tab the visitor came from.

## 1. Storage

Add `list_media_details(gallery: str, scope: ScanScope) -> list[MediaDetails]` to `Storage` and `SqliteStorage`: like `list_media` (present files only, ordered by filename), plus `size`, `mtime_ns`, and `width`/`height` from `images` or `videos` (`None` for videos and unknown dimensions). One query, not one per file. Reuse the existing `MediaDetails`.

## 2. Routes and templates (`web/`)

- Register the new routes with distinct endpoint names (for example `gallery_thumbnails`, `gallery_originals`, `subgallery_thumbnails`, `subgallery_originals`) on the same view function, choosing the tab from the URL. Check that they don't conflict with the image route `/<gallery>/<file:file>` (a request for `.../originals.html` must reach the gallery view, not the image 404) or with `/_media`, `/_thumb`, `/static` and the health endpoints.
- Split `gallery.html` into shared layout plus two media partials, `partials/thumbnails.html` (the current grid) and `partials/originals.html`. Breadcrumb, heading, `body` (root only), subgallery tiles (page 1 only), pagination, footer and toolbar are shared.
- **Tab bar:** under the heading, `<nav aria-label="View">` with **Thumbnails** and **Originals** links for the current directory, `aria-current="page"` on the active one. Tab links drop `?page`. Pagination links stay on the current tab.
- **Subgallery tiles** link to the child's trailing-slash URL (Thumbnails), on both tabs.
- **Originals list:** the same files, order and pagination as Thumbnails, one per row. Left: an image shown from `/_media/...` sized to the row width (`max-width: 100%; height: auto`, `loading="lazy"`, and `width`/`height` attributes when known); or, for a video, the placeholder with a "video" badge. Right: the filename, MIME type, human-readable size, dimensions (images, when known) and modified date (UTC, `YYYY-MM-DD HH:MM`). The media links to the image page. Below a narrow-screen breakpoint, the metadata sits under the media.
- Update the image page's back link as decided above, and anywhere else that links to a directory's gallery page so it still resolves.
- Escape everything interpolated, and build URLs with `url_for`.

## 3. Styling

Extend `style.css` only: the tab bar, the Originals rows and the metadata block. Keep light and dark via `prefers-color-scheme`.

## 4. Tests

Extend the existing gallery and image view tests rather than copying them. Cover:

- `list_media_details` (size, mtime, dimensions for images, `None` for videos, only present files in scope).
- `index.html`, the trailing-slash URL and `thumbnails.html` return identical content; `originals.html` lists the same files in the same order; the tab bar links to both views and marks the active one.
- The same URLs work under a subdirectory; a non-recursive gallery's subdirectory, an unknown gallery and a missing directory are 404 on all of them.
- Each of the three URL kinds scans: add a file on disk, then request `originals.html` first, and the file appears.
- Originals rows: lazy-loaded `/_media/...` images with width/height, a video placeholder with badge, the metadata fields (HTML-escaped, with a filename containing `<` and `&`), and a link to the image page.
- Pagination on Originals: page boundaries, links that stay on the tab, subgallery tiles on page 1 only.
- The image page's back link goes to `thumbnails.html` with the right `?page=`. The existing gallery, image, `/_media` and `/_thumb` tests still pass.

## 5. Verify

```sh
source .venv/bin/activate
pytest
ruff check . && ruff format --check .
```

Then run `zeitgeister --config <temp config> run` against a temporary recursive gallery with several generated images (different sizes), a fake `.mp4` and a subdirectory, and `max_per_page` set low. With `curl`, report `thumbnails.html` and `originals.html` for the gallery and the subgallery, and a diff of `index.html` against `thumbnails.html`. Open both tabs in a browser (use the IDE browser tools if available) and check the tab switching, that images fit the page width, that metadata sits on the right and moves below on a narrow window, and that lazy loading doesn't shift the layout.

## 6. Document

Update `README.md`: the Status table, the Primary Application Endpoints list (the tab URLs, that `index.html` is the Thumbnails tab, that all three scan, and the reserved subdirectory names), and the Gallery View section (tabs, Originals layout and metadata, the image page's back link). Then say what the next prompt is: `05-ratings-filter-sort`, whose controls and Filter dialog must apply to both tabs.
