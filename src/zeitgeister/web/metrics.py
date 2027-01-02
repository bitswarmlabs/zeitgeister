"""Prometheus metrics, served on a port of their own (by default at /metrics)."""

import threading
import time
from socketserver import ThreadingMixIn
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

from flask import Flask, Response, g, request
from prometheus_client import CollectorRegistry, Counter, Histogram, make_wsgi_app
from prometheus_client.core import GaugeMetricFamily

from zeitgeister.models import ScanScope
from zeitgeister.storage import Storage


class _LibraryCollector:
    """Reads the indexed file counts at scrape time."""

    def __init__(self, storage: Storage) -> None:
        self.storage = storage

    def collect(self):
        files = GaugeMetricFamily(
            "zeitgeister_gallery_media_files",
            "Indexed media files in a gallery, subdirectories included",
            labels=["gallery"],
        )
        for gallery in self.storage.list_galleries():
            stats = self.storage.media_stats(
                gallery.name, ScanScope("", recursive=True)
            )
            files.add_metric([gallery.name], len(stats))
        yield files


def register_metrics(app: Flask, storage: Storage) -> CollectorRegistry:
    registry = CollectorRegistry()
    requests = Counter(
        "zeitgeister_http_requests_total",
        "HTTP requests",
        ["method", "endpoint", "status"],
        registry=registry,
    )
    latency = Histogram(
        "zeitgeister_http_request_duration_seconds",
        "HTTP request latency",
        ["method", "endpoint"],
        registry=registry,
    )
    registry.register(_LibraryCollector(storage))
    app.extensions["zeitgeister_metrics"] = registry

    @app.before_request
    def start_timer() -> None:
        g.metrics_start = time.perf_counter()

    @app.after_request
    def record(response: Response) -> Response:
        # The endpoint name, not the URL, keeps the label set small.
        endpoint = request.endpoint or "unmatched"
        requests.labels(request.method, endpoint, response.status_code).inc()
        started = g.get("metrics_start")
        if started is not None:
            latency.labels(request.method, endpoint).observe(
                time.perf_counter() - started
            )
        return response

    return registry


class _Server(ThreadingMixIn, WSGIServer):
    daemon_threads = True


class _QuietHandler(WSGIRequestHandler):
    def log_message(self, format: str, *args) -> None:
        pass


def metrics_app(registry: CollectorRegistry, path: str = "/metrics"):
    """A WSGI app answering `path` only."""
    exposition = make_wsgi_app(registry)

    def app(environ, start_response):
        if environ.get("PATH_INFO") != path:
            start_response("404 Not Found", [("Content-Type", "text/plain")])
            return [b"Not found\n"]
        return exposition(environ, start_response)

    return app


def serve_metrics(
    registry: CollectorRegistry, host: str, port: int, path: str = "/metrics"
) -> WSGIServer:
    """Serve the metrics from a background thread until the process ends."""
    server = make_server(
        host,
        port,
        metrics_app(registry),
        server_class=_Server,
        handler_class=_QuietHandler,
    )
    threading.Thread(target=server.serve_forever, name="metrics", daemon=True).start()
    return server
