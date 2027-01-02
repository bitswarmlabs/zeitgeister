"""WebP thumbnails named by content hash, stored under the data directory."""

import hashlib
import logging
import os
import tempfile
from collections import defaultdict
from pathlib import Path
from threading import Lock

from PIL import Image, ImageOps

logger = logging.getLogger(__name__)


class ThumbnailError(Exception):
    pass


class ThumbnailService:
    def __init__(
        self, data_dir: Path, max_width: int, max_height: int, quality: int
    ) -> None:
        self.directory = data_dir / "thumbnails"
        self.size = (max_width, max_height)
        self.quality = quality
        self._locks: defaultdict[str, Lock] = defaultdict(Lock)

    @property
    def version(self) -> str:
        """Changes with the settings, to get past browsers' immutable caching."""
        width, height = self.size
        return f"{width}x{height}q{self.quality}f"

    def ensure(self, sha256: str, source: Path) -> Path:
        """Return the cached thumbnail, generating it if needed."""
        width, height = self.size
        target = self.directory / sha256[:2] / f"{sha256}-{width}x{height}-fill.webp"
        with self._locks[sha256]:
            if not target.is_file():
                try:
                    self._create(sha256, source, target)
                # Pillow raises many unrelated types for damaged or huge images.
                except Exception as exc:
                    logger.warning("No thumbnail for %s: %s", source, exc)
                    raise ThumbnailError(f"{source}: {exc}") from exc
        return target

    def _create(self, sha256: str, source: Path, target: Path) -> None:
        with source.open("rb") as stream:
            # The file may have changed since it was indexed.
            if hashlib.file_digest(stream, "sha256").hexdigest() != sha256:
                raise ValueError("file changed since it was last scanned")
            stream.seek(0)
            with Image.open(stream) as original:
                # Square box: EXIF rotation may swap the axes after decoding.
                side = 2 * max(self.size)
                original.draft("RGB", (side, side))  # only affects JPEG
                image = ImageOps.exif_transpose(original)
                icc_profile = (
                    image.info.get("icc_profile")
                    if image.mode in ("RGB", "RGBA")
                    else None
                )
                mode = "RGBA" if image.has_transparency_data else "RGB"
                image = image.convert(mode)
                image = self._resize(image)
                self._save(image, target, icc_profile)

    def _resize(self, image: Image.Image) -> Image.Image:
        """Keep the aspect ratio, but let a wide or tall image's short side reach the
        box, so a square crop of it stays sharp. The long side is at most twice the box."""
        width, height = image.size
        fit = min(self.size[0] / width, self.size[1] / height)
        fill = max(self.size[0] / width, self.size[1] / height)
        scale = min(fill, 2 * fit, 1)
        if scale >= 1:
            return image
        target = (max(1, round(width * scale)), max(1, round(height * scale)))
        return image.resize(target, Image.Resampling.LANCZOS)

    def _save(
        self, image: Image.Image, target: Path, icc_profile: bytes | None
    ) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        handle, name = tempfile.mkstemp(dir=target.parent, suffix=".tmp")
        temporary = Path(name)
        try:
            with os.fdopen(handle, "wb") as stream:
                image.save(
                    stream, "WEBP", quality=self.quality, icc_profile=icc_profile
                )
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)
