import hashlib
import re
from datetime import UTC, datetime

from markdown_it import MarkdownIt
from markupsafe import Markup

# Raw HTML is disabled, so configured text can't inject markup.
_markdown = MarkdownIt("commonmark", {"html": False})


def render_markdown(text: str | None) -> Markup:
    return Markup(_markdown.render(text or ""))


def utc_minute(mtime_ns: int) -> str:
    moment = datetime.fromtimestamp(mtime_ns // 1_000_000_000, UTC)
    return moment.strftime("%Y-%m-%d %H:%M")


def dom_id(path: str, prefix: str = "item") -> str:
    """A readable, unique element id for a file or directory path."""
    name = re.sub(r"[^a-z0-9]+", "-", path.rpartition("/")[2].lower()).strip("-")
    digest = hashlib.sha256(path.encode()).hexdigest()[:6]
    return f"{prefix}-{name[:40]}-{digest}" if name else f"{prefix}-{digest}"
