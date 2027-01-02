"""Themes: the shipped ones, and user CSS files in `<data_dir>/themes/`."""

import re
from collections.abc import Callable
from pathlib import Path

SHIPPED_THEMES = ("light", "dark")
THEME_NAME = re.compile(r"[A-Za-z0-9_-]+")


def themes_dir(data_dir: Path) -> Path:
    return data_dir / "themes"


def user_themes(data_dir: Path) -> list[str]:
    folder = themes_dir(data_dir)
    if not folder.is_dir():
        return []
    names = (path.stem for path in folder.glob("*.css") if path.is_file())
    return sorted(
        name
        for name in names
        if THEME_NAME.fullmatch(name) and name not in SHIPPED_THEMES
    )


def theme_urls(
    static_url: Callable[[str], str],
    user_url: Callable[[str], str] | None = None,
    data_dir: Path | None = None,
) -> dict[str, str]:
    """Theme name -> stylesheet URL. User themes are live-only, so the static site passes none."""
    urls = {name: static_url(f"css/themes/{name}.css") for name in SHIPPED_THEMES}
    if user_url is not None and data_dir is not None:
        urls.update({name: user_url(name) for name in user_themes(data_dir)})
    return urls
