from werkzeug.serving import WSGIRequestHandler

UNLOGGED_PATHS = frozenset({"/livez", "/readyz", "/healthz"})


class QuietProbeRequestHandler(WSGIRequestHandler):
    """Request handler that leaves probe requests out of the access log."""

    def log_request(self, code: int | str = "-", size: int | str = "-") -> None:
        # `path` is unset when the request line could not be parsed.
        if getattr(self, "path", "").partition("?")[0] not in UNLOGGED_PATHS:
            super().log_request(code, size)
