"""Themes: the shipped ones, and user CSS files in `<data_dir>/themes/`."""

import re
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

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


class LookSettings(BaseModel):
    """A theme and colour filter as the browser keeps them; the bounds match the Look panel's sliders."""

    model_config = ConfigDict(extra="forbid")

    theme: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]*$", max_length=64)] = ""
    preset: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]+$", max_length=32)] = "none"
    gray: Annotated[float, Field(ge=0, le=1)] = 0
    sepia: Annotated[float, Field(ge=0, le=1)] = 0
    temperature: Annotated[float, Field(ge=-1, le=1)] = 0
    brightness: Annotated[float, Field(ge=0.5, le=1.5)] = 1
    contrast: Annotated[float, Field(ge=0.5, le=1.5)] = 1
    saturate: Annotated[float, Field(ge=0, le=2)] = 1
    hue: Annotated[float, Field(ge=-180, le=180)] = 0
    invert: Annotated[float, Field(ge=0, le=1)] = 0
    overlayColor: Annotated[str, Field(pattern=r"^#[0-9a-fA-F]{6}$")] = "#000000"
    overlayBlend: Literal["multiply", "screen", "overlay", "soft-light"] = "multiply"
    overlayStrength: Annotated[float, Field(ge=0, le=1)] = 0
