"""Keep the front page current: rescan galleries and warm cover thumbnails in the background."""

import logging
from collections.abc import Iterable
from concurrent.futures import Future, ThreadPoolExecutor
from threading import Lock

from zeitgeister.cache import MediaCache
from zeitgeister.models import Gallery
from zeitgeister.scanning import ScanService
from zeitgeister.storage import Storage
from zeitgeister.thumbnails import ThumbnailError, ThumbnailService

logger = logging.getLogger(__name__)


class IndexRefresher:
    """Runs one gallery at a time on a worker thread, skipping ones already queued."""

    def __init__(
        self,
        storage: Storage,
        scans: ScanService,
        thumbnails: ThumbnailService,
        cache: MediaCache | None = None,
    ) -> None:
        self.cache = cache
        self.storage = storage
        self.scans = scans
        self.thumbnails = thumbnails
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="refresh")
        self._lock = Lock()
        self._queued: set[str] = set()
        self._changed = False

    def schedule(self, galleries: Iterable[Gallery]) -> list[Future[None]]:
        futures = []
        for gallery in galleries:
            with self._lock:
                if gallery.name in self._queued:
                    continue
                self._queued.add(gallery.name)
            futures.append(self._pool.submit(self._refresh, gallery))
        return futures

    def state(self) -> dict[str, bool]:
        """Whether work is pending, and whether it changed anything since last asked."""
        with self._lock:
            running = bool(self._queued)
            changed, self._changed = (
                self._changed and not running,
                (self._changed and running),
            )
        return {"running": running, "changed": changed}

    def _refresh(self, gallery: Gallery) -> None:
        changed = False
        try:
            report = self.scans.scan(gallery)
            before = self.storage.covers(gallery.name)
            covers = self.storage.ensure_covers(gallery.name)
            changed = report.changed or covers != before
            self._warm(covers.values())
        except Exception:  # one gallery must not stop the others
            logger.exception("Refreshing %s failed", gallery.name)
        finally:
            with self._lock:
                self._queued.discard(gallery.name)
                self._changed = self._changed or changed

    def _warm(self, hashes: Iterable[str]) -> None:
        for sha256 in set(hashes):
            source = self.storage.find_image_source(sha256)
            if source is None:
                continue
            root, path = source
            try:
                self.thumbnails.ensure(
                    sha256,
                    self.cache.resolve(root, path) if self.cache else root / path,
                )
            except ThumbnailError:
                continue  # already logged
