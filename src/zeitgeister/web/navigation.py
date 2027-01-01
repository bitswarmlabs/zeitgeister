"""Links between pages."""

from collections.abc import Sequence

from flask import url_for

from zeitgeister.models import Gallery


def ancestors(gallery: Gallery, directories: Sequence[str]) -> list[tuple[str, str]]:
    """Breadcrumb (label, URL) pairs for a gallery and the directories in it."""
    trail = [(gallery.title, url_for("gallery", gallery=gallery.name))]
    for index, part in enumerate(directories):
        subdir = "/".join(directories[: index + 1])
        trail.append((part, url_for("subgallery", gallery=gallery.name, subdir=subdir)))
    return trail


def directory_url(gallery: Gallery, subdir: str, page: int = 1) -> str:
    query = {"page": page} if page > 1 else {}
    if subdir:
        return url_for("subgallery", gallery=gallery.name, subdir=subdir, **query)
    return url_for("gallery", gallery=gallery.name, **query)
