# 11 - Production WSGI Server (Waitress)

`zeitgeister run` starts Flask's built-in Werkzeug development server (`app.run(...)` in `cli.py`), which logs
`WARNING: This is a development server. Do not use it in a production deployment.` Serve the app with
Waitress instead and convert the parts of the code that depend on the Werkzeug server. Read
`docs/ARCHITECTURE.md`, `docs/USAGE.md`, `docs/DEVELOPMENT.md`, `copilot-instructions.md`, `src/zeitgeister/cli.py`,
`src/zeitgeister/web/logging.py`, `src/zeitgeister/web/metrics.py` and the `Dockerfile` first.

## Scope

In:

- Replace `app.run(...)` in `zeitgeister run` with `waitress.serve(...)`, behind a small module so the server
  can be swapped again (for example `src/zeitgeister/web/server.py` with `serve(app, host, port, threads)`).
- Convert everything tied to Werkzeug's server: the `QuietProbeRequestHandler` (access-log filtering of
  `/healthz`, `/livez`, `/readyz`), the `werkzeug` logger level handling in `_configure_logging`, and any
  docs or tests that mention the development server.
- Logging: Waitress's own logging and a request log, wired to `--log-level` and the existing
  `LEVEL name: message` format on the `zeitgeister` logger.
- Configuration, Helm chart and docs.

Out: a reverse proxy, TLS, multiple worker processes, HTTP/2, authentication, changing the metrics server.
Keep `flask run` / the Flask test client working for tests and for anyone running the app directly.

## Decisions

- **Waitress**, not Gunicorn: pure Python, cross-platform (macOS development, Linux container), one
  process with a thread pool. One process is required: the background refresher, the static-site rebuilder,
  per-gallery scan locks and the SQLite connection state all live in process memory. Never run several worker
  processes.
- **Threads:** `webserver.threads` in the config (default 8, integer >= 1, validated by Pydantic like the rest
  of `WebserverConfig`). Pages load dozens of thumbnails and video range requests in parallel, and a scan or
  cache sync may hold a request for a while, so the pool must not be tiny. Also expose sensible Waitress
  limits as config with defaults rather than hard-coding: `connection_limit` (default 100),
  `channel_timeout` (default 120 seconds, long enough for video playback over slow links; this is an idle
  timeout).
- **Dependency:** add `waitress` to `pyproject.toml` dependencies (pinned with `~=`, like the others) and
  make sure the Docker image installs it.
- **Request log:** Waitress has no access log of its own. Add WSGI middleware, for example
  `web/accesslog.py`, that logs one line per request on the logger `zeitgeister.access` at INFO, in the same
  shape Werkzeug used (`127.0.0.1 - - [date] "GET /path HTTP/1.1" 200 -`), never logging the probe paths
  (`/healthz`, `/livez`, `/readyz`). Logging must never break a response. Log level `WARNING` and above
  silences it, and `DEBUG` may add the duration.
- **Waitress logs:** it logs on the `waitress` logger (including `waitress.queue` warnings such as "Task queue
  depth is N", which indicate the pool is saturated). Attach the same handler as the `zeitgeister` logger
  and apply the level from `--log-level`, so everything goes to the console in one format.
- **Behind a proxy:** support `X-Forwarded-*` only when configured: `webserver.trusted_proxy` (default off)
  enables `waitress`'s `trusted_proxy`/`trusted_proxy_headers` handling so client addresses and the scheme are
  right in the access log and in generated URLs. Off by default: spoofable headers must not be trusted
  blindly.
- **Graceful shutdown:** Waitress returns from `serve()` on SIGINT/SIGTERM; make sure the existing
  `finally: storage.close()` still runs, the refresher's pool and the rebuilder are stopped cleanly, and the
  Kubernetes `terminationGracePeriodSeconds` is adequate for in-flight requests.
- **Metrics server** (`serve_metrics`, a separate port and thread) is unchanged; check that it still starts
  and stops with the main server.
- **Large and partial responses:** media is sent with `send_file` (conditional and `Range` requests). Verify a
  video range request and an interrupted download under Waitress; do not buffer whole files in memory.

## Thread-safety review (required)

The development server is already multi-threaded, but Waitress keeps a fixed pool under sustained load, so
audit and write down in `docs/ARCHITECTURE.md` what shares state between request threads:

- SQLAlchemy sessions and the SQLite engine (connection pooling, `check_same_thread`, write locks,
  "database is locked" handling and busy timeouts).
- `ScanService` per-gallery locks, the `IndexRefresher` queue, the `Rebuilder`, and the `MediaCache` lock: a
  long sync under a lock must not exhaust the thread pool (a request waiting for a lock holds a thread).
- Lazily created caches such as thumbnail generation: two threads generating the same thumbnail must not
  corrupt the file (write to a temporary name and rename).
- Fix real problems found; do not add locks "just in case".

## Configuration

```yaml
webserver:
  host: 0.0.0.0
  port: 8080
  threads: 8               # request worker threads
  connection_limit: 100
  channel_timeout: 120     # seconds a connection may sit idle
  trusted_proxy: false     # true: honour X-Forwarded-For/-Proto/-Host from the proxy in front
```

Defaults preserve today's behaviour apart from the server. Update the Helm `values.yaml` default `config` and
`docs/USAGE.md`. Add an optional CLI override only if trivial (`--threads`); config is the source of truth.

## Tests

pytest, no network beyond localhost, ports chosen by the OS (bind port 0 and read it back).

- The server starts via the new module, answers `/healthz` and a gallery page, and shuts down cleanly.
- `--log-level` reaches Waitress's logger and the access log; probe paths never appear in the access log; a
  normal request does at INFO and not at WARNING.
- A `Range` request for a media file returns `206` with the right bytes.
- Several concurrent requests (threads) succeed, including one that waits on a scan lock.
- Config validation for `threads`, `connection_limit` and `channel_timeout`.
- The Werkzeug development-server warning no longer appears when running `zeitgeister run`.
- Existing tests keep using the Flask test client unchanged.

## Docs and housekeeping

- `docs/ARCHITECTURE.md` (server, request log, thread-safety notes), `docs/USAGE.md` (config, logging,
  behind a reverse proxy), `docs/DEVELOPMENT.md` (running locally), `README.md` Status and Roadmap, and
  `copilot-instructions.md` (Stack: add Waitress).
- Update the Dockerfile and chart if anything changes (for example an explicit `terminationGracePeriodSeconds`).
- Deploy with the usual checks: the pod becomes ready, logs show the Waitress start line and no development
  server warning, and the front page, a gallery and a video range request work.

## Open questions

- Should the app also run under an external server (`gunicorn --workers 1 --threads N zeitgeister.web:create_app`)
  via a WSGI entry point? Probably a small `wsgi.py` exposing the app, but the supported path stays Waitress.
- Is `channel_timeout` of 120 seconds right for long video playback, or should playback keep-alive be tuned
  separately?
