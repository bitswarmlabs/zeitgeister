from markdown_it import MarkdownIt
from markupsafe import Markup

# Raw HTML is disabled, so configured text can't inject markup.
_markdown = MarkdownIt("commonmark", {"html": False})


def render_markdown(text: str | None) -> Markup:
    return Markup(_markdown.render(text or ""))
