# Architecture

## Application Architecture

- Simple, fast, and lightweight image gallery maker for your local images.
- Built in Python 3.15 with best in-class libraries for web serving and image processing.
- Use Github Copilot and Claude Sonnet to assist with code generation and documentation.
- Maintain project documentation in Markdown format within `README.md` and `docs/`.
- No database server required, just a simple SQLite file to store metadata.  External database support is planned for future releases.
- can run as a `zeitgeister` command line tool or as a web server with a simple web interface.
    - `zeitgeister run` starts the web server and serves the galleries on the configured host and port.
    - `zeitgeister build` generates the SQLite database with metadata by running the same scan as a gallery page request for every gallery. With `--static` it also renders the static site (see [Static export](USAGE.md#static-export)).
    - `zeitgeister db upgrade|history|rollback` manages the database schema.
- Application source should be designed in a pluggable fashion to permit easy addition of new features and functionality in the future.


## Primary Application Endpoints

- `/index.html` - front page with gallery selection by thumbnail and gallery name
- `/<gallery>/index.html` - gallery view with filter/sort controls, thumbnails, and rating/flag controls.  Requesting it scans the gallery's source directory.
- `/<gallery>/<subdir>/index.html` - subgallery view.  each directory within gallery root becomes a subgallery, and requesting it scans that directory.  Subgalleries inherit the gallery's filter/sort settings and rating/flag controls. 
- `/<gallery>/thumbnails.html`, `/<gallery>/<subdir>/thumbnails.html` - the Thumbnails tab, identical to `index.html` and the trailing-slash URL
- `/<gallery>/originals.html`, `/<gallery>/<subdir>/originals.html` - the Originals tab.  All of these URLs scan the directory, so `index.html`, `thumbnails.html` and `originals.html` can't be subdirectory names (nor can `slideshow.html`): such directories are skipped with a warning.
- `/<gallery>/<image>` - view of one image or video, with rating/flag controls and a Slideshow button
- `/<gallery>/<subdir>/<image>` - the same for a file in a subdirectory
- `/<gallery>/slideshow.html`, `/<gallery>/<subdir>/slideshow.html` - the full-screen slideshow. Optional `start=<path>`, `shuffle=0|1` and `seed=<n>`. From a gallery's Slideshow button it opens in a full-viewport overlay (an iframe that is removed on exit, so the gallery keeps its scroll position; the Originals view starts at the most visible image). Like the other page names, `slideshow.html` can't be a file or subdirectory name.
- `GET /_playlist/<gallery>?dir=<subdir>` - the slideshow's JSON playlist, with the same optional parameters
- `POST /_cover/<gallery>/<path>` - make an image the cover of its directory
- `POST /_rate/<gallery>/<path>` - set a file's rating (`rating` is 0–5; 0 clears it)
- `POST /_flag/<gallery>/<path>` - flag or unflag a file (`flagged` is `1` or `0`)
- `POST /_hide/<gallery>/<path>` - hide or show a file for everyone (`hidden` is `1` or `0`)
- `POST /_view/<gallery>` - save the gallery's filter and sort: `min_rating` (0–5), `flagged`
  (`any`, `only`, `hide`), `name_contains`, `sort` (`name`, `rating`, `flagged`, `added`, `modified`), `descending`
  (`1` or `0`). `action=reset` restores the defaults. Omitted fields take their defaults.
- `POST /_lock/<gallery>` (`locked=1|0`) - lock or unlock a gallery's static rendering
- `GET /_static/<gallery>` - static rendering state of a gallery
- `GET /_site/<path>` - the last rendered static site (directories serve `index.html`); a locked gallery's toolbar links to it as "view rendered"
- `POST /_look/<gallery>` - JSON `{"look": {...}}` saves the gallery's theme and colour filter (validated; `null` clears it). Stored in `galleries.look` and embedded in the gallery's pages
- `POST /_delete/<gallery>/<file>` - unlinks the file under the gallery root (resolved, must stay inside it), then rescans every gallery containing it; `404` if unknown, `409` while locked
- `POST /_reindex/<gallery>` - rescans the whole gallery directory and refreshes covers and counts (the toolbar's reload button); `409` while the gallery is locked
- `GET /_themes/<name>.css` - a user theme from `<data_dir>/themes/<name>.css` (names are `[A-Za-z0-9_-]+`; nothing outside that folder is served)
- `/metrics` - Prometheus metrics, served on a separate port (default 9113, not the web port) only when `zeitgeister run --metrics-exposed` is given; see [Metrics](USAGE.md#metrics). The path is `--metrics-path`. Other paths on that port return 404
- `/livez` - returns 200 while the server is running
- `/readyz` - returns 200 while the server is running
- `/healthz` - returns 200 while the server is running (used by the Docker healthcheck)
- `/_media/<gallery>/<path>` - an original image or video
- `/_thumb/<sha256>.webp` - a thumbnail
- `GET /_refresh` - `{running, changed}` for the front page's background refresh (`changed` is reported once)
- `POST /_uncover/<gallery>/<file>` - replace the directory's cover with another image picked at random

The `/_rate`, `/_flag`, `/_hide` and `/_view` endpoints take form data. With `Accept: application/json` they
return the saved values as JSON; otherwise they redirect (303) to the local path in `next`, or to the
file's or gallery's page. Invalid values return 400, unknown galleries or files 404, and cross-site
requests 403.

(Note `index.html` should be an assumed default for each directory, so that the user can navigate to a gallery or subgallery by simply entering the path in the browser address bar.)

An image URL has no trailing slash and names the file's indexed relative path, such as
`/trips/2024/IMG_001.jpg`. If the index has no file at that path but it is a subdirectory of the
gallery, the server redirects to the URL with a trailing slash; otherwise it returns 404.
Image pages do not scan, so a new file appears after its gallery page is requested or
`zeitgeister build` is run.

There is no login yet. Anyone who can reach the server can use write actions. Ratings, flags and
filter/sort settings are saved as the `admin` user; "Make Cover" isn't tied to a user. Cross-site
requests are rejected, but this is still a development server that must not face untrusted networks.


## Health Endpoints

`/livez`, `/readyz` and `/healthz` return 200 while the server is running.
`zeitgeister run` leaves requests to all three out of the access log.
`/readyz` does not yet check storage or galleries.


## Media Scanning

Scanning happens on access. Requesting `/<gallery>/index.html` scans the gallery's source directory, and requesting `/<gallery>/<subdir>/index.html` scans that subdirectory and everything under it (`recursive` only decides what a page lists, not what is indexed). Each supported media file found is recorded in the `media` table. Files are only ever read, never written, in a gallery root.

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
  invalid or nonexistent subdirectories return 404; every gallery has subdirectory pages, recursive or not.
- The page's footer shows the scan counts and any warnings.
- `zeitgeister build` runs the same scan for every gallery and prints, per gallery:

  ```
  My Pictures 1: added 3, updated 0, moved 0, restored 0, missing 0, total 3
    warning: locked: cannot read directory: Permission denied
  ```

  `total` counts the files present in the scanned directory. `build` exits non-zero, after processing
  the other galleries, if a gallery root can't be read.


## Media cache

`zeitgeister.cache.MediaCache` (no Flask imports) mirrors each gallery to `<cache.dir>/<gallery>/` when
`cache.enabled` is true. `ScanService` syncs it with each scan result before hashing (copy missing files through a
temporary name, remove files whose source is gone, never prune when the source is unreadable), and
`MediaCache.resolve/lookup` gives the cached path for `/_media`, thumbnails, the refresher and the static exporter,
which fall back to the source path. `/_delete` removes the cached copy after the source file. When caching is off,
`Config.media_cache()` clears the directory.

## Database

SQLite, accessed through SQLAlchemy. `run` and `build` apply pending migrations and then sync the
`galleries` table with the config. A gallery removed from the config is marked inactive, not deleted.
See [Database commands](USAGE.md#database-commands) to manage the schema by hand.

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

Migration `0003` adds `galleries.cover_sha256`, the content hash of the chosen cover image. Migration
`0007` replaces it with `directory_covers`, keyed by absolute directory path, so galleries that show
the same directory share its cover. Rolling `0007` back keeps only each gallery's root cover.

Migration `0004` adds `view_settings`. Rolling it back forgets the saved filter and sort choices.

Migration `0008` adds `hidden_media` (content hashes hidden for everyone) and `view_settings.show_hidden`. Migration `0012` makes `hidden_media` per gallery (`gid`, `sha256`), so a file moved or copied into another gallery is visible there; existing hides carry over to every gallery holding the content. Ratings and flags stay keyed by user and content hash, so they follow a file everywhere.
Rolling it back unhides everything.

Migration `0009` adds `sections` and the `gallery_sections` association (a gallery can be in many
sections). Both are rebuilt from the config on every sync. Rolling it back drops them.

Migration `0010` lets `view_settings.sort` also be `added` or `modified` (the table is rebuilt to change its CHECK). Rolling it back turns those choices into `name`.

Migrations use Alembic and each one runs in a transaction. The schema `user_version` starts at 1
and rises by one per migration (a rollback lowers it). It is recorded in each `migrations` row and
mirrored in SQLite's `PRAGMA user_version`. On startup, pending migrations are applied in order.
A failed migration is logged and rolled back, and the application exits; earlier migrations remain.
It also refuses to start on a database newer than it supports.

To change the schema, edit `storage/schema.py` and add the next numbered revision
(`0005`, `0006`, …; the number is the `user_version`) in
`storage/migrations/versions/`; a test checks that the two match.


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
docs/             documentation
charts/zeitgeister/  Helm chart
run/              Skaffold Helm values
Dockerfile
Jenkinsfile
skaffold.yaml
```

## Web Assets

Jinja templates live in `src/zeitgeister/web/templates/` and static files in
`src/zeitgeister/web/static/`. Both are installed with the package.
Generated files such as thumbnails belong under `data_dir`, never in an image root.
