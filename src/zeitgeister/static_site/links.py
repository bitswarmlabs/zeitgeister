"""Where each live page lives in the static site, and the relative links between them."""

import posixpath
from collections.abc import Mapping
from typing import Any
from urllib.parse import quote

ASSETS = "_static"
THUMBNAILS = "_thumb"
MEDIA = "_media"
VENDOR = "_vendor"

# Live endpoints that only make sense with a server.
WRITE_ENDPOINTS = frozenset({"rate", "flag"})

_STEMS = {"": "index", "html": "index", "thumbnails": "index", "originals": "originals"}


def relative_url(source: str, target: str) -> str:
    """URL of `target` as seen from the page at `source`; both relative to the site."""
    start = posixpath.dirname(source) or "."
    return quote(posixpath.relpath(target, start), safe="/")


def page_path(endpoint: str, values: Mapping[str, Any]) -> str:
    """Output path of a page endpoint such as `subgallery_originals`."""
    if endpoint == "index":
        return "index.html"
    if endpoint == "image":
        return f"{values['gallery']}/{values['file']}.html"
    kind, _, view = endpoint.partition("_")
    if kind not in {"gallery", "subgallery"}:
        raise LookupError(f"no static page for endpoint {endpoint!r}")
    directory = posixpath.join(values["gallery"], values.get("subdir", ""))
    if view == "slideshow":
        return posixpath.join(directory, "slideshow.html")
    stem = _STEMS[view]
    # Page 1 of the Thumbnails tab is both index.html and thumbnails.html.
    if view == "thumbnails" and int(values.get("page", 1)) == 1:
        stem = "thumbnails"
    number = int(values.get("page", 1))
    name = f"{stem}-{number}" if number > 1 else stem
    return posixpath.join(directory, f"{name}.html")
