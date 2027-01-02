"""Scan a gallery and bring the stored media index up to date."""

import hashlib
import logging
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from threading import Lock

from PIL import Image

from zeitgeister.cache import CacheReport, MediaCache
from zeitgeister.models import (
    ContentInfo,
    Gallery,
    MediaKind,
    ScannedFile,
    ScanScope,
    SyncCounts,
)
from zeitgeister.scanning.scanner import FilesystemScanner, Scanner, ScanWarning
from zeitgeister.storage.base import Storage

CHUNK_SIZE = 1024 * 1024

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ScanReport:
    scope: ScanScope
    counts: SyncCounts
    warnings: tuple[ScanWarning, ...] = ()
    found: bool = True
    root_unreadable: bool = False
    cache: CacheReport | None = None

    @property
    def changed(self) -> bool:
        return self.counts.changed


def _hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(CHUNK_SIZE):
            digest.update(chunk)
    return digest.hexdigest()


def _dimensions(path: Path) -> tuple[int | None, int | None]:
    try:
        with Image.open(path) as image:
            return image.size
    except Exception:  # noqa: BLE001 - a damaged header must not stop the scan
        return None, None


def _read(path: Path, file: ScannedFile) -> ContentInfo:
    sha256 = _hash(path)
    if file.kind is MediaKind.IMAGE:
        return ContentInfo(sha256, *_dimensions(path))
    return ContentInfo(sha256)


class ScanService:
    def __init__(
        self,
        storage: Storage,
        scanner: Scanner | None = None,
        cache: MediaCache | None = None,
    ) -> None:
        self.storage = storage
        self.cache = cache
        self.scanner = scanner or FilesystemScanner()
        self._locks: defaultdict[str, Lock] = defaultdict(Lock)

    def scan(self, gallery: Gallery, subdir: str = "") -> ScanReport:
        with self._locks[gallery.name]:
            return self._scan(gallery, subdir)

    def _scan(self, gallery: Gallery, subdir: str) -> ScanReport:
        result = self.scanner.scan(gallery, subdir)
        cached = self.cache.sync(gallery, result) if self.cache else None
        known = self.storage.media_stats(gallery.name, result.scope)

        hashed: dict[str, ContentInfo] = {}
        for file in result.files:
            if known.get(file.path) == (file.size, file.mtime_ns):
                continue
            try:
                path = (
                    self.cache.resolve(gallery.path, file.path)
                    if self.cache
                    else Path(gallery.path) / file.path
                )
                hashed[file.path] = _read(path, file)
            except OSError as exc:
                result.skipped.add(file.path)
                result.warnings.append(
                    ScanWarning(file.path, f"cannot read file: {exc.strerror}")
                )

        counts = self.storage.apply_scan(
            gallery.name,
            result.scope,
            result.files,
            hashed,
            unreadable_dirs=result.unreadable_dirs,
            skipped=result.skipped,
        )
        for warning in result.warnings:
            logger.warning("%s: %s", gallery.name, warning)
        logger.log(
            logging.INFO if counts.changed else logging.DEBUG,
            "%s: indexed %s: %s",
            gallery.name,
            result.scope.subdir or "/",
            counts,
        )
        return ScanReport(
            scope=result.scope,
            counts=counts,
            warnings=tuple(result.warnings),
            found=result.found,
            root_unreadable="" in result.unreadable_dirs,
            cache=cached,
        )
