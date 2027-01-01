# Zeitgeister Image Gallery Maker

A simple, fast, and lightweight image gallery maker for your local images.  Built in Python 3 with best in-class libraries for web serving and image processing.  Use Github Copilot and Claude Sonnet to assist with code generation and documentation.  Maintain project documentation in Markdown format within this README.md file.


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

src/
test/
chart/
Dockerfile
skaffold.yaml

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
```

## Development

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest
ruff check . && ruff format --check .
zeitgeister run
```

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

In the mounted `config.yaml`, set `webserver.host: 0.0.0.0`, `webserver.port: 8080`,
`sqlite.data_dir: /data`, and use container paths such as `/galleries/pictures`.
Without a mounted config, the image serves no galleries.

The container runs as UID 10001, which needs read access to galleries and write access to `/data`.
Replace `run` with `build` by appending it to the `docker run` command.
The server is currently Flask's development server; do not expose it to untrusted networks.
