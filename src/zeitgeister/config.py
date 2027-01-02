import logging
import os
from pathlib import Path
from typing import Literal, Self

import yaml
from pydantic import (
    Field,
    StrictBool,
    ValidationError,
    field_validator,
    model_validator,
)
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

from zeitgeister.cache import MediaCache
from zeitgeister.models import (
    DEFAULT_SECTION,
    Gallery,
    Model,
    NonEmptyStr,
    Section,
)

DEFAULT_DATABASE_URL = "sqlite:////data/zeitgeister.db"
DEFAULT_DATA_DIR = Path("/data")

logger = logging.getLogger(__name__)


class ConfigError(ValueError):
    pass


def _default_host() -> str:
    # The container image sets this so it is reachable without a config file.
    return os.environ.get("ZEITGEISTER_HOST") or "localhost"


class WebserverConfig(Model):
    host: NonEmptyStr = Field(default_factory=_default_host)
    port: int = Field(default=8080, ge=1, le=65535, strict=True)


class SlideshowConfig(Model):
    seconds_per_slide: int = Field(default=5, gt=0, strict=True)
    pan_speed: float = Field(default=1.0, gt=0, strict=True)
    max_zoom: float = Field(default=1.25, ge=1, strict=True)
    transition_seconds: float = Field(default=1.0, ge=0, strict=True)
    shuffle: StrictBool = False
    include_videos: StrictBool = True
    loop: StrictBool = True

    @model_validator(mode="after")
    def _transition_shorter_than_slide(self) -> Self:
        if self.transition_seconds >= self.seconds_per_slide:
            raise ValueError("transition_seconds must be less than seconds_per_slide")
        return self


# These move into the theme once theming exists.
class ThumbnailConfig(Model):
    max_width: int = Field(default=320, gt=0, strict=True)
    max_height: int = Field(default=320, gt=0, strict=True)
    quality: int = Field(default=80, ge=1, le=100, strict=True)


class StaticConfig(Model):
    output_dir: Path | None = None  # default: <data_dir>/site
    media: Literal["copy", "link", "skip"] = "copy"
    rebuild_delay_seconds: float = Field(default=5.0, ge=0, strict=True)


class CacheConfig(Model):
    enabled: StrictBool = False
    dir: Path | None = None  # required when enabled


class Config(Model):
    name: NonEmptyStr = "My Galleries"
    webserver: WebserverConfig = Field(default_factory=WebserverConfig)
    database_url: str = DEFAULT_DATABASE_URL
    data_dir: Path = DEFAULT_DATA_DIR
    galleries: list[Gallery] = Field(default_factory=list)
    sections: list[Section] = Field(default_factory=list)
    slideshow: SlideshowConfig = SlideshowConfig()
    thumbnails: ThumbnailConfig = ThumbnailConfig()
    static: StaticConfig = StaticConfig()
    cache: CacheConfig = CacheConfig()

    @property
    def static_output_dir(self) -> Path:
        return self.static.output_dir or self.data_dir / "site"

    @property
    def effective_sections(self) -> list[Section]:
        """The configured sections, plus a "Default" one if none is marked default."""
        if any(section.is_default for section in self.sections):
            return list(self.sections)
        return [*self.sections, DEFAULT_SECTION]

    def section_ids(self, gallery: Gallery) -> list[str]:
        """The sections a gallery is in; without a `sections` list, the default one."""
        if gallery.sections is not None:
            return list(gallery.sections)
        return [next(s.id for s in self.effective_sections if s.is_default)]

    @field_validator("database_url")
    @classmethod
    def _sqlite_file_url(cls, value: str) -> str:
        try:
            url = make_url(value)
        except ArgumentError as exc:
            raise ValueError("not a valid database URL") from exc
        if url.drivername not in {"sqlite", "sqlite+pysqlite"}:
            raise ValueError("only sqlite URLs are supported")
        if url.database in (None, "", ":memory:"):
            raise ValueError("must name a database file, e.g. sqlite:///./data/z.db")
        return value

    @field_validator("galleries")
    @classmethod
    def _unique_gallery_names(cls, value: list[Gallery]) -> list[Gallery]:
        names = [gallery.name for gallery in value]
        duplicates = sorted({name for name in names if names.count(name) > 1})
        if duplicates:
            raise ValueError(f"duplicate gallery names: {', '.join(duplicates)}")
        titles = [gallery.title for gallery in value]
        duplicates = sorted({title for title in titles if titles.count(title) > 1})
        if duplicates:
            raise ValueError(
                f"duplicate gallery display names: {', '.join(duplicates)}"
            )
        defaults = [gallery.name for gallery in value if gallery.default]
        if len(defaults) > 1:
            raise ValueError(
                f"only one gallery may be the default, got: {', '.join(defaults)}"
            )
        return value

    @field_validator("sections")
    @classmethod
    def _valid_sections(cls, value: list[Section]) -> list[Section]:
        for label, values in (
            ("ids", [s.id for s in value]),
            ("names", [s.name.lower() for s in value]),
        ):
            duplicates = sorted({v for v in values if values.count(v) > 1})
            if duplicates:
                raise ValueError(f"duplicate section {label}: {', '.join(duplicates)}")
        defaults = [s.id for s in value if s.is_default]
        if len(defaults) > 1:
            raise ValueError(
                f"only one section may be the default, got: {', '.join(defaults)}"
            )
        if not defaults and any(s.id == DEFAULT_SECTION.id for s in value):
            raise ValueError(
                f"section {DEFAULT_SECTION.id!r} must have is_default: true "
                "(or mark another section as the default)"
            )
        return value

    @model_validator(mode="after")
    def _galleries_name_known_sections(self) -> Self:
        known = {section.id for section in self.effective_sections}
        for gallery in self.galleries:
            unknown = [s for s in gallery.sections or [] if s not in known]
            if unknown:
                raise ValueError(
                    f"gallery {gallery.name!r} names unknown sections: "
                    f"{', '.join(unknown)}"
                )
        return self

    @model_validator(mode="after")
    def _valid_slideshow_overrides(self) -> Self:
        for gallery in self.galleries:
            try:
                effective_slideshow(self.slideshow, gallery)
            except ValidationError as exc:
                problems = "; ".join(error["msg"] for error in exc.errors())
                raise ValueError(
                    f"gallery {gallery.name!r} slideshow: {problems}"
                ) from exc
        return self

    @model_validator(mode="after")
    def _generated_data_outside_galleries(self) -> Self:
        generated = {
            "database_url": Path(make_url(self.database_url).database).resolve(),
            "data_dir": self.data_dir.resolve(),
            "static.output_dir": self.static_output_dir.resolve(),
        }
        for gallery in self.galleries:
            root = gallery.path.resolve()
            for key, path in generated.items():
                if path.is_relative_to(root):
                    raise ValueError(
                        f"{key} must not be inside gallery {gallery.name!r}"
                    )
        return self

    @model_validator(mode="after")
    def _cache_is_separate(self) -> Self:
        if self.cache.dir is None:
            if self.cache.enabled:
                raise ValueError("cache.dir is required when cache.enabled is true")
            return self
        directory = self.cache.dir.resolve()
        for gallery in self.galleries:
            root = gallery.path.resolve()
            if directory.is_relative_to(root) or root.is_relative_to(directory):
                raise ValueError(
                    f"cache.dir must not contain or be inside gallery {gallery.name!r}"
                )
        site = self.static_output_dir.resolve()
        if directory.is_relative_to(site) or site.is_relative_to(directory):
            raise ValueError("cache.dir must not overlap static.output_dir")
        return self

    def media_cache(self) -> MediaCache | None:
        """The media cache, or None when caching is off (then anything left in its directory is cleared)."""
        if self.cache.dir is None:
            return None
        cache = MediaCache(self.cache.dir, self.galleries)
        if self.cache.enabled:
            return cache
        cache.clear()
        return None


def effective_slideshow(defaults: SlideshowConfig, gallery: Gallery) -> SlideshowConfig:
    """The global slideshow settings with a gallery's own values laid over them."""
    overrides = (
        gallery.slideshow.model_dump(exclude_none=True) if gallery.slideshow else {}
    )
    return SlideshowConfig.model_validate({**defaults.model_dump(), **overrides})


def load_config(path: str | Path = "./config.yaml") -> Config:
    """Load the YAML file; a missing or empty one gives the defaults."""
    config_path = Path(path)
    raw = None
    if not config_path.exists():
        logger.warning("No configuration file at %s; using defaults", config_path)
    elif not config_path.is_file():
        raise ConfigError(f"Configuration path is not a file: {config_path}")
    else:
        try:
            with config_path.open("r", encoding="utf-8") as stream:
                raw = yaml.safe_load(stream)
        except yaml.YAMLError as exc:
            raise ConfigError(f"Invalid YAML in {config_path}: {exc}") from exc

    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise ConfigError("configuration must be a mapping")

    try:
        return Config.model_validate(raw)
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(map(str, error['loc']))}: {error['msg']}"
            for error in exc.errors()
        )
        raise ConfigError(f"Invalid configuration: {problems}") from exc
