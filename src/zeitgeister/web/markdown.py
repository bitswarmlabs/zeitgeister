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
