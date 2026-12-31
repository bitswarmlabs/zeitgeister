# Zeitgeist

Python 3 Flask app, SQLite (stdlib), Pillow, PyYAML; vanilla JS frontend (no build step) in `src/zeitgeist/static/`.

- Setup: `python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'`
- Test: `.venv/bin/pytest` — Lint: `.venv/bin/ruff check .`
- Always run both before committing; add tests for new behavior.
- Never write to the user's image directories; images are served by DB id (no path from the client).
- Ratings/favorites/added_at must survive rescans; missing files are flagged, not deleted.
- `.env` and `config.yaml` are local and git-ignored; never commit secrets.
