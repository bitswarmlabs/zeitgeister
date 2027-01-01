---
mode: agent
description: Bootstrap the Zeitgeister project scaffold in IntelliJ IDEA
---

# 00 — Bootstrap Zeitgeister

> Implemented; kept for history. Superseded: Python is now `>=3.15`, config uses Pydantic and `database_url`, and the next prompt was `01-datamodel`. Don't re-run.

Read `README.md` and `.github/copilot-instructions.md` first. Then initialize the project. Do only scaffolding in this step: no gallery, slideshow, or rating features yet. Check what already exists and don't overwrite existing work.

## 1. Environment

- Use the existing `.venv/` (create with `python3 -m venv .venv` if missing).
- Ensure it has: `flask`, `click`, `pillow`, `pyyaml`, `pytest`, `ruff`.

## 2. Packaging

Create `pyproject.toml`:
- Project `zeitgeister`, version `0.1.0`, Python `>=3.11`, with the dependencies above (`pytest` and `ruff` as a `dev` extra).
- Console script `zeitgeister = zeitgeister.cli:main`.
- Setuptools `src/` layout; ruff and pytest config (`testpaths = ["tests"]`).
- Run `pip install -e ".[dev]"`.

## 3. Package skeleton (`src/zeitgeister/`)

- `__init__.py` with `__version__`.
- `config.py` — load/validate `config.yaml` into dataclasses (shape in README; default path `./config.yaml`, overridable with `--config`). Clear errors for missing or invalid fields.
- `cli.py` — Click group `main` with:
  - `run` — start the Flask app on the configured host and port.
  - `build` — placeholder that loads config and reports the galleries found.
  - global `--config` option.
- `web/__init__.py` — Flask app factory `create_app(config)` with a `/` placeholder route and `/healthz`.
- `storage/__init__.py` — a `Storage` interface and a `SqliteStorage` stub that creates the DB file in `data_dir`.
- `media/__init__.py` — a media-type registry with the supported extensions (jpg/jpeg, png, gif, webp, mp4, webm).

## 4. Supporting files

- `config.example.yaml` copied from the README example (real `config.yaml` stays git-ignored).
- `tests/` with: config loading valid/invalid, app factory `/healthz`, and extension registry tests.
- Append to `.gitignore` only what is missing.

## 5. IntelliJ IDEA

- Set the Project SDK to `.venv/bin/python`.
- Mark `src/` as Sources Root and `tests/` as Test Sources Root.
- Add a Run Configuration `zeitgeister run` (module `zeitgeister.cli`, parameters `run`) and a pytest configuration.

## 6. Verify

Run and report the results:

```sh
pytest
ruff check . && ruff format --check .
zeitgeister --help
zeitgeister run   # confirm GET /healthz returns 200, then stop it
```

## 7. Document

Update `README.md` with a short "Development" section (setup, test, run commands). Then list what was created and propose the next prompt (`01-media-scanning`).
