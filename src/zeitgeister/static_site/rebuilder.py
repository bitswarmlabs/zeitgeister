"""Re-renders galleries shortly after their views change, unless they are locked."""

import logging
from threading import Condition, Timer

from zeitgeister.static_site.exporter import (
    BuildOptions,
    BuildResult,
    StaticSiteBuilder,
)
from zeitgeister.static_site.manifest import Manifest
from zeitgeister.storage import Storage

logger = logging.getLogger(__name__)


class Rebuilder:
    """Quick bursts of changes cause one build: each change restarts the delay."""

    def __init__(
        self,
        builder: StaticSiteBuilder,
        storage: Storage,
        *,
        delay_seconds: float,
    ) -> None:
        self.builder = builder
        self.storage = storage
        self.delay = delay_seconds
        self.builds = 0
        self._changed = Condition()
        self._pending: set[str] = set()
        self._building: set[str] = set()
        self._failed: set[str] = set()
        self._timer: Timer | None = None

    @property
    def output(self):
        return self.builder.config.static_output_dir

    def options(self, galleries: frozenset[str]) -> BuildOptions:
        static = self.builder.config.static
        return BuildOptions(output=self.output, media=static.media, galleries=galleries)

    @property
    def enabled(self) -> bool:
        # A site that was never built is not kept up to date behind the user's back.
        return Manifest.exists(self.output)

    def status(self, gallery: str) -> str:
        with self._changed:
            if gallery in self._building:
                return "building"
            if gallery in self._pending:
                return "pending"
            return "failed" if gallery in self._failed else "idle"

    def schedule(self, gallery: str) -> None:
        if not self.enabled or self.storage.is_static_locked(gallery):
            return
        with self._changed:
            self._pending.add(gallery)
            if self._timer:
                self._timer.cancel()
            self._timer = Timer(self.delay, self._run)
            self._timer.daemon = True
            self._timer.start()

    def render_now(self, gallery: str) -> BuildResult:
        """Build one gallery in the caller's thread, for locking it."""
        with self._changed:
            self._pending.discard(gallery)
            self._building.add(gallery)
        try:
            result = self.builder.build(self.options(frozenset({gallery})))
        except Exception:
            with self._changed:
                self._failed.add(gallery)
            raise
        finally:
            with self._changed:
                self._building.discard(gallery)
                self.builds += 1
                self._changed.notify_all()
        with self._changed:
            (self._failed.add if result.failures else self._failed.discard)(gallery)
        return result

    def _run(self) -> None:
        with self._changed:
            batch = {g for g in self._pending if not self.storage.is_static_locked(g)}
            self._pending.clear()
            self._building |= batch
        try:
            if batch:
                result = self.builder.build(self.options(frozenset(batch)))
                failed = {name.split(":")[0] for name in result.failures}
                with self._changed:
                    self._failed = (self._failed - batch) | failed
        except Exception:
            logger.exception("Static rebuild failed")
            with self._changed:
                self._failed |= batch
        finally:
            with self._changed:
                self._building -= batch
                self.builds += 1
                self._changed.notify_all()

    def wait_idle(self, timeout: float = 30) -> bool:
        with self._changed:
            return self._changed.wait_for(
                lambda: not self._pending and not self._building, timeout
            )
