"""The full-screen slideshow page and the playlist it plays."""

import random
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass

from flask import Flask, abort, jsonify, render_template, request, url_for
from flask.typing import ResponseReturnValue

from zeitgeister.config import Config, SlideshowConfig, effective_slideshow
from zeitgeister.models import (
    Gallery,
    Mark,
    MediaDetails,
    MediaKind,
    ScanScope,
    ViewSettings,
    is_under,
)
from zeitgeister.scanning import InvalidSubdirError, ScanService
from zeitgeister.storage import Storage
from zeitgeister.web.auth import current_user_id
from zeitgeister.web.listing import ordered_files, split_directory
from zeitgeister.web.navigation import directory_url

_SEED_LIMIT = 2**31


@dataclass(frozen=True)
class Slide:
    path: str  # relative to the gallery root
    sha256: str
    type: str
    name: str
    url: str
    page_url: str
    rate_url: str
    flag_url: str
    width: int | None
    height: int | None
    rating: int
    flagged: bool


def _slide(gallery: str, item: MediaDetails, mark: Mark) -> Slide:
    return Slide(
        path=item.path,
        sha256=item.sha256,
        type=item.kind.value,
        name=item.path.rpartition("/")[2],
        url=url_for("media.original", gallery=gallery, file=item.path),
        page_url=url_for("image", gallery=gallery, file=item.path),
        rate_url=url_for("rate", gallery=gallery, file=item.path),
        flag_url=url_for("flag", gallery=gallery, file=item.path),
        width=item.width,
        height=item.height,
        rating=mark.rating,
        flagged=mark.flagged,
    )


def _in_display_order(
    media: Sequence[MediaDetails],
    directory: str,
    marks: Mapping[str, Mark],
    settings: ViewSettings,
) -> list[MediaDetails]:
    """A directory's filtered and sorted files, then each subdirectory's."""
    subgalleries, files = split_directory(media, directory)
    ordered = list(ordered_files(files, marks, settings))
    for child in subgalleries:
        inside = [item for item in media if is_under(item.path, child.path)]
        ordered += _in_display_order(inside, child.path, marks, settings)
    return ordered  # ordered_files keeps the MediaDetails it was given


def build_playlist(
    storage: Storage,
    gallery: Gallery,
    subdir: str,
    settings: SlideshowConfig,
    *,
    seed: int,
    start: str | None = None,
    user_id: int,
) -> tuple[list[Slide], int]:
    """The slides to play and the index to begin at.

    The order follows the user's sticky filter and sort. A shuffle is fixed by
    `seed` and then turned so the start item comes first, which keeps the
    sequence the same when the page is reloaded.
    """
    scope = ScanScope(subdir, gallery.recursive)
    media = [
        item
        for item in storage.list_media_details(gallery.name, scope)
        if settings.include_videos or item.kind is not MediaKind.VIDEO
    ]
    marks = storage.marks(gallery.name, scope, user_id)
    view = storage.get_view_settings(gallery.name, user_id)
    ordered = _in_display_order(media, subdir, marks, view)
    if settings.shuffle:
        random.Random(seed).shuffle(ordered)
    paths = [item.path for item in ordered]
    index = paths.index(start) if start in paths else 0
    if settings.shuffle:
        ordered = ordered[index:] + ordered[:index]
        index = 0
    slides = [
        _slide(gallery.name, item, marks.get(item.sha256, Mark())) for item in ordered
    ]
    return slides, index


def register_slideshow_routes(
    app: Flask,
    config: Config,
    storage: Storage,
    scans: ScanService,
    active_galleries: Callable[[], dict[str, Gallery]],
) -> None:
    def resolve(gallery: str) -> tuple[Gallery, str]:
        current = active_galleries().get(gallery)
        if current is None:
            abort(404)
        try:
            report = scans.scan(current, request.args.get("dir", ""))
        except InvalidSubdirError:
            abort(404)
        if not report.found:
            abort(404)
        return current, report.scope.subdir

    def settings_for(current: Gallery) -> SlideshowConfig:
        settings = effective_slideshow(config.slideshow, current)
        override = request.args.get("shuffle")
        if override in ("0", "1"):
            settings = settings.model_copy(update={"shuffle": override == "1"})
        return settings

    def seed_argument() -> int:
        try:
            return int(request.args["seed"]) % _SEED_LIMIT
        except KeyError, ValueError:
            return random.randrange(_SEED_LIMIT)

    def page(gallery: str, subdir: str = "") -> ResponseReturnValue:
        current = active_galleries().get(gallery)
        if current is None:
            abort(404)
        # The page itself reads the playlist, which scans; a missing
        # directory is caught there and shown as "No media to show".
        values: dict[str, str] = {"gallery": gallery}
        if subdir:
            values["dir"] = subdir
        return render_template(
            "slideshow.html",
            gallery=current,
            playlist_url=url_for("playlist", **values),
            back=directory_url(current, subdir, 1, "thumbnails"),
        )

    app.add_url_rule(
        "/<gallery>/slideshow.html", "gallery_slideshow", page, methods=["GET"]
    )
    app.add_url_rule(
        "/<gallery>/<path:subdir>/slideshow.html",
        "subgallery_slideshow",
        page,
        methods=["GET"],
    )

    @app.get("/_playlist/<gallery>")
    def playlist(gallery: str) -> ResponseReturnValue:
        current, subdir = resolve(gallery)
        settings = settings_for(current)
        seed = seed_argument()
        slides, start_index = build_playlist(
            storage,
            current,
            subdir,
            settings,
            seed=seed,
            start=request.args.get("start"),
            user_id=current_user_id(),
        )
        response = jsonify(
            {
                "settings": settings.model_dump(),
                "slides": [asdict(slide) for slide in slides],
                "start_index": start_index,
                "seed": seed,
            }
        )
        response.headers["Cache-Control"] = "no-store"
        return response
