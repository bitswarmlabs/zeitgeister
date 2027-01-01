---
mode: agent
description: Add star ratings, flags, and sticky filter and sort controls to the gallery and image views
---

# 05 — Ratings, Flags, Filter and Sort

Read `README.md` (Status, Open Questions, Gallery Features, Gallery Navigation, Database) and `.github/copilot-instructions.md` first. This builds on `00`–`04`: check the current code and extend it rather than re-creating anything. `04-image-view.md` must already be applied (image page, toolbar, `/_cover/...`, migration `0003`). If it is not, stop and say so.

Scope: 0–5 star ratings and a flag for every image and video, and Filter and Sort controls whose choices are remembered in the database. No slideshow, themes, HTML caching, labels UI or user accounts. Those come later.

## What already exists (do not redo)

- `image_ratings` (from `01`/`02`): `user_id`, `media_id` (nullable FK to `media.mid`, `SET NULL`), `image_sha256`, `rating` (`CHECK 0..5`), `flagged`, timestamps, unique on (`user_id`, `image_sha256`). The column name `image_sha256` is historical; it keys videos too, so keep it. `users` has `0` anonymous and `1` admin.
- Gallery and image pages, `web/listing.py` (`split_directory`, `paginate`), `/_cover/...` with its same-origin check, the floating toolbar, and `Storage` methods such as `list_media`, `find_media` and `media_details`.
- Ratings and flags are keyed by content hash, so they already survive renames and moves, and identical files share them.

## Decisions for this stage

These settle the README's "Users" and "Sticky settings" open questions. Update the README to match.

- **Acting user:** every edit is made as user `1` (`admin`). Define `ADMIN_USER_ID = 1` in one place (`models.py`) and read it through a single `current_user_id()` helper in `web/`, so accounts can replace it later. There is still no login, so anyone who can reach the server can edit, and write endpoints reject cross-site requests.
- **Sticky settings:** stored in the database, per user and per gallery. A subgallery uses its gallery's settings. The browser stores nothing.
- **Defaults:** no row means rating 0 (unrated) and not flagged. Sort by filename ascending, no filter.
- **Caching:** there is no HTML cache yet. When there is, rating, flag and settings changes must invalidate it (leave that open question in the README).

## 1. Database and storage

Migration `0004`, with the ORM in `storage/schema.py` updated so the consistency test passes. Add `view_settings`:

- `id`, `user_id` (FK `users.id`, cascade), `gallery_id` (FK `galleries.id`, cascade), unique on (`user_id`, `gallery_id`).
- `min_rating` (integer 0–5, default 0, `CHECK`), `flagged` (`'any'`, `'only'` or `'hide'`, default `'any'`, `CHECK`), `name_contains` (text, default `''`), `sort` (`'name'`, `'rating'` or `'flagged'`, default `'name'`, `CHECK`), `descending` (boolean, default false), `updated_at`.
- Upgrade-with-data and rollback are tested. `sync_galleries` must not delete or reset these rows.

Add frozen dataclasses in `models.py`: `Mark(rating: int, flagged: bool)` and `ViewSettings` (the fields above, validated, with the defaults above). Add to `Storage` and `SqliteStorage`, keeping all SQL in the storage layer:

- `marks(gallery: str, scope: ScanScope, user_id: int) -> dict[str, Mark]`: one query joining the scope's non-missing media to `image_ratings`, keyed by `sha256`. Missing rows mean the defaults, so omit them.
- `set_rating(gallery: str, path: str, rating: int, user_id: int) -> Mark | None` and `set_flag(gallery: str, path: str, flagged: bool, user_id: int) -> Mark | None`: upsert on (`user_id`, `sha256`), set `media_id` to that media row, and leave the other field alone. Return the resulting `Mark`, or `None` if the gallery is inactive or the file isn't indexed and non-missing. A rating outside 0–5 raises `ValueError`.
- `get_view_settings(gallery: str, user_id: int) -> ViewSettings` (defaults when absent) and `set_view_settings(gallery: str, settings: ViewSettings, user_id: int) -> bool`.

## 2. Ordering (`web/`)

Put the ordering logic in one place, a function such as `ordered_files(items, marks, settings) -> list[MediaItem]` in `web/listing.py`, with no Flask import. Later stages (the slideshow) reuse it.

- **Filter:** `rating >= min_rating`; `flagged` `only` keeps flagged files and `hide` removes them; `name_contains` is a case-insensitive substring match on the filename (not the directory path). All conditions must hold.
- **Sort:** by `name` (case-insensitive, ties by exact name), `rating` or `flagged`, with `descending` reversing the order. Ties always fall back to filename ascending so the order is stable.
- Only a directory's own files are filtered. Subgallery tiles are not filtered.
- Show "N of M shown" with a "Clear filter" link when a filter hides anything. Pagination applies after filtering and sorting.

Use it in the gallery page, on both the Thumbnails and Originals tabs (`03b-originals-tab.md`). The Originals tab also needs the star and flag controls in each row. In the image page, prev/next and "N of M" follow the same order. If the current file doesn't match the filter (for example just after unflagging it while viewing flagged only), include it in the list so the page still works. The back link's `?page=N` uses the same list.

## 3. Write endpoints (`web/`)

- `POST /_rate/<gallery>/<path:file>` with a form field `rating` (0–5 integer; 0 clears the stars).
- `POST /_flag/<gallery>/<path:file>` with a form field `flagged` (`1` or `0`).
- `POST /_view/<gallery>` with the filter and sort fields; missing fields mean the defaults, and invalid values are a 400. An `action=reset` field restores the defaults.
- Reuse the same-origin check as `/_cover` (extract it into a shared helper if it is inline): 403 for a cross-site `Origin` or `Sec-Fetch-Site`. Unknown galleries and files are 404; invalid input is 400.
- Respond with JSON (`{"rating": 3, "flagged": false}`) when the request has `Accept: application/json`, otherwise 303 to a `next` form field. Accept `next` only if it is a local absolute path (starts with a single `/`, no scheme, no `//`, no backslash), otherwise fall back to the file's page or the gallery page.
- All of these act as `current_user_id()`.

## 4. Templates and scripts

- A partial `partials/marks.html` with a macro for the star control and flag toggle. Each star is a `<button>` that submits `rating=N` (pressing the current rating again clears it), with an accessible name ("Rate 3 stars") and `aria-pressed`. The flag is a toggle button. Without JavaScript these are plain forms that redirect back.
- Show the control on every gallery tile and on the image page. A flagged tile is visibly marked. Tile controls must not break the tile link.
- A Filter/Sort dialog: a `<dialog>` with a form (minimum rating, flagged any/only/hide, filename contains, sort key, descending, Apply and Reset), opened by a new **Filter** button on the toolbar, on both the gallery and image pages. It submits to `/_view/<gallery>` and returns to the current page. Show the current values when it opens, and an indicator on the button when a filter is active. Opening the dialog needs JavaScript; everything else works without it.
- A small script in `web/static/js/` that progressively enhances the star and flag forms: submit with `fetch` (`Accept: application/json`), update the controls in place, and keep the scroll position. If the request fails, fall back to a normal submit. No libraries.

## 5. Styling

Extend `style.css` only: star buttons (filled and empty), the flag toggle, the flagged tile marker, the dialog, and the "shown" indicator. Light and dark via `prefers-color-scheme`. Controls must be keyboard-operable with visible focus.

## 6. Tests

Use `tmp_path` and the Flask test client, with real tiny images made by Pillow. Cover:

- Migration `0004`: upgrade with data, rollback, ORM consistency, and `sync_galleries` keeping the rows.
- Storage: `set_rating` and `set_flag` upsert independently (rating doesn't reset the flag, and the reverse), a rating of 6 or -1 raises, `marks` returns only files in scope, unknown or missing files return `None`, settings round-trip and are per gallery.
- Hash keying: renaming or moving a file keeps its mark after a rescan; identical files share one; a rating made on a video works; edits are recorded for user `1`.
- `ordered_files`: each filter alone and combined, each sort key ascending and descending, stable ties, case-insensitive name, and filtering on the filename and not the path.
- Endpoints: valid and invalid ratings and flags, JSON and redirect responses, an unsafe `next` ignored, cross-site `Origin` and `Sec-Fetch-Site` get 403, 404s, and `/_view` saving, resetting and rejecting bad values.
- Pages: settings are remembered across requests and new clients, and apply to the gallery and its subgalleries; pagination follows the filtered list; prev/next and "N of M" follow the filter and sort; the current file stays reachable when it no longer matches; a "shown" indicator and Clear filter appear only when something is hidden.

## 7. Verify

```sh
source .venv/bin/activate
pytest
ruff check . && ruff format --check .
```

Then run `zeitgeister --config <temp config> run` against a temporary gallery with several generated images, a fake `.mp4` and a subdirectory. With `curl`, report: a rating and a flag request (JSON and redirect forms), a cross-origin attempt, a `/_view` request, and the gallery page before and after (the order and what is hidden). Restart the server and show that the settings and marks persist. Then check in a browser (use the IDE browser tools if available): stars and flags update in place without losing the scroll position, the Filter dialog works, and the keyboard can operate the controls.

## 8. Document

Update `README.md`:

- Status table (ratings, flags, filtering and sorting done) and the suggested next steps.
- Endpoints: `/_rate/...`, `/_flag/...`, `/_view/<gallery>`.
- Database: migration `0004` and `view_settings`, plus the fact that marks are per user and content hash, and default to unrated and unflagged.
- Gallery View: the controls, the filter and sort options and their defaults, that subgalleries aren't filtered, and that settings are per gallery and stored in the database.
- Open Questions: remove "Users" and "Sticky settings", and note that edits act as `admin` with no login and that cached HTML must be invalidated by marks and settings changes once caching exists.

Then propose the next prompt: `06-slideshow`, covering the full-screen Ken Burns view that starts from the current image and follows the current filter and sort, with a note on which of the "Videos in slideshows" and default-gallery questions it needs answered first.
