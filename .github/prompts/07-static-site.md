# 07 - Static Rendering for Offline Browsing

Export the galleries as a self-contained static site that can be opened from a folder, a USB stick or
any plain web server, with no Zeitgeister server and no internet. Read `README.md` ("Static page
generation and caching"), `copilot-instructions.md` and prompts `03`-`06` first. This is not live-server
caching (that is a separate, later `08-caching`); it replaces the README's idea of caching rendered HTML.

## Scope

In:

- `zeitgeister build --static [--output DIR]` (the existing `build` scan runs first, then the export).
  Default output is `<data_dir>/site`. The output is never inside an image root; refuse if it is.
- Static pages for: front page, every gallery and subgallery (Thumbnails and Originals tabs, every
  pagination page), every image page, and every slideshow page.
- Assets: theme CSS and JS, thumbnails, originals (or links to them), and the slideshow libraries.
- Incremental rebuilds and stale-file cleanup.
- Tests, README and `copilot-instructions.md` updates.

Out: the live server caching anything (the server stays dynamic), themes (still only one), a file
watcher, uploading or deploying the site, password protection, search.

## Decisions

- **Output works from `file://`.** Every link and asset URL is *relative* and names a real file. No
  link may rely on `index.html` being implied by a trailing slash or on a server rewriting paths.
  Compute the relative prefix from each page's depth.
- **Layout mirrors the gallery tree**:
  - `index.html` for the front page;
  - `<gallery>/index.html`, `<gallery>/thumbnails.html`, `<gallery>/originals.html`,
    `<gallery>/slideshow.html`, and the same inside each subdirectory;
  - image pages at `<gallery>/<path>.html` (so `a/IMG_1.jpg` becomes `a/IMG_1.jpg.html`);
  - `_static/` for theme assets, `_thumb/<sha256>.webp`, `_media/<gallery>/<path>` for originals,
    `_vendor/` for third-party libraries.
- **Rendering reuses the live templates.** Render through the Flask app (test client or
  `app.test_request_context`) with a `static_site` flag in the template context, so there is one set
  of templates. In static mode `url_for`-style links are converted to relative file URLs by one
  helper, not by post-processing HTML with regexes. If a template needs to differ, branch on the flag.
- **No editing UI.** The static site has no rating, flag, filter, sort or "Make Cover" controls, no
  rating or flag indicators, no `<form>`, and none of `marks.js`, `toolbar.js` POST logic or the
  filter partial. Branch on the `static_site` flag in the templates to leave them out. Viewing
  controls that need no database (previous/next, tabs, breadcrumbs, slideshow) stay.
- **User 1's choices drive the content.** The site is a rendering of user 1's (`ADMIN_USER_ID`)
  state, applied exactly as the live pages apply it:
  - each gallery's sticky filter and sort (`view_settings` from `05`: `min_rating`, `flagged`
    any/only/hide, `name_contains`, `sort`, `descending`) decide which files are listed, their order,
    and pagination, on every tab and for subgalleries;
  - image pages, previous/next links and slideshow playlists use the same filtered order;
  - a file that the filter hides gets no image page, no thumbnail and no original in the output, and a
    directory left empty by the filter gets no tile (unlike the live server, which shows tiles
    regardless of the filter);
  - the gallery cover follows the live rule (chosen cover, else the first listed image);
  - changes made in the live UI reach the static site through the lock and automatic rebuild below;
    there is no flag to ignore the view. To export everything, reset the filter live.
  Ratings and flags themselves are never displayed.
- **Originals:** `--media copy|link|skip`, default `copy`. `link` uses hard links when on the same
  filesystem and falls back to copy; never symlinks, since they break when the site is moved. `skip`
  produces pages whose Originals and image views point at thumbnails only, and says so in the summary.
  Copy only when the destination is missing or differs in size or mtime.
- **Thumbnails** are generated through `ThumbnailService` for every indexed image (not just requested
  ones) and copied or linked to `_thumb/`. Files with no thumbnail get the placeholder, as live.
- **Slideshow offline.** `file://` pages cannot `fetch()` JSON or load ES modules (so not Shoelace),
  and the live page loads Vegas and Shoelace from a CDN, so:
  - embed the playlist in the page as `<script type="application/json" id="playlist">` and have
    `slideshow.js` read it when present, falling back to `data-playlist` and `fetch` as today;
  - the static slideshow does not use Shoelace: it has plain buttons (glyph icons), and no rating,
    flag or clear controls;
  - at export time, download the pinned Vegas 3.0.0 CSS and JS from jsDelivr once, cache them in
    `<data_dir>/vendor/`, and copy them into `_vendor/vegas/`. The static pages link to `_vendor/`.
  - The libraries are still never committed to the repository. If the download fails and nothing is
    cached, the build fails with a clear message, and `--no-slideshow` skips slideshow pages and the
    vendor download.
  - Shuffle is client-side in static mode (random seed in the browser); the baked-in order is the
    non-shuffled order and the seed in the URL is ignored.
- **Config:** optional `static:` section: `output_dir`, `media` (`copy|link|skip`).
  CLI flags override it. Unknown keys are rejected, as elsewhere.
- **Incremental builds.** Write `<output>/.zeitgeister-manifest.json` mapping each generated file to
  a content hash (pages) or size and mtime (media). Rewrite only changed files. After building, delete
  files listed in the old manifest but not the new one, and delete empty directories. Never delete a
  file that is not in the manifest. `--clean` removes the whole manifest-listed output first.
- **Invalidation is by comparison, not bookkeeping.** Re-render every page each build and write it only
  if its bytes changed. Rendering is cheap next to copying media; this avoids stale-cache bugs when
  ratings, config or templates change.
- **Determinism.** Same inputs give byte-identical output (no timestamps in pages), so that the
  comparison above works and diffs are meaningful.
- **Names that cannot be files.** Paths containing characters that are invalid on common filesystems
  are not expected; URL-quote when linking, but write the raw file name. A source file literally named
  `<x>.html` is fine because image pages are `<x>.html.html`.
- **Automatic rebuild and gallery lock.** Each gallery is either unlocked (default) or locked, stored
  in the database per gallery (new migration; user 1 is the acting user, as in `05`).
  - *Unlocked:* any change to that gallery's rating, flag, cover, filter or sort (the POST routes
    `_rate`, `_flag`, `_cover`, `_view`), and any scan that changes its files, schedules a rebuild of
    that gallery's static pages, plus the front page. Rebuilds are debounced (default 5 seconds of
    quiet, `static.rebuild_delay_seconds`) and run on one background worker thread, one at a time, so
    rapid star-clicking causes one build. The POST routes never wait for it.
  - *Locking* renders the gallery immediately, and waits for it to finish before the lock takes
    effect, so the site you froze is the one you see. While locked the gallery's filter, sort, flag
    and cover operations are refused (HTTP 409, JSON `{"error": "gallery is locked"}`; forms redirect
    without a flash, since there are no sessions), and their controls are disabled in the live UI. The static files for a
    locked gallery are not touched by scans or by other galleries' rebuilds.
  - *Star rating works in both states.* While locked, a rating is saved but does not trigger a
    rebuild and does not change the frozen site, even when `min_rating` would now include or exclude
    the file. Unlocking schedules a rebuild, so the site catches up with ratings made while locked.
  - Automatic rebuilds only happen once the output folder holds a manifest, i.e. after a first
    `build --static` or a lock; a site that was never built is not created behind the user's back.
  - A rebuild failure is logged and shown in the toolbar status, and is retried on the next change.
  - The CLI `zeitgeister build --static` renders every gallery regardless of lock state, and
    `--gallery NAME` limits it to one.
  - The toolbar shows a lock/unlock icon button and a small status (`Up to date`, `Rebuilding...`,
    `Rebuild failed`, `Locked`). Put it in the floating toolbar on gallery and image pages, using the
    plain button (lock/unlock glyphs; Shoelace is not loaded on those pages). Its state comes from `GET
    /_static/<gallery>` (`{locked, status}`), and `POST /_lock/<gallery>` takes `locked=1|0`.
- **Reserved names** are unchanged from the live server (`index.html`, `thumbnails.html`,
  `originals.html`, `slideshow.html`); those directories are skipped with the same warning.
- **Exit code** is non-zero if any page fails to render. A missing or unreadable image is a warning,
  not a failure, and its page links to the placeholder.
- **Pagination:** every pagination page the live server serves gets its own file. Use the live
  server's page parameter as a guide and name files `index.html`, `index-2.html`, ... (the Thumbnails tab is both `index*.html` and
  `thumbnails.html`; Originals is `originals*.html`) (same for
  `thumbnails` and `originals`), and make prev/next/page links point to those files.

## Implementation notes

- Put the exporter in `src/zeitgeister/static_site/` (`exporter.py`, `links.py`, `manifest.py`,
  `vendor.py`). Keep `cli.py` thin.
- `links.py`: one function taking the page's output path and a target output path and returning the
  relative URL (`posixpath.relpath`), plus the mapping from a live route (endpoint and arguments) to
  an output path. Expose it to templates as the static-mode `url_for`.
- Walk the galleries with the same listing, playlist and navigation helpers the live routes use (for
  example `build_playlist` in `web/slideshow.py`) so static and live content cannot drift apart.
- The scan is run once up front; static rendering itself must not call the scanner again per page.
- Write files atomically (temp file then `os.replace`) so an interrupted build never leaves a
  half-written page.
- Print a summary: pages written, unchanged, removed; media copied, linked, skipped; thumbnails
  generated; total size.

## Tests

Use the fixtures and temporary directories from the existing tests. Add a few focused cases:

- a tree with a subdirectory and an image produces the expected files, and every `href`/`src` in every
  generated page resolves to an existing file in the output;
- no generated page contains an absolute (`/...`) or `http(s)://` URL to our own assets, a
  `<form method="post">`, or a reference to `_playlist`; the slideshow page has an inline playlist
  (vendor download is stubbed; no network in tests);
- rebuilding unchanged input rewrites nothing; flagging a file with a `hide` filter (or changing sort
  or `min_rating`) changes the affected listings and removes or adds that file's page and media;
  removing a source file removes its page and media from the output and leaves unlisted files alone;
- `--media link` creates hard links, `--media skip` creates none;
- refusing an output directory inside an image root;
- unlocked: several quick rate/flag/`_view` POSTs cause a single rebuild after the debounce (use a
  short delay and a hook or event to wait; no sleeps on wall-clock guesses), and the static pages
  reflect them;
- locking renders first, then `_flag`, `_cover` and `_view` return 409 while `_rate` still succeeds
  and triggers no rebuild; unlocking schedules a rebuild that picks up the ratings;
- a scan that changes files in a locked gallery leaves its static output untouched.

## Acceptance

`zeitgeister build --static`, then opening `<data_dir>/site/index.html` straight from the filesystem in a
browser with the network off: browse front page, gallery, subgallery, both tabs and every pagination
page, open images and step through previous and next, and run the slideshow with Ken Burns motion and
the toolbar. With the server running, flag a file under a `hide` filter and see the static page
change a few seconds later; lock, confirm filter, sort, flag and cover are refused while star rating
still works; unlock and see the site catch up. Then `ruff check` and `pytest` pass.
