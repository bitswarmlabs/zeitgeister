"""Download the slideshow engine once, so exported sites need no network."""

import logging
from collections.abc import Callable
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

logger = logging.getLogger(__name__)

# Keep in step with the pinned CDN URL in templates/slideshow.html.
VEGAS_VERSION = "3.0.0"
VEGAS_FILES = ("vegas.min.css", "vegas.iife.min.js")
_TIMEOUT_SECONDS = 30


class VendorError(RuntimeError):
    pass


def download(url: str) -> bytes:
    with urlopen(url, timeout=_TIMEOUT_SECONDS) as response:
        return response.read()


def ensure_vegas(
    data_dir: Path, fetch: Callable[[str], bytes] = download
) -> dict[str, Path]:
    """Cached copies of the Vegas files by name, downloading any that are missing."""
    directory = data_dir / "vendor" / f"vegas-{VEGAS_VERSION}"
    found = {}
    for name in VEGAS_FILES:
        target = directory / name
        if not target.is_file():
            url = f"https://cdn.jsdelivr.net/npm/vegas@{VEGAS_VERSION}/dist/{name}"
            try:
                content = fetch(url)
            except (OSError, URLError) as exc:
                raise VendorError(
                    f"Cannot download {url} for the slideshow: {exc}. Connect to the "
                    "internet once, or build with --no-slideshow."
                ) from exc
            directory.mkdir(parents=True, exist_ok=True)
            temporary = target.with_suffix(".part")
            temporary.write_bytes(content)
            temporary.replace(target)
            logger.info("Downloaded %s", url)
        found[name] = target
    return found
