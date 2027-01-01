# Zeitgeister Image Gallery Maker

A simple, fast, and lightweight image gallery maker for your local images.  Built in Python 3 with best in-class libraries for web serving and image processing.  Use Github Copilot and Claude Sonnet to assist with code generation and documentation.  Maintain project documentation in Markdown format within this README.md file.


## Current Status

The project is at the scaffold stage. The feature sections below are requirements, not all implemented.

- **Working:** config loading and validation, the `run` and `build` commands, a placeholder home page,
  health endpoints, Docker image, Helm chart and Skaffold config.
- **`build` today:** creates an empty `zeitgeister.db` in `data_dir` and lists the configured galleries.
- **Not yet implemented:** media scanning, gallery views, ratings, flags, filtering, sorting and the slideshow.

Next steps are written as Copilot prompts in `.github/prompts/`:
`00-bootstrap.md` (done, except IntelliJ setup), `01-datamodel.md` and `02-media-scanning.md` (not yet run).

## Application Architecture

- Simple, fast, and lightweight image gallery maker for your local images.
- Built in Python 3.15 with best in-class libraries for web serving and image processing.
- Use Github Copilot and Claude Sonnet to assist with code generation and documentation.
- Maintain project documentation in Markdown format within this README.md file.
- No database required, just a simple SQLite file to store metadata.  External database support is planned for future releases.
- can run as a `zeitgeister` command line tool or as a web server with a simple web interface.
    - `zeitgeister run` starts the web server and serves the galleries on the configured host and port.
    - `zeitgeister build` builds static galleries and generates the SQLite database with metadata.
    - ... etc?? 
- Application source should be designed in a pluggable fashion to permit easy addition of new features and functionality in the future.


## Gallery Features

- Supports multiple image roots (galleries) with recursive scanning.
- Image galleries are automatically generated and updated when new images are added to the image roots.
- Supports multiple image formats including JPEG, PNG, GIF, and WebP in addition to .mp4 and .webm video formats.
- When viewing a gallery:
    - Each image should be able to be given a 0-5 star rating in addition to a Flag/Unflag option for moderation purposes.  Ratings and flags are stored in the SQLite database.
    - There should be a Filter and Sort control widgets to allow the user to filter and sort the images in the gallery based on rating, flagged status, and filename.
    - Changes made here should be sticky and retained between sessions.


## Slideshow Features

- For a current Image Gallery, produce a "Ken Burns" style slideshow with configuration options:
    - Seconds per slide
    - Panning speed
- When Slideshow Mode activated, the slideshow will begin with the current image within the viewframe and will also apply the current Filter and Sort settings to the slideshow.
- Keyboard arrows can be used to navigate the slideshow forward and backward, and the slideshow will loop back to the beginning when it reaches the end of the gallery.
- Slideshow mode should be 'full screen' and should hide all other UI elements


## Directory Structure

```
src/zeitgeister/
  cli.py          Click commands
  config.py       YAML loading and validation
  media/          supported media extensions
  storage/        storage interface and SQLite backend
  web/            Flask app, access-log handler, templates/, static/
tests/            pytest suite
charts/zeitgeister/  Helm chart
run/              container default config and Skaffold Helm values
Dockerfile
Jenkinsfile
skaffold.yaml
config.example.yaml
```

## Configuration

YAML config defines multiple image roots (name + path), host, port, data dir, slideshow seconds. `config.yaml` example:

```yaml
name: 'My Galleries'
webserver:
  host: localhost
  port: 8080
sqlite:
  type: sqlite
  data_dir: ./data
galleries:
  - name: 'My Pictures 1'
    path: '/home/user/Pictures/foo'
    recursive: false
    default: true
  - name: 'My Pictures 2'
    path: '/home/user/Pictures/bar'
    recursive: true
slideshow:            # optional
  seconds_per_slide: 5
  pan_speed: 1.0
```

- `name`, `webserver`, `sqlite` and `galleries` are required; `galleries` may be an empty list.
- `webserver.port` is 1–65535, `sqlite.type` must be `sqlite`, and slideshow values must be positive
  (`seconds_per_slide` is a whole number).
- Each gallery needs `name` and `path`; `recursive` and `default` default to `false`.
- Relative paths resolve against the current working directory, and `~` is not expanded.
- The default file is `./config.yaml`. To use another, put `--config` before the command:
  `zeitgeister --config other.yaml run`.

## Development

Requires Python 3.15 or newer.

```sh
pyenv install -s 3.15.3
PYENV_VERSION=3.15.3 pyenv exec python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest
ruff check . && ruff format --check .
cp -n config.example.yaml config.yaml   # then edit the gallery paths
zeitgeister run
```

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
Generated files such as thumbnails belong in `data_dir`.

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

The image is a two-stage Alpine build with the app installed in `/app`. Its default config is
`run/config.yaml`, and its healthcheck calls `/healthz`.

In the mounted `config.yaml`, set `webserver.host: 0.0.0.0`, `webserver.port: 8080`,
`sqlite.data_dir: /data`, and use container paths such as `/galleries/pictures`.
Without a mounted config, the image serves no galleries.

The container runs as UID 10001, which needs read access to galleries and write access to `/data`.
Replace `run` with `build` by appending it to the `docker run` command.
The server is currently Flask's development server; do not expose it to untrusted networks.

## Kubernetes with Skaffold

Before running `skaffold dev`:

1. Create `config.yaml` in the project root using the container settings above. It replaces the
   image's default config, and gallery paths must be under `/galleries`.
2. Create the data directory: `mkdir -p data`.
3. In `run/values.yaml`, set the `galleries` volume's `hostPath.path` to a directory on your machine.
   The committed value is specific to one machine.

```sh
skaffold dev
```

The app is forwarded to <http://localhost:8080>. The `dev` profile activates automatically and
builds the image without pushing it, so the cluster must be able to use local images
(for example, Rancher Desktop with the moby engine).

Skaffold also reads `SKAFFOLD_KUBECONFIG`, `SKAFFOLD_KUBE_CONTEXT` and `SKAFFOLD_NAMESPACE`,
which can be set in `.env`.

The chart probes `/livez` and `/readyz`, and its service listens on port 80. The deployment template
forms the container port by appending `80` to `service.port` (giving 8080), so changing
`service.port` also changes the container port.

## CI

`Jenkinsfile` builds a multi-architecture image and publishes it to Docker Hub as
`bitswarm/zeitgeister`. The tag comes from the `IMAGE_TAG` parameter, then the Git tag,
then `latest`. It relies on the `cloudbees-shared-lib` Jenkins library.
