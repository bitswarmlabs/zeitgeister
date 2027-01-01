# Zeitgeister Image Gallery Maker

A simple, fast, and lightweight image gallery maker for your local images.  Built in Python 3 with best in-class libraries for web serving and image processing.  Use Github Copilot and Claude Sonnet to assist with code generation and documentation.  Maintain project documentation in Markdown format within this README.md file.


## Status

This README describes the target application. Not all of it exists yet.

| Area | State |
|---|---|
| Config, database, migrations, health endpoints, Docker, Skaffold | done |
| Media scanning, `display_name` | done |
| Front-page gallery selection, gallery and subgallery views, thumbnails, serving original files | done |
| Thumbnails and Originals tabs | done |
| Breadcrumbs, pagination, `teaser`, `body`, `max_per_page` | done |
| Image and video view, "Make Cover", floating toolbar (top, bottom, previous, next) | done |
| Video poster frames | not started |
| Ratings, flags, filtering and sorting | done |
| Slideshow (Ken Burns, floating controls, per-gallery settings) | done |
| Static rendering for offline browsing (`07-static-site`) | done (not yet checked in a browser) |
| Theming, Prometheus | not started |

Suggested next step: `07-video-posters` (poster frames and durations).

Known gaps in what exists:

- CI builds and publishes the image without running tests or lint.
- Stored dimensions ignore EXIF orientation, so the image view and Originals tab can show width and
  height swapped for rotated photos, and the layout can shift as they load on the Originals tab.

## Open Questions

Decide these before building the features that depend on them:

- **Default gallery:** what does `default: true` change?
- **Videos:** how they get a poster frame and duration (Pillow reads neither).
- **Caching:** speeding up the live server (scan results, ETag/304) is a separate, later prompt,
  `08-caching`. Offline use is covered by the static site (`07-static-site`).
- **Themes:** where user themes live and how the chosen theme is remembered.

## Application Architecture

- Simple, fast, and lightweight image gallery maker for your local images.
- Built in Python 3.15 with best in-class libraries for web serving and image processing.
- Use Github Copilot and Claude Sonnet to assist with code generation and documentation.
- Maintain project documentation in Markdown format within this README.md file.
- No database server required, just a simple SQLite file to store metadata.  External database support is planned for future releases.
- can run as a `zeitgeister` command line tool or as a web server with a simple web interface.
    - `zeitgeister run` starts the web server and serves the galleries on the configured host and port.
    - `zeitgeister build` generates the SQLite database with metadata by running the same scan as a gallery page request for every gallery. With `--static` it also renders the static site (see "Static page generation").
    - `zeitgeister db upgrade|history|rollback` manages the database schema.
- Application source should be designed in a pluggable fashion to permit easy addition of new features and functionality in the future.


## Gallery Features

- Supports multiple image roots (galleries) with recursive scanning.
- Galleries are scanned when they are accessed: each request for a gallery's `index.html` scans its source directory and records every media file in the database (see "Media Scanning"). New, changed, moved and removed files therefore appear on the next page load.
- Supports multiple image formats including JPEG, PNG, GIF, and WebP in addition to .mp4 and .webm video formats.
- When viewing a gallery:
    - Each image should be able to be given a 0-5 star rating in addition to a Flag/Unflag option for moderation purposes.  Ratings and flags are stored in the SQLite database.
    - There should be a Filter and Sort control widgets to allow the user to filter and sort the images in the gallery based on rating, flagged status, and filename.
    - Changes made here should be sticky and retained between sessions.


## Slideshow Features

"Start slideshow" appears at the top of every gallery page, and "Slideshow" in the image page toolbar.
It opens a full-screen Ken Burns slideshow that hides all other UI.

- Plays the current directory and every subdirectory beneath it (the gallery's `recursive` setting
  still applies), in the order of the current filter and sort. Started from an image page, it begins
  at that image.
- A video slide plays muted and loops until `seconds_per_slide` has passed, then the slideshow advances.
- Arrow keys go back and forth; at the end it loops to the start when `loop` is true.
- A floating toolbar appears when the mouse moves and fades after about two seconds, along with the
  cursor. It has previous, play/pause, next, shuffle, star rating, clear rating, flag, full screen and
  exit. Toolbar changes (shuffle) apply to that session only.
- Keys: Left/Right, Space (play/pause), F (full screen), S (shuffle), Esc (exit), 0-5 (rate).
- The position and shuffle order are kept in the page URL, so reloading resumes where you were.
- The engine is [Vegas](https://vegas.jaysalvat.com/) and the controls are
  [Shoelace](https://shoelace.style/) components, both loaded from the jsDelivr CDN at pinned
  versions, so the slideshow page needs internet access. Nothing is vendored in the repository.

Settings (global `slideshow:` section, overridable per gallery):

| Key | Default | Meaning |
|---|---|---|
| `seconds_per_slide` | 5 | time each slide is shown |
| `pan_speed` | 1.0 | how far the picture drifts; 0.5 is half as fast |
| `max_zoom` | 1.25 | zoom at the start of each image, easing to 1.0. `1.0` turns zoom and pan off, leaving the crossfade |
| `transition_seconds` | 1.0 | crossfade; must be less than `seconds_per_slide` |
| `shuffle` | false | random order |
| `include_videos` | true | include video files |
| `loop` | true | wrap around at the end |

Pan distance is limited to half of the zoom, so no edge of the picture is ever shown.


## Primary Application Endpoints

- `/index.html` - front page with gallery selection by thumbnail and gallery name
- `/<gallery>/index.html` - gallery view with filter/sort controls, thumbnails, and rating/flag controls.  Requesting it scans the gallery's source directory.
- `/<gallery>/<subdir>/index.html` - subgallery view.  each directory within gallery root becomes a subgallery, and requesting it scans that directory.  Subgalleries inherit the gallery's filter/sort settings and rating/flag controls. 
- `/<gallery>/thumbnails.html`, `/<gallery>/<subdir>/thumbnails.html` - the Thumbnails tab, identical to `index.html` and the trailing-slash URL
- `/<gallery>/originals.html`, `/<gallery>/<subdir>/originals.html` - the Originals tab.  All of these URLs scan the directory, so `index.html`, `thumbnails.html` and `originals.html` can't be subdirectory names (nor can `slideshow.html`): such directories are skipped with a warning.
- `/<gallery>/<image>` - view of one image or video, with rating/flag controls and a Slideshow button
- `/<gallery>/<subdir>/<image>` - the same for a file in a subdirectory
- `/<gallery>/slideshow.html`, `/<gallery>/<subdir>/slideshow.html` - the full-screen slideshow. Optional `start=<path>`, `shuffle=0|1` and `seed=<n>`. Like the other page names, `slideshow.html` can't be a file or subdirectory name.
- `GET /_playlist/<gallery>?dir=<subdir>` - the slideshow's JSON playlist, with the same optional parameters
- `POST /_cover/<gallery>/<path>` - make an image the gallery's cover
- `POST /_rate/<gallery>/<path>` - set a file's rating (`rating` is 0–5; 0 clears it)
- `POST /_flag/<gallery>/<path>` - flag or unflag a file (`flagged` is `1` or `0`)
- `POST /_view/<gallery>` - save the gallery's filter and sort: `min_rating` (0–5), `flagged`
  (`any`, `only`, `hide`), `name_contains`, `sort` (`name`, `rating`, `flagged`), `descending`
  (`1` or `0`). `action=reset` restores the defaults. Omitted fields take their defaults.

The last three take form data. With `Accept: application/json` they return the saved values as
JSON; otherwise they redirect (303) to the local path in `next`, or to the file's or gallery's page.
Invalid values return 400, unknown galleries or files 404, and cross-site requests 403.
- `/prometheus` - Prometheus metrics endpoint
- `/livez` - returns 200 while the server is running
- `/readyz` - returns 200 while the server is running
- `/healthz` - returns 200 while the server is running (used by the Docker healthcheck)
- `/_media/<gallery>/<path>` - an original image or video
- `/_thumb/<sha256>.webp` - a thumbnail

(Note `index.html` should be an assumed default for each directory, so that the user can navigate to a gallery or subgallery by simply entering the path in the browser address bar.)

An image URL has no trailing slash and names the file's indexed relative path, such as
`/trips/2024/IMG_001.jpg`. If the index has no file at that path but it is a subdirectory of a
recursive gallery, the server redirects to the URL with a trailing slash; otherwise it returns 404.
Image pages do not scan, so a new file appears after its gallery page is requested or
`zeitgeister build` is run.

There is no login yet. Anyone who can reach the server can use write actions. Ratings, flags and
filter/sort settings are saved as the `admin` user; "Make Cover" isn't tied to a user. Cross-site
requests are rejected, but this is still a development server that must not face untrusted networks.


## Media Scanning

Scanning happens on access. Requesting `/<gallery>/index.html` scans the gallery's source directory, and requesting `/<gallery>/<subdir>/index.html` scans that subdirectory (and everything under it when the gallery is `recursive`). Each supported media file found is recorded in the `media` table. Files are only ever read, never written, in a gallery root.

Media is described by three tables:

| Table | Contents |
|---|---|
| `media` | one row per file: `mid`, `gid`, `type` (`image` or `video`), relative path, MIME type, size, mtime, SHA-256, `missing` |
| `images` | image details for a `media` row of type `image`: dimensions, JSON metadata |
| `videos` | video details for a `media` row of type `video`: dimensions, duration, JSON metadata |

They relate as `galleries.id = media.gid`, and `media.mid = images.mid` when `media.type = 'image'` or `media.mid = videos.mid` when `media.type = 'video'`.

- A file is rehashed only when it is new or its size or modification time changed.
- Files that disappear are marked `missing`, not deleted, and are restored if they come back. Only files
  within the scanned directory are affected. A directory that can't be read is reported as a warning
  and its files are not marked missing.
- A file moved or renamed within a gallery is recognized by its SHA-256 hash, keeps its `mid`, and keeps
  its ratings, flags and labels, which are keyed by hash. Identical files share them.
- Editing a file's content gives it a new hash, so it starts without ratings. The old ones are kept and
  apply again if that content reappears.
- Hidden files and directories, directory symlinks, and file symlinks leading outside the gallery root
  are skipped, as are directories named `index.html`, `thumbnails.html`, `originals.html` or `slideshow.html`.
- `/<gallery>/` and `/<gallery>/<subdir>/` work as well as the `index.html` forms. Unknown galleries and
  invalid or nonexistent subdirectories return 404; a non-recursive gallery has no subdirectories.
- The page's footer shows the scan counts and any warnings.
- `zeitgeister build` runs the same scan for every gallery and prints, per gallery:

  ```
  My Pictures 1: added 3, updated 0, moved 0, restored 0, missing 0, total 3
    warning: locked: cannot read directory: Permission denied
  ```

  `total` counts the files present in the scanned directory. `build` exits non-zero, after processing
  the other galleries, if a gallery root can't be read.


## Gallery View

- The front page lists each gallery with its cover, title and `teaser`. The cover is the image chosen
  with "Make Cover", or else the first indexed image by path, so a gallery shows a placeholder until
  it has been opened or `zeitgeister build` has run.
- A gallery page shows a breadcrumb, the `body` (root page only), its subdirectories (first page only,
  for `recursive` galleries) and the directory's own files, by default sorted by filename ignoring
  case. Directories containing no media are not shown.
- Both tabs and the image page have five stars and a flag button for each file. Clicking the current
  rating clears it. With JavaScript they save in place; without it the page reloads. Flagged files
  are outlined. Files start unrated and unflagged.
- The toolbar's "Filter" button opens a dialog to filter by minimum rating, flagged status (any, only
  flagged, hide flagged) and part of the filename (ignoring case), and to sort by filename, rating or
  flagged, optionally descending. Ties are in filename order. The default shows everything by
  filename. The dialog needs JavaScript.
- Filter and sort settings are per gallery, stored in the database and apply to all its directories,
  both tabs, pagination and image-page previous/next. Subdirectory tiles are not filtered or
  re-sorted. While files are hidden the page shows "N of M shown" with a "Clear filter" button, which
  keeps the sort. An image page opened directly is shown even if the filter hides it.
- Changing a rating in place doesn't re-filter or re-sort the page until it is reloaded.
- `?page=N` selects a page when `max_per_page` is set. Values out of range show the nearest page.
- Each directory has two tabs with the same files, order and pages. **Thumbnails** (the default) is a
  grid. **Originals** lists one file per row: the full image fitted to the row (or a video
  placeholder), with its filename, MIME type, size, dimensions and modified date (UTC) on the right,
  or underneath on narrow screens. Images load lazily. Subdirectory tiles open the Thumbnails tab.
- Clicking a file on either tab opens its image page. Videos have a placeholder with a "video" badge.
- The image page shows the image or a video player, the file's type, size and dimensions, its position
  in the directory ("3 of 12"), previous and next links (no wrap-around) and a link back to the
  Thumbnails page containing it, even if you came from Originals.
- On the image page, `←` and `→` go to the previous and next file and `Esc` returns to the gallery.
  The arrow keys seek instead while a video has focus. While the Filter dialog is open these keys
  belong to it, so `Esc` only closes it.
- "Make Cover" (images only) sets the gallery's front-page thumbnail. There is one cover per gallery;
  subgallery tiles use their first image. The choice is stored by content hash, so it survives renames
  and moves. If that image is gone, the first image is used.
- Gallery and image pages have a floating toolbar with "Top", "Bottom" and "Filter" (plus "Previous"
  and "Next" on the image page). It appears when scrolling down and hides when scrolling up, stays
  visible on pages too short to scroll, and needs JavaScript.
- `teaser` and `body` are Markdown (CommonMark); raw HTML is escaped.
- Only indexed files inside a gallery root are served. Originals support range requests and are
  revalidated by the browser.
- Thumbnails are WebP, made on first request in `<data_dir>/thumbnails/` and named by content hash and
  size. They keep the aspect ratio, are never upscaled, follow EXIF orientation and use the first frame
  of animations. Damaged or excessively large images get no thumbnail (a warning is logged).
  Old thumbnail files are not yet cleaned up.


## Theming and Styling

This should support a simple theming system that allows for easy customization of the gallery's appearance.  Theming should be applied to the entire gallery, including the front page, gallery view, subgallery view, and image view.  Theming should be applied via CSS and should support both light and dark modes.  

This should come shipped with a default theme, but should also allow for easy customization by the user.  The user should be able to create their own themes and apply them to the gallery.  The user should also be able to switch between themes at runtime.


## Static page generation and caching

Implemented per `.github/prompts/07-static-site.md`: `zeitgeister build --static [--output DIR] [--media copy|link|skip] [--no-slideshow] [--clean] [--gallery NAME]` exports a self-contained site with no rating, flag or filter UI, rendered from user 1's sticky filter, sort and flags. It rebuilds automatically after changes, and a per-gallery lock button freezes the filter, sort, flag and cover controls and the rendering (star rating stays available). Pages use relative links for offline browsing; this is not live-server caching. Open `<data_dir>/site/index.html` (config `static.output_dir`, `static.media`, `static.rebuild_delay_seconds`). Only Vegas is bundled for the offline slideshow, downloaded once from the CDN into `<data_dir>/vendor/`. Endpoints: `POST /_lock/<gallery>` (`locked=1|0`) and `GET /_static/<gallery>`; automatic rebuilds start once a site has been built. The original notes follow.

Each time a gallery or image is requested, the rendered HTML should be saved locally to a cache output directory.  This allows for faster subsequent requests to the same gallery or image, as the cached HTML can be served directly without having to re-render the page.  The cache should be invalidated when the gallery is updated (e.g., when new images are added or existing images are removed).  The cache should also be invalidated when the user changes the theme or styling of the gallery.

The directory structure should mirror the gallery structure, so that each gallery and subgallery has its own cache directory.  The cache should be stored in a separate directory from the gallery root, so that it does not interfere with the user's images.  When generating an index.html, make sure links are relative to the current directory, so that the gallery can be served from any location without breaking links.  Don't forget other static assets from the theme such as css, js, and images should also be copied to the cache directory so that they can be served from the same location as the index.html.


## Gallery Navigation

Front page should have a gallery selection view with a thumbnail and gallery name for each gallery.  Clicking on a gallery should take the user to the gallery view for that gallery.  The gallery view should have a breadcrumb navigation bar that shows the current gallery and any parent galleries.  Clicking on a parent gallery should take the user to that gallery's view.  The breadcrumb navigation bar should also have a link to the front page.

Each gallery configuration item should include a machine-readable and url friendly `name` field along with a human-readable `display_name` field.  The `name` field should be used for the URL path and the `display_name` field should be used for the gallery name displayed in the UI.  The `name` field should be unique across all galleries and should be validated to ensure it is a valid URL path segment.  The `display_name` field should be unique across all galleries and should be validated to ensure it is a valid display name.  Additionally, there should be a `body` and `teaser` field for each gallery that can be used to provide additional information about the gallery.  The `body` field should be used for the main content of the gallery and the `teaser` field should be used for a short description of the gallery that can be displayed on the front page.  Each of these fields should accept Markdown content and should be rendered as HTML in the gallery view.  The `body` field should be displayed below the gallery name and the `teaser` field should be displayed below the gallery thumbnail on the front page.

Additional Gallery configuration items include a `max_per_page` which defaults to 0 (unlimited).  When there are more media items than `max_per_page`, the gallery view should display pagination controls to allow the user to navigate between pages of media items.  The pagination controls should be displayed below the media items and should include links to the previous and next pages, as well as links to specific pages.  The pagination controls should also display the current page number and the total number of pages.

A gallery view page should have a floating navigation toolbar that allows user to quickly jump to 'top' and 'bottom' of page, as well as a 'slideshow' button to start the slideshow from the current image.  The toolbar should be visible when the user scrolls down the page and should hide when the user scrolls up.  The toolbar should also have a 'filter' button that opens a modal dialog with filter controls for rating, flagged status, and filename.  The filter controls should be applied to the gallery view and should be sticky across sessions.

Each image should be displayed full size with css setting a `max-width: 100%`, with the `default` theme displaying gallery images in a vertically stacked fashion.  Future Gallery options may include using Lightbox or other javascript libraries to display images in a modal dialog with next/previous controls.  The image view should also have a floating navigation toolbar that allows user to quickly jump to 'top' and 'bottom' of page, as well as a 'slideshow' button to start the slideshow from the current image.  The toolbar should be visible when the user scrolls down the page and should hide when the user scrolls up.  The toolbar should also have a 'filter' button that opens a modal dialog with filter controls for rating, flagged status, and filename.  The filter controls should be applied to the image view and should be sticky across sessions.


## Thumbnail Generation

Thumbnails should be generated for each image in the gallery to provide a faster and more efficient browsing experience.  The thumbnails should be stored in a separate directory from the original images and should be named using a consistent naming convention that includes a hash of the original image's contents.  This ensures that if the image is renamed or moved, the thumbnail can still be correctly associated with the image.  The thumbnail generation process should maintain the aspect ratio of the original image and should resize the image to fit within a maximum width and height specified in the configuration.  The generated thumbnails should be cached to avoid regenerating them on subsequent requests.

An image should be selectable as a "Make Cover" image for the gallery, which will be used as the thumbnail for the gallery on the front page.  The "Make Cover" option should be available in the image view and should update the gallery's `cover_image` field in the database.  The cover image should be displayed as the gallery thumbnail on the front page and should be used as the default image when viewing the gallery.  If no cover image is selected, the first image in the gallery should be used as the default cover image.

Theme-level settings should be available to specify the minimum and maximum dimensions for the generated thumbnails.  The thumbnail generation process should ensure that the generated thumbnails are within these specified dimensions while maintaining the aspect ratio of the original image.  The generated thumbnails should be stored in a separate directory from the original images and should be named using a consistent naming convention that includes a hash of the original image's contents.  This ensures that if the image is renamed or moved, the thumbnail can still be correctly associated with the image.


## Source Directory Structure

```
src/zeitgeister/
  cli.py          Click commands
  config.py       YAML loading and validation
  models.py       shared models (Gallery, scan records)
  media/          media type registry
  scanning/       filesystem scanner and scan service
  storage/        storage interface, SQLite backend, ORM schema, migrations/
  thumbnails/     thumbnail generation and cache
  web/            Flask app, media, image and mark routes, page listing, navigation, auth,
                  access-log handler, templates/, static/ (css/, js/)
tests/            pytest suite
charts/zeitgeister/  Helm chart
run/              Skaffold Helm values
Dockerfile
Jenkinsfile
skaffold.yaml
```

## Configuration

YAML config defines the image roots, web server, database and slideshow settings. `config.yaml` example:

```yaml
name: 'My Galleries'
webserver:
  host: localhost
  port: 8080
database_url: sqlite:///./data/db/zeitgeister.db
data_dir: ./data
galleries:
  - name: 'my-pictures-1'
    display_name: 'My Pictures 1'
    path: '/home/user/Pictures/foo'
    recursive: false
    default: true
    teaser: 'Short **Markdown** blurb for the front page.'
    body: 'Longer Markdown shown at the top of the gallery.'
    max_per_page: 60
  - name: 'my-pictures-2'
    display_name: 'My Pictures 2'
    path: '/home/user/Pictures/bar'
    recursive: true
    slideshow:  # overrides the global values below for this gallery only
      seconds_per_slide: 8
slideshow:
  seconds_per_slide: 5
  pan_speed: 1.0
  max_zoom: 1.25
  transition_seconds: 1.0
  shuffle: false
  include_videos: true
  loop: true
thumbnails:
  max_width: 320
  max_height: 320
  quality: 80
```

- Everything is optional, and a missing or empty file gives the defaults: `name` is `My Galleries`,
  `webserver` is `localhost:8080`, `galleries` is empty, and `slideshow` and `thumbnails` are as
  above. Unknown keys are rejected.
- The `ZEITGEISTER_HOST` environment variable changes the default `webserver.host`. The Docker image
  sets it to `0.0.0.0`.
- `data_dir` holds generated files and defaults to `/data`. Set it when running outside a container.
- `thumbnails` sets the maximum size in pixels and the WebP quality (1–100). These settings will move
  into the theme once themes exist.
- `database_url` must be a SQLite file URL and defaults to `sqlite:////data/zeitgeister.db`
  (four slashes for an absolute path, three for a relative one). Set it when running outside a container.
- The older `sqlite.type` / `sqlite.data_dir` keys were removed. Replace them with `database_url`.
- `webserver.port` is 1–65535 and slideshow values must be positive (`seconds_per_slide` is a whole number), `max_zoom` is at least 1 and `transition_seconds` is less than `seconds_per_slide`. A gallery's `slideshow` takes any of these keys and is checked together with the global values.
- `display_name` is optional and shown as the gallery title; it defaults to `name` and must be unique.
- Each gallery needs a unique `name` and a `path` that is an existing directory;
  `recursive` and `default` default to `false`. At most one gallery can be the default.
  The name is the URL path segment: letters, digits, `-` and `_`, starting with a letter or digit.
  `static`, `livez`, `readyz`, `healthz` and `prometheus` are reserved.
- `teaser` and `body` are optional Markdown. `max_per_page` defaults to 0 (unlimited).
- Neither the database file nor `data_dir` may be inside a gallery root.
- Relative paths resolve against the current working directory, and `~` is not expanded.
- The default file is `./config.yaml`. To use another, put `--config` before the command:
  `zeitgeister --config other.yaml run`.

## Database

SQLite, accessed through SQLAlchemy. `run` and `build` apply pending migrations and then sync the
`galleries` table with the config. A gallery removed from the config is marked inactive, not deleted.

| Table | Contents |
|---|---|
| `users` | `0` = `anonymous`, `1` = `admin` (the default user) |
| `galleries` | one row per configured gallery |
| `media` | every media file: gallery, owner, type, relative path, MIME type, size, mtime, SHA-256, `missing` |
| `images`, `videos` | type-specific details for a `media` row: dimensions, duration (videos), JSON metadata |
| `labels`, `image_labels` | labels and their assignment to content hashes |
| `image_ratings` | per user and content hash: rating (0–5) and flag, for images and videos; no row means unrated and unflagged |
| `view_settings` | per user and gallery: filter and sort choices |
| `migrations` | journal of every migration applied or reverted |

Labels, ratings and flags are keyed by SHA-256, so they survive a file being moved or renamed.
Identical files share them. Their `media_id` points at a current `media` row with that content and
is cleared if there is none.

Migration `0002` adds `media` and `videos`, rebuilds `images` around `mid`, and renames `image_id` to
`media_id`. Existing image rows keep their ids and are rehashed by the next scan (reported as
`updated`). Rolling it back deletes all video rows.

Migration `0003` adds `galleries.cover_sha256`, the content hash of the chosen cover image. Rolling it
back forgets the chosen covers.

Migration `0004` adds `view_settings`. Rolling it back forgets the saved filter and sort choices.

Migrations use Alembic and each one runs in a transaction. The schema `user_version` starts at 1
and rises by one per migration (a rollback lowers it). It is recorded in each `migrations` row and
mirrored in SQLite's `PRAGMA user_version`. On startup, pending migrations are applied in order.
A failed migration is logged and rolled back, and the application exits; earlier migrations remain.
It also refuses to start on a database newer than it supports.

```sh
zeitgeister db upgrade      # apply pending migrations
zeitgeister db history      # show the journal
zeitgeister db rollback     # revert one step (asks first; can delete data)
```

`run` and `build` upgrade again, so after a rollback, switch to the older application version before
running them. To change the schema, edit `storage/schema.py` and add the next numbered revision
(`0005`, `0006`, …; the number is the `user_version`) in
`storage/migrations/versions/`; a test checks that the two match.

## Development

Requires Python 3.15 or newer.

`flask`, `click`, `pillow` and `pyyaml` are pinned with `~=` in `pyproject.toml`, which allows newer
minor releases but not a new major version.

```sh
pyenv install -s 3.15.3
PYENV_VERSION=3.15.3 pyenv exec python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest
ruff check . && ruff format --check .
zeitgeister run   # needs a config.yaml (see "Configuration") to set database_url and data_dir
```

### Git hooks

Enable the hooks in `.githooks/` once per clone:

```sh
git config core.hooksPath .githooks
```

- `pre-commit` sets `version` in `pyproject.toml` and `version` and `appVersion` in the chart's
  `Chart.yaml` to `<latest>+<hash>.dirty`, and stages the change. `<latest>` is the highest `vX.Y.Z`
  tag reachable from `HEAD`, without the `v` (`0.1.0` if there is none). `<hash>` is the parent
  commit's, because the new commit has no hash yet. So a commit tagged `v1.2.3` still contains the
  previous release's number.
- `commit-msg` requires [Conventional Commits](https://www.conventionalcommits.org/) messages:

  ```
  <type>(<optional scope>): <description>

  [optional body]

  [optional footer(s)]
  ```

  `<type>` is `feat`, `fix`, `docs`, `style`, `refactor`, `test` or `chore`. Add `!` before the
  colon for a breaking change. Git's own merge, revert, fixup and squash messages are accepted.
- `reference-transaction` refuses to create tags such as `1.2.3`, including ones fetched from a
  remote. Use `v1.2.3`. It can't stop tags created on GitHub or in clones without the hooks.

The chart turns `+` into `_` for its default image tag and version label. No published image has
that tag, so set `image.tag` when installing the chart without Skaffold.

### Automatic activation (optional)

Install [direnv](https://direnv.net/), hook it into your shell, and add these lines to `.env`:

```sh
PYENV_VERSION=3.15.3
VIRTUAL_ENV="${PWD}/.venv"
PATH="${PWD}/.venv/bin:${PATH}"
```

Then create the loader and approve it:

```sh
echo dotenv > .envrc
direnv allow
```

`.env` and `.envrc` are git-ignored. Never commit credentials.

## Web Assets

Jinja templates live in `src/zeitgeister/web/templates/` and static files in
`src/zeitgeister/web/static/`. Both are installed with the package.
Generated files such as thumbnails belong under `data_dir`, never in an image root.

## Health Endpoints

`/livez`, `/readyz` and `/healthz` return 200 while the server is running.
`zeitgeister run` leaves requests to all three out of the access log.
`/readyz` does not yet check storage or galleries.

## Docker

```sh
docker build -t zeitgeister .
docker run --rm -p 127.0.0.1:8080:8080 \
  -v "$PWD/config.yaml:/etc/zeitgeister/config.yaml:ro" \
  -v "$HOME/Pictures:/galleries/pictures:ro" \
  -v zeitgeister-data:/data \
  zeitgeister
```

The image is a two-stage Alpine build with the app installed in `/app`. It ships without a config
file, so the built-in defaults apply, and its healthcheck calls `/healthz`.

In the mounted `config.yaml`, leave `webserver`, `database_url` and `data_dir` at their defaults,
and use container paths such as `/galleries/pictures`.
Without a mounted config, the image serves no galleries.

The container runs as UID 10001, which needs read access to galleries and write access to `/data`.
Replace `run` with `build` by appending it to the `docker run` command.
The server is currently Flask's development server; do not expose it to untrusted networks.

## Kubernetes with Skaffold

Before running `skaffold dev`:

1. In `run/values-dev.yaml`, set your galleries under `config:` and set the `galleries` volume's
   `hostPath.path` to a directory on your machine. Gallery paths must be under `/galleries`. The
   committed values are specific to one machine. `run/values-local.yaml` does the same for the
   `local` profile, which replaces `values-dev.yaml`: run `skaffold dev -p local` to redeploy when
   you edit it. Plain `skaffold dev` ignores it. The file is git-ignored, so create it (for example
   by copying `values-dev.yaml`) before using the profile.
2. Create the data directory: `mkdir -p data`.

The chart renders the `config` value into a ConfigMap mounted at `/etc/zeitgeister/config.yaml`,
replacing the built-in defaults. Settings you omit come from the chart's `values.yaml`, and changing
them restarts the pod. The root `config.yaml` is only used when running outside Kubernetes. Set
`config: null` to skip the ConfigMap and mount your own file.

```sh
skaffold dev            # or: skaffold dev -p local
```

With `-p local`, the app is forwarded to <http://localhost:8080>. The `dev` profile activates automatically and
builds the image without pushing it, so the cluster must be able to use local images
(for example, Rancher Desktop with the moby engine).

Skaffold also reads `SKAFFOLD_KUBECONFIG`, `SKAFFOLD_KUBE_CONTEXT` and `SKAFFOLD_NAMESPACE`,
which can be set in `.env`.

To deploy once without watching, for example as a final check, use `skaffold run -p dev`, and remove
the deployment with `skaffold delete`. Without `-p dev` the image may be pushed to the registry.

The chart probes `/livez` and `/readyz`, and its service listens on port 80. The deployment template
forms the container port by appending `80` to `service.port` (giving 8080), so changing
`service.port` also changes the container port.

## CI

`Jenkinsfile` builds a multi-architecture image and publishes it to Docker Hub as
`bitswarm/zeitgeister`. The tag comes from the `IMAGE_TAG` parameter, then the Git tag,
then `latest`. It relies on the `cloudbees-shared-lib` Jenkins library.

GitHub Actions runs on pushed `vX.Y.Z` tags: `release.yaml` creates a GitHub release, and
`semver.yaml` points `vX.Y` and `vX` at the highest release in each series. Those two tags move, so
run `git fetch --tags --force` to update local copies.
