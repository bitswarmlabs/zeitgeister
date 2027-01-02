"""A local mirror of the gallery source directories, for sources on slow devices.

A sync does what `rsync -av --delete <source>/ <cache>/<gallery>/` would, for media files only:
files missing from the cache are copied (modification times kept), files whose source is gone are
removed. Files already cached are never copied again. The source is only ever read.
"""

import logging
import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from typing import TYPE_CHECKING

from zeitgeister.models import Gallery

if TYPE_CHECKING:
    from zeitgeister.scanning.scanner import ScanResult

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CacheReport:
    copied: int = 0
    present: int = 0
    removed: int = 0
    errors: int = 0


class MediaCache:
    def __init__(self, directory: Path, galleries: list[Gallery]) -> None:
        self.directory = directory
        self._names = {str(g.path.resolve()): g.name for g in galleries}
        self._lock = Lock()

    def _gallery_dir(self, name: str) -> Path:
        return self.directory / name

    def lookup(self, root: Path, relative: str) -> Path | None:
        """The cached copy of a file in the gallery rooted at `root`, if there is one."""
        name = self._names.get(str(Path(root).resolve()))
        if name is None:
            return None
        base = self._gallery_dir(name).resolve()
        target = (base / relative).resolve()
        if target.is_relative_to(base) and target.is_file():
            return target
        return None

    def resolve(self, root: Path, relative: str) -> Path:
        """Where to read a file from: the cache when it holds it, else the source."""
        return self.lookup(root, relative) or Path(root) / relative

    def sync(self, gallery: Gallery, result: ScanResult) -> CacheReport:
        """Mirror the files a scan found into the cache, and drop cached files that are gone."""
        with self._lock:
            return self._sync(gallery, result)

    def _sync(self, gallery: Gallery, result: ScanResult) -> CacheReport:
        base = self._gallery_dir(gallery.name)
        source = Path(gallery.path)
        copied = present = removed = errors = 0
        for file in result.files:
            target = base / file.path
            if target.is_file():
                present += 1
                continue
            try:
                self._copy(source / file.path, target)
                copied += 1
            except OSError as exc:
                errors += 1
                logger.warning("%s: cannot cache %s: %s", gallery.name, file.path, exc)

        # An unreadable directory says nothing about what it holds, so leave its cache alone.
        if "" not in result.unreadable_dirs and result.found:
            keep = {file.path for file in result.files} | result.skipped
            removed = self._prune(
                base, result.scope.subdir, keep, result.unreadable_dirs
            )
        if copied or removed or errors:
            logger.info(
                "%s: cache copied %d, removed %d, errors %d",
                gallery.name,
                copied,
                removed,
                errors,
            )
        return CacheReport(copied, present, removed, errors)

    @staticmethod
    def _copy(source: Path, target: Path) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_name(f".{target.name}.partial")
        try:
            shutil.copy2(source, partial)
            os.replace(partial, target)
        finally:
            partial.unlink(missing_ok=True)

    @staticmethod
    def _prune(base: Path, subdir: str, keep: set[str], unreadable: set[str]) -> int:
        top = base / subdir if subdir else base
        if not top.is_dir():
            return 0
        removed = 0
        for directory, _, names in os.walk(top, topdown=False):
            relative = Path(directory).relative_to(base).as_posix()
            relative = "" if relative == "." else relative
            skipped = any(
                relative == bad or relative.startswith(f"{bad}/")
                for bad in unreadable
                if bad
            )
            if not skipped:
                for name in names:
                    path = f"{relative}/{name}" if relative else name
                    if path not in keep:
                        try:
                            (Path(directory) / name).unlink()
                            removed += 1
                        except OSError as exc:
                            logger.warning("cannot remove cached %s: %s", path, exc)
            if Path(directory) != base:
                try:
                    Path(directory).rmdir()  # only succeeds when empty
                except OSError:
                    pass
        return removed

    def clear(self) -> None:
        """Delete everything in the cache directory (used when caching is switched off)."""
        if not self.directory.is_dir():
            return
        with self._lock:
            for child in self.directory.iterdir():
                try:
                    if child.is_dir() and not child.is_symlink():
                        shutil.rmtree(child)
                    else:
                        child.unlink()
                except OSError as exc:
                    logger.warning("cannot clear cached %s: %s", child, exc)
            logger.info("cache disabled: cleared %s", self.directory)

    def remove(self, gallery: str, relative: str) -> None:
        """Delete a file's cached copy, and the directories that leaves empty."""
        base = self._gallery_dir(gallery).resolve()
        target = (base / relative).resolve()
        if not target.is_relative_to(base) or target == base:
            return
        with self._lock:
            try:
                target.unlink(missing_ok=True)
                parent = target.parent
                while parent != base and parent.is_relative_to(base):
                    parent.rmdir()
                    parent = parent.parent
            except OSError as exc:
                if target.exists():
                    logger.warning("cannot remove cached %s: %s", relative, exc)
