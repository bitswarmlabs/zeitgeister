# Zeitgeister Image Gallery Maker

A simple, fast, and lightweight image gallery maker for your local images.  Built in Python 3 with best in-class libraries for web serving and image processing.  Use Github Copilot and Claude Sonnet to assist with code generation and documentation.  Maintain project documentation in Markdown format within this README.md file and the `docs/` directory.

## Documentation

| Document | Contents |
|---|---|
| [Requirements](docs/REQUIREMENTS.md) | features and behavior, open questions |
| [Architecture](docs/ARCHITECTURE.md) | design, endpoints, media scanning, database, source layout |
| [Usage](docs/USAGE.md) | commands, configuration, static export, Docker, Kubernetes |
| [Theming](docs/THEMING.md) | the theme engine, asset locations, creating and using themes |
| [Development](docs/DEVELOPMENT.md) | setup, tests, Git hooks, CI |

## Quick start

Requires Python 3.15 or newer.

```sh
python -m venv .venv
source .venv/bin/activate
pip install -e .
zeitgeister run   # needs a config.yaml to set database_url and data_dir
```

See [Configuration](docs/USAGE.md#configuration) for a `config.yaml` example.

### Or: Kubernetes with Skaffold

Needs a local Kubernetes cluster that can use locally built images (for example Rancher Desktop with the moby engine), plus [Skaffold](https://skaffold.dev).

```sh
mkdir -p data
cp run/values-dev.yaml run/values-local.yaml   # git-ignored; edit galleries and the hostPath
set -a && source .env && set +a                # optional: SKAFFOLD_KUBE_CONTEXT, SKAFFOLD_NAMESPACE, ...
skaffold dev -p local                          # builds, deploys, watches and redeploys on changes
```

In `run/values-local.yaml`, list your galleries under `config:` (paths must be under `/galleries`) and point the
`galleries` volume's `hostPath.path` at a directory of media on your machine. Then open <http://localhost:8080>.
See [Kubernetes with Skaffold](docs/USAGE.md#kubernetes-with-skaffold) for details.

## Status

The documentation describes the target application. Not all of it exists yet.

| Area | State |
|---|---|
| Config, database, migrations, health endpoints, Docker, Skaffold | done |
| Media scanning, `display_name` | done |
| Front-page gallery selection, gallery and subgallery views, thumbnails, serving original files | done |
| Thumbnails and Originals tabs | done |
| Media cache for slow sources (`cache.enabled`) | done |
| Breadcrumbs, pagination, `teaser`, `body`, `max_per_page` | done |
| Image and video view, "Make Cover", floating toolbar (top, bottom, previous, next) | done |
| Lightbox (keyboard rating and flag, video controls, delete in place), custom video player bar | done (not yet checked in a browser) |
| Keyboard shortcuts on Thumbnails and Originals, hide with Undo, delete from source | done (not yet checked in a browser) |
| Covers per directory, per-gallery Look saved on the server, jump bar with home/up | done |
| Video poster frames (`07-video-posters`) | not started |
| Ratings, flags, filtering and sorting | done |
| Slideshow (Ken Burns, floating controls, per-gallery settings) | done |
| Static rendering for offline browsing (`07-static-site`) | done (not yet checked in a browser) |
| Prometheus metrics | done |
| Themes and viewport colour filters (`08-theming`), browser-side, kept in `localStorage` | done (not yet checked in a browser) |
| User preferences stored on the server (`09-user-preferences`) | not started |
| Production WSGI server, Waitress (`11-waitress`) | prompt written, not started |

Suggested next steps: `11-waitress` (the `zeitgeister run` development-server warning), then `07-video-posters`
(poster frames and durations).

## Roadmap

Planned, not started:

- **Authentication and authorization:** user accounts with sign-in, roles-based access control (for example
  admin, editor, viewer, possibly per gallery), and an administrative interface for managing users, roles and
  galleries. Today there are no logins: everyone is the same single user, and the write actions (ratings, flags,
  hide, covers, delete from source, permanent looks) are open to anyone who can reach the server.
- **Gallery administration UI:** add, edit, reorder and remove galleries (name, display name, path, recursive,
  teaser, body, per-gallery slideshow settings and so on) from the web interface, so galleries no longer have to
  be hard-coded in `config.yaml`. Galleries would be stored in the database; `config.yaml` entries would seed
  it or remain as a fallback. It fits with the admin interface above.
- **Static site publishing to Amazon S3:** upload the rendered static site and keep an S3 bucket in sync with it
  (new and changed files uploaded, removed ones deleted), for example as a step after a static rebuild.
- **Server-side user preferences** (`09-user-preferences`), which this builds on.
- **Video poster frames and durations** (`07-video-posters`).
- **Production WSGI server** (`11-waitress`): replace Flask's development server, with a request log and a
  thread-safety review.
- **Slideshow overlay reload:** ratings and flags changed in the slideshow overlay are not shown in the gallery
  underneath until it is reloaded.
- **Global default theme** setting, beside the per-gallery Look.
- **Cache follow-ups:** show cache sync counts in the refresh UI, optionally re-copy changed source files (size
  or mtime), and Prometheus counters for the cache.
- **Browser check** of the recent UI work (lightbox, video controls, keyboard shortcuts, static export), which
  has only been covered by tests and by the parts you have tried by hand.

Known gaps in what exists:

- CI builds and publishes the image without running tests or lint.
- Stored dimensions ignore EXIF orientation, so the image view and Originals tab can show width and
  height swapped for rotated photos, and the layout can shift as they load on the Originals tab.


## Copyright

Copyright 2027 by Reuben Avery.  All rights reserved.  Licensed under the MIT license (see LICENSE.txt).
