from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class WebserverConfig:
    host: str = "localhost"
    port: int = 8080


@dataclass(frozen=True)
class SQLiteConfig:
    type: str = "sqlite"
    data_dir: Path = Path("./data")


@dataclass(frozen=True)
class GalleryConfig:
    name: str
    path: Path
    recursive: bool = False
    default: bool = False


@dataclass(frozen=True)
class SlideshowConfig:
    seconds_per_slide: int = 5
    pan_speed: float = 1.0


@dataclass(frozen=True)
class Config:
    name: str
    webserver: WebserverConfig
    sqlite: SQLiteConfig
    galleries: list[GalleryConfig] = field(default_factory=list)
    slideshow: SlideshowConfig = field(default_factory=SlideshowConfig)


WebConfig = WebserverConfig
SqliteConfig = SQLiteConfig


def _require_mapping(value: Any, field_name: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ConfigError(f"{field_name} must be a mapping")
    return value


def load_config(path: str | Path = "./config.yaml") -> Config:
    config_path = Path(path)
    if not config_path.is_file():
        raise ConfigError(f"Configuration file not found: {config_path}")

    try:
        with config_path.open("r", encoding="utf-8") as stream:
            raw = yaml.safe_load(stream)
    except yaml.YAMLError as exc:
        raise ConfigError(f"Invalid YAML in {config_path}: {exc}") from exc

    root = _require_mapping(raw, "configuration")

    name = root.get("name")
    if not isinstance(name, str) or not name.strip():
        raise ConfigError("name is required and must be a non-empty string")

    web_raw = _require_mapping(root.get("webserver"), "webserver")
    host = web_raw.get("host")
    port = web_raw.get("port")
    if not isinstance(host, str) or not host.strip():
        raise ConfigError("webserver.host is required and must be a non-empty string")
    if not isinstance(port, int) or isinstance(port, bool) or not 1 <= port <= 65535:
        raise ConfigError("webserver.port must be an integer from 1 to 65535")

    sqlite_raw = _require_mapping(root.get("sqlite"), "sqlite")
    sqlite_type = sqlite_raw.get("type")
    data_dir = sqlite_raw.get("data_dir")
    if sqlite_type != "sqlite":
        raise ConfigError("sqlite.type must be 'sqlite'")
    if not isinstance(data_dir, str) or not data_dir.strip():
        raise ConfigError("sqlite.data_dir is required and must be a non-empty string")

    galleries_raw = root.get("galleries")
    if not isinstance(galleries_raw, list):
        raise ConfigError("galleries must be a list")
    galleries: list[GalleryConfig] = []
    for index, gallery_raw in enumerate(galleries_raw):
        gallery = _require_mapping(gallery_raw, f"galleries[{index}]")
        gallery_name = gallery.get("name")
        gallery_path = gallery.get("path")
        recursive = gallery.get("recursive", False)
        default = gallery.get("default", False)
        if not isinstance(gallery_name, str) or not gallery_name.strip():
            raise ConfigError(f"galleries[{index}].name is required")
        if not isinstance(gallery_path, str) or not gallery_path.strip():
            raise ConfigError(f"galleries[{index}].path is required")
        if not isinstance(recursive, bool):
            raise ConfigError(f"galleries[{index}].recursive must be a boolean")
        if not isinstance(default, bool):
            raise ConfigError(f"galleries[{index}].default must be a boolean")
        galleries.append(
            GalleryConfig(
                name=gallery_name,
                path=Path(gallery_path),
                recursive=recursive,
                default=default,
            )
        )

    slideshow_raw = root.get("slideshow", {})
    slideshow = _require_mapping(slideshow_raw, "slideshow")
    seconds = slideshow.get("seconds_per_slide", 5)
    pan_speed = slideshow.get("pan_speed", 1.0)
    if not isinstance(seconds, int) or isinstance(seconds, bool) or seconds <= 0:
        raise ConfigError("slideshow.seconds_per_slide must be a positive integer")
    if (
        not isinstance(pan_speed, (int, float))
        or isinstance(pan_speed, bool)
        or pan_speed <= 0
    ):
        raise ConfigError("slideshow.pan_speed must be a positive number")

    return Config(
        name=name,
        webserver=WebserverConfig(host=host, port=port),
        sqlite=SQLiteConfig(type=sqlite_type, data_dir=Path(data_dir)),
        galleries=galleries,
        slideshow=SlideshowConfig(
            seconds_per_slide=seconds, pan_speed=float(pan_speed)
        ),
    )
