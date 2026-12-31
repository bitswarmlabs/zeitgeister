# zeitgeist

Offline, local image browser (Python 3 + Flask + SQLite).

- YAML config lists one or more image root directories (scanned recursively).
- Continuously scrolling gallery; each row is justified to exactly 100% width.
- Per-image favorite flag and 0–5 star rating (persisted in SQLite, survives rescans).
- Sort by date modified / date added, ascending or descending.
- Filters: favorites only, minimum star rating.
- Ken Burns slideshow of the current view: ↑ previous, ↓ next, Space pause, 0–5 rate, F favorite, Esc exit.

## Run

```sh
python3 -m venv .venv && source .venv/bin/activate
pip install -e '.[dev]'
cp config.example.yaml config.yaml   # edit roots
zeitgeist -c config.yaml             # http://127.0.0.1:8000
```

Use the ⟳ button to rescan after adding files. Data (`zeitgeist.db`, thumbnail cache) lives in `data_dir`.
Images are only ever read, never modified.

## Develop

```sh
pytest        # tests
ruff check .  # lint
```

Layout: `src/zeitgeist/` (`config`, `db`, `scanner`, `app`, `static/` vanilla JS UI), `tests/`.
