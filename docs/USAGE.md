# Usage

## Commands

- `zeitgeister run` starts the web server and serves the galleries on the configured host and port.
- `zeitgeister build` scans every gallery into the database (see [Media Scanning](ARCHITECTURE.md#media-scanning)).
- `zeitgeister db upgrade|history|rollback` manages the database schema.

Put `--config <file>` before the command to use a config file other than `./config.yaml`. `--log-level DEBUG|INFO|WARNING|ERROR|FATAL` (default `INFO`) also goes before the command.

## Metrics

`zeitgeister run --metrics-exposed [--metrics-path /metrics] [--metrics-port 9113]` serves Prometheus metrics from a
separate listener on the web server's host. The port must differ from `webserver.port`; without `--metrics-exposed`
nothing is served. Metrics: `zeitgeister_http_requests_total` (method, endpoint, status),
`zeitgeister_http_request_duration_seconds` (method, endpoint) and `zeitgeister_gallery_media_files` (gallery).

In the Helm chart, `metrics.enabled` (default `false`; `true` in `run/values-local.yaml`) adds those three arguments
to the container from `metrics.port` and `metrics.path`, opens a `metrics` container port, and creates a
`<release>-metrics` Service (`metrics.service.type`, `metrics.service.annotations`). `serviceMonitor.enabled`
(default `false`, needs `metrics.enabled` and the prometheus-operator CRDs) also creates a `ServiceMonitor` with
`serviceMonitor.namespace`, `labels` (for example `release: kube-prometheus-stack`), `annotations`, `interval`,
`scrapeTimeout`, `honorLabels`, `targetLabels`, `relabelings`, `metricRelabelings` and `sampleLimit`. `logLevel`
(default `INFO`) sets `--log-level`.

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
- `sections` groups galleries on the front page. Each has an `id` (URL-friendly), a `name`, an optional
  `weight` (default 0) and an optional `is_default`. Sections are shown by `weight`, then `name`;
  empty ones are hidden, and the headings are omitted when only one section is shown. A gallery lists
  the section ids it belongs to in `sections: [...]` (several are allowed); one without that field
  belongs to the default section. If no section has `is_default`, a built-in "Default" is added.
  Unknown section ids are rejected.
- The `ZEITGEISTER_HOST` environment variable changes the default `webserver.host`. The Docker image
  sets it to `0.0.0.0`.
- `data_dir` holds generated files and defaults to `/data`. Set it when running outside a container.
- `thumbnails` sets the maximum size in pixels and the WebP quality (1–100). Wide or tall images are
  generated with their short side at the limit (long side at most twice it), so tile crops stay sharp. These settings will move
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

Slideshow settings are described under [Slideshow Features](REQUIREMENTS.md#slideshow-features).

## Media cache

For gallery `path` directories on a slow device, `cache` keeps a local mirror of the media:

```yaml
cache:
  enabled: false   # true: mirror media into `dir` and serve from there
  dir: /data/cache # outside every gallery path and `static.output_dir`
```

With the Helm chart, set `cache.enabled` and `cache.dir` in `values.yaml` (top level, beside `config`); the chart
renders them into `config.yaml` and mounts `cache.volume` at `cache.dir` only if you set one (for example a PVC). The default `/data/cache` is on the data volume (on
the host, `./data/cache` with the local profile).

- Each scan of a gallery's source (page views, the refresh button, `zeitgeister build`) first does what
  `rsync -av --delete <path>/ <dir>/<gallery>/` would, for media files only: files missing from the cache are
  copied (modification times kept) and cached files whose source is gone are removed. A file already cached is
  never copied again, even if the source changed. An unreadable source never empties the cache.
- Original files, thumbnails, hashing and the static export read the cache first and fall back to `path`.
- "Delete from source" deletes the source file, then the cached copy.
- With `enabled: false` and a `dir` set, everything in `dir` is deleted at startup; keep `dir` dedicated to the cache.
- The cache is separate from the static export output.
- Logging (`--log-level`, Helm `logLevel`): `DEBUG` logs each file copied in and whether each requested file was
  served from the cache or the source; `INFO` logs successful cache updates and index changes; `WARNING` logs a
  cache being cleared because it is disabled; `ERROR` logs real problems such as permission or disk-space failures.

## Themes and colour filters

The lower-left toolbar also has a five-position **size slider**. On Thumbnails, position 3 is the default tile
size, position 1 is 20% smaller and position 5 is 85% larger. On Originals, position 5 (the default) is full width and position 1 shrinks
images to 50%. The choice lasts for the browser session, per gallery and view. Both bottom bars (this one and the
Top/Bottom bar) are white with black text in light themes and black with white text in dark themes.

The **Look** button in the floating lower-left toolbar opens a panel with a theme, a filter preset, and sliders for
grayscale, sepia, warmth (white balance), brightness, contrast, saturation, hue and invert, plus a colour
overlay (tone, blend mode, strength). Everything runs in the browser with CSS and SVG filters; images are
never processed by the server. Media is filtered, the toolbars are not. Changes preview live. **Save** keeps
them: by default for the browser session only (they expire when it ends); with "Set permanently for this
gallery" ticked they are stored in the database for that gallery and used on all its pages, for everyone.
A session choice wins over the gallery's permanent one. Saving the unchanged defaults permanently clears the
gallery's stored look. **Reset** puts every setting (theme included) back to its default and saves it the same way, honouring the
"Set permanently" checkbox, then closes the panel.

Shipped themes are `light` and `dark`; by default the page follows the system setting. To add a theme, put
a CSS file at `<data_dir>/themes/<name>.css` that overrides the custom properties under `:root[data-theme]`
(`--page-bg`, `--page-fg`, `--link`, `--panel-bg`, `--bar-bg`, `--bar-fg`, `--star-on`, `--font-title`,
`--font-body`, `--tile`, `--page-max`), for example:

```css
:root[data-theme] { --page-bg: #fff4e0; --page-fg: #3a2a10; --link: #b34700; }
```

User themes are live-server only; the static export carries the shipped themes. The Look panel is on
gallery pages of the live server.

## Static export

Implemented per `.github/prompts/07-static-site.md`: `zeitgeister build --static [--output DIR] [--media copy|link|skip] [--no-slideshow] [--clean] [--gallery NAME]` exports a self-contained site with no rating, flag or filter UI, rendered from user 1's sticky filter, sort and flags. It rebuilds automatically after changes, and a per-gallery lock button freezes the filter, sort, flag and cover controls and the rendering (star rating stays available). Pages use relative links for offline browsing; this is not live-server caching. Open `<data_dir>/site/index.html` (config `static.output_dir`, `static.media`, `static.rebuild_delay_seconds`). Only Vegas is bundled for the offline slideshow, downloaded once from the CDN into `<data_dir>/vendor/`. Endpoints: `POST /_lock/<gallery>` (`locked=1|0`) and `GET /_static/<gallery>`; automatic rebuilds start once a site has been built.

## Database commands

```sh
zeitgeister db upgrade      # apply pending migrations
zeitgeister db history      # show the journal
zeitgeister db rollback     # revert one step (asks first; can delete data)
```

`run` and `build` upgrade again, so after a rollback, switch to the older application version before
running them.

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

## Keyboard shortcuts

On the Originals view the shortcuts act on the image nearest the middle of the window: `0`-`5` set the star rating (`0` clears it), `F` flags or unflags,
`H` hides or shows (hiding offers the usual Undo), `Q` scrolls smoothly to the previous image and `A` to the next, centring it.

On the Thumbnails view `0`-`5`, `F` and `H` act on the thumbnail under the pointer, and `Q` / `A` page up / down.

They are ignored while the slideshow is open, or when a form control has focus. The lightbox accepts only `0`-`5` and `F` (no hiding) for the image shown; the new rating and a flag icon appear briefly at its top right.
