# Copilot Instructions — Zeitgeister Image Gallery Maker

`README.md` and `docs/` are the source of truth for requirements and documentation. Read the relevant files before making changes, and update them whenever behavior, CLI commands, or configuration change:

- `README.md`: overview, documentation index, quick start, Status
- `docs/REQUIREMENTS.md`: features, behavior, open questions
- `docs/ARCHITECTURE.md`: design, endpoints, media scanning, database, source layout
- `docs/USAGE.md`: commands, configuration, static export, Docker, Skaffold
- `docs/DEVELOPMENT.md`: setup, Git hooks, CI

Older prompts in `.github/prompts/` refer to README sections; those now live in the matching `docs/` file.

## Project

A fast, lightweight local image/video gallery maker in Python 3. It runs as a `zeitgeister` CLI and as a web server.

- `zeitgeister run` — start the web server (host/port from config).
- `zeitgeister build` — scan all galleries into the SQLite metadata database; `--static` also renders the offline static site (`static_site/`, shared templates with a `static_site` flag).
- More subcommands may be added; keep the CLI extensible.

## Stack

- Python 3.15+ (virtualenv at `.venv/`, project is an editable install: `zeitgeister` 0.1.0).
- Flask (web), Click (CLI), Pillow (image processing), PyYAML (config), Pydantic (validation), SQLAlchemy (ORM), Alembic (migrations), pytest (tests), ruff (lint/format).
- SQLite is the built-in database; an ORM may be used. No external database yet, but keep the storage layer behind an interface so one can be added later.

## Architecture rules

- Use a `src/zeitgeister/` package layout with a `pyproject.toml` (console script `zeitgeister`).
- Pluggable design: features (scanners, media handlers, storage backends, UI views) register through small interfaces/registries rather than hard-coded conditionals.
- Keep layers separate: config → scanning → storage → web/CLI. No Flask imports in core/scanning/storage modules.
- Config is YAML (`config.yaml`, git-ignored; see the example in `docs/USAGE.md`): `name`, `webserver.host/port`, `database_url`, `galleries[]` (`name`, `display_name`, `path`, `recursive`, `default`, `teaser`, `body`, `max_per_page`), `data_dir`, plus `thumbnails` and `slideshow` settings (a gallery may override `slideshow` keys). Validate on load with clear error messages.
- Supported media: JPEG, PNG, GIF, WebP, `.mp4`, `.webm`. Match extensions case-insensitively.
- Per-image rating (0–5) and flagged state persist in SQLite. Filter/sort choices (rating, flagged, filename) are sticky across sessions.
- Use a sha256 hash of each file's contents as an index key in the SQLite DB. If a file is renamed or moved, it should be recognized as the same image/video.
- Slideshow: Ken Burns effect via Vegas, controls via Shoelace, both loaded from a pinned jsDelivr CDN URL (never vendored into the repo). Full screen with all other UI hidden, starts at the current image, honors current filter/sort, arrow-key navigation, loops. `slideshow.html` is a reserved page name; the playlist is `/_playlist/<gallery>`. Prefer an existing library for UI (Shoelace, Vegas) before writing our own.
- Never write to or modify the user's image roots; only read from them. Generated data (DB, thumbnails) goes under the data directory.
- Guard against path traversal when serving files; only serve files inside configured gallery roots.

## Conventions

- Type hints on all public functions; small, single-purpose modules; `pathlib.Path` over `os.path`.
- Format and lint with `ruff` (`ruff format`, `ruff check`).
- Tests in `tests/` using pytest; use `tmp_path` for filesystem/SQLite fixtures. Add tests for new behavior.
- Secrets live in `.env` (git-ignored); never commit them or `config.yaml`/`data/`.
- Comment only where code isn't self-explanatory.

## Commands

```sh
source .venv/bin/activate
pip install -e ".[dev]"
pytest
ruff check . && ruff format .
zeitgeister run
```

### Final test

After `pytest` and `ruff` pass, finish by deploying to the local cluster:

```sh
skaffold run -p dev
```

`-p dev` is required: the `dev` profile only auto-activates for `skaffold dev`, and without it the image may be pushed to the registry. Check that the pod becomes ready and its logs show no errors before reporting the task done. If `skaffold dev` is already running, it redeploys on each change: check that pod instead of running `skaffold run`.

## Commits

When a prompt run (including any `.github/prompts/` step) modifies files, commit the changes yourself once the checks below pass:

- Stage only the files that run changed. Leave the user's other work alone.
- `git add` any new files the run created before `git commit`, so they aren't left untracked.
- Write a short, concise Conventional Commits message: `<type>(<optional scope>): <description>`, with `<type>` one of `feat`, `fix`, `docs`, `style`, `refactor`, `test`, `chore`. Add a body or footers only when needed.
- Never bypass the hooks (`--no-verify`), and don't push unless asked.

## IntelliJ IDEA

- Project SDK: the interpreter at `.venv/bin/python`. Mark `src/` as Sources Root and `tests/` as Test Sources Root.
- `.idea/`, `*.iml`, `.venv/` are git-ignored; do not commit IDE files.
- Prompts in `.github/prompts/` are numbered build steps; `00`–`08` and `10-asset-caching` are already implemented.
