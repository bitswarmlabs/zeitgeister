---
mode: agent
description: Add the image/video view page, prev/next navigation, "Make Cover" and the floating toolbar
---

# 04 — Image View

Read `README.md` (Status, Open Questions, Gallery Navigation, Thumbnail Generation, Gallery View) and `.github/copilot-instructions.md` first. This builds on `00`–`03`, which are implemented: check the current code and extend it rather than re-creating anything.

Scope: a page for a single image or video, navigation between the files of a directory, a "Make Cover" action that is remembered in the database, and a floating toolbar on the gallery and image pages. No ratings, flags, filter/sort controls, slideshow, themes, HTML caching or video poster frames. Those come later.

## What already exists (do not redo)

- `web/create_app(config, storage)` with the gallery/subgallery pages (`gallery`, `subgallery`, `gallery_html`, `subgallery_html` endpoints, scan on access), the front page, `web/listing.py` (`split_directory`, `paginate`), `web/media.py` (`/_media/<gallery>/<path:file>` and `/_thumb/<sha256>.webp`), and templates `base.html`, `gallery.html`, `index.html` and `partials/`.
- Storage: `list_media`, `find_media`, `first_image`, `find_image_source`, and the `galleries`, `media`, `images`, `videos` tables (currently migrations `0001`, `0002`). `MediaItem` has `path`, `kind`, `mime_type`, `sha256`.
- Gallery tiles currently link straight to `/_media/...`; the front-page cover is the first image by path.

## Decisions for this stage

These settle the README's "Image view" open question and part of "Users". Update the README to match.

- **Image URL:** `/<gallery>/<image>` and `/<gallery>/<subdir>/<image>`, where `<image>` is the file's indexed relative path, with no trailing slash (for example `/trips/2024/IMG_001.jpg`). A request without a trailing slash is an image when the index has a non-missing media file at that path. Otherwise, if it is a subdirectory of a recursive gallery, redirect to the same URL with a trailing slash (today's behavior); otherwise 404. Only indexed files are ever shown, and there is no scan on this page.
- **Original files** stay at `/_media/...`. Write actions live under `/_cover/...`, also clear of gallery names.
- **Cover:** stored as a content hash, `galleries.cover_sha256`, so it survives renames and moves and matches thumbnails. It is per gallery, not per subgallery. Subgallery tiles keep using their first image. It is used for the gallery's front-page thumbnail; if it is unset or no longer present, use the first image by path as now.
- **Users:** there is no login yet. Write actions are not tied to a user, may be made by anyone who can reach the server, and must reject cross-site requests. Say so in the README; the server is still a development server that must not face untrusted networks.
- **Toolbar:** only the buttons that exist now (top, bottom, and previous/next on the image page). Slideshow and filter buttons are added by later stages, so don't add dead buttons.

## 1. Database and storage

Migration `0003`, with the ORM in `storage/schema.py` updated so the consistency test passes:

- Add nullable `galleries.cover_sha256` (`String(64)`). Upgrade-with-data and rollback must be tested, and `sync_galleries` must never clear it.

Add to `Storage` and `SqliteStorage`:

- `media_details(gallery: str, path: str) -> MediaDetails | None`: `MediaItem` fields plus `size`, `mtime_ns`, and `width`/`height` (from `images` or `videos`, possibly `None`). Define the frozen `MediaDetails` dataclass in `models.py` unless `03-gallery-view.md` already added it, in which case reuse it.
- `get_cover(gallery: str) -> MediaItem | None`: the stored cover if it is a non-missing image in that active gallery, otherwise `first_image(gallery)`.
- `set_cover(gallery: str, sha256: str) -> bool`: set it only if a non-missing **image** with that hash exists in that active gallery; return whether it did. Keep all SQL in the storage layer.

Use `get_cover` for the front page.

## 2. Image view (`web/`)

New route `/<gallery>/<path:file>` (endpoint `image`), plus a template `image.html`. Check that it doesn't shadow `/_media/...`, `/_thumb/...`, `/static/...`, the health endpoints, or the existing directory routes (a request with a trailing slash or ending in `index.html` must still reach the gallery pages).

- **404** for an unknown or inactive gallery, or a path with no indexed, non-missing media file (including hidden segments and `..`).
- **Content:** an image is shown full size from `/_media/...` with CSS `max-width: 100%; height: auto`. A video uses `<video controls preload="metadata">` with the same URL (the server supports range requests). Use `alt` text from the filename.
- **Breadcrumb:** Home › gallery › each subdirectory (linked) › filename (not a link), reusing the existing partial.
- **Details:** filename, type, file size in a human-readable form, and dimensions when known. No hash display.
- **Prev/next:** the neighbours of this file among the files directly in its directory, in the same order as the gallery view (filename, case-insensitive, via `list_media` with a non-recursive scope). No wrap-around: omit the link at either end. Also show "3 of 12".
- **Back to gallery:** links to the directory page, on the page (`?page=N`) that contains this file when `max_per_page` is set.
- **Make Cover** (images only, shown in a small form): `POST /_cover/<gallery>/<path:file>`. It sets the cover with `set_cover` using the file's hash, then redirects (303) to the image page. Reject (403) when `Origin` is present and doesn't match the request host, or `Sec-Fetch-Site` is `cross-site`. 404 for unknown files, and 400 for videos. When the file is already the cover, show "This is the cover" instead of the button.
- **Keyboard:** `←` and `→` go to the previous and next file and `Esc` goes back to the gallery, in a small script in `web/static/js/`. It must ignore key events with modifiers or in form fields. The page works without JavaScript.
- Escape everything interpolated, and build URLs with `url_for` so filenames containing spaces, `#`, `?`, `%` and non-ASCII characters link correctly.

Update `gallery.html` so each media tile links to its image page instead of `/_media/...`.

## 3. Floating toolbar

- A partial `partials/toolbar.html`, included by `gallery.html` and `image.html`: "Top" and "Bottom" buttons, plus "Previous" and "Next" on the image page.
- It appears once the user has scrolled down and hides when scrolling up. The script goes in `web/static/js/` and uses no libraries. Without JavaScript the toolbar is hidden and the page stays usable.
- Buttons are real links or `<button>` elements with accessible labels and are keyboard focusable. Respect `prefers-reduced-motion` for the scrolling.

## 4. Styling

Extend `style.css` only: the image/video container, details list, prev/next bar, the cover form, and the toolbar. Keep light and dark via `prefers-color-scheme`. No theming system yet.

## 5. Tests

Use `tmp_path` and the Flask test client, with real tiny images made by Pillow. Cover:

- Migration `0003`: upgrade from `0002` with data, rollback, and the ORM consistency test. `sync_galleries` keeps `cover_sha256`.
- Storage: `media_details` (image, video, unknown), `get_cover` (stored; stale or missing falls back to the first image), `set_cover` (an image succeeds; a video, a missing file and another gallery's hash fail).
- Routing: an image at the root and in a subdirectory opens the image page. A subdirectory without a trailing slash redirects. A trailing-slash or `index.html` URL still shows the gallery. Unknown gallery, unknown file, hidden or `..` paths, and missing files return 404. `/_media`, `/_thumb` and `/healthz` still work.
- The page: shows the image or video element, details, breadcrumb, prev/next (none at either end), "N of M", and a back link with the right `?page=`. Filenames with special characters link and resolve correctly.
- Make Cover: a same-origin POST sets it and redirects to the image page; the front page then shows that thumbnail; cross-site `Origin` and `Sec-Fetch-Site` get 403; a video gets 400; a repeated POST is harmless; a moved or renamed cover file stays the cover; removing the cover file falls back to the first image.
- The gallery page links to image pages and includes the toolbar markup.

## 6. Verify

```sh
source .venv/bin/activate
pytest
ruff check . && ruff format --check .
```

Then run `zeitgeister --config <temp config> run` against a temporary gallery with a few generated images, a fake `.mp4` and a subdirectory. With `curl`, report: an image page, a subgallery image page, a video page, a missing image (404), a directory without a trailing slash (redirect), a same-origin and a cross-origin cover POST, and the front page afterwards. Open the image page and gallery in a browser (use the IDE browser tools if available) and check the layout, arrow-key navigation, and that the toolbar shows on scrolling down and hides on scrolling up.

## 7. Document

Update `README.md`:

- Status table (image view, "Make Cover" and the floating toolbar done; video poster frames not started), and remove `04-image-view` from the suggested next steps.
- Endpoints: the image URLs, `/_cover/...`, how an image URL is told apart from a subdirectory, and that media pages do not scan.
- Database: migration `0003` and `galleries.cover_sha256`.
- Gallery View: tiles open the image page; the cover rules; the keyboard shortcuts; the toolbar.
- Open Questions: remove "Image view" and narrow "Users" to "who may make edits once there are accounts".
- The no-login note for write actions.

Then propose the next prompt: `05-ratings-filter-sort`, covering the rating and flag controls in both views, the filter and sort widgets, sticky settings, and which of the open questions it needs answered first.
