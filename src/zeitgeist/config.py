from dataclasses import dataclass, field
from pathlib import Path

import yaml


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class Root:
    name: str
    path: Path


@dataclass(frozen=True)
class Config:
    roots: list[Root]
    data_dir: Path
    host: str = "127.0.0.1"
    port: int = 8000
    seconds_per_image: float = 8.0
    extensions: frozenset[str] = field(
        default_factory=lambda: frozenset({".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp"})
    )


def load_config(path: str | Path) -> Config:
    path = Path(path)
    try:
        raw = yaml.safe_load(path.read_text()) or {}
    except OSError as e:
        raise ConfigError(f"cannot read config {path}: {e}") from e
    except yaml.YAMLError as e:
        raise ConfigError(f"invalid YAML in {path}: {e}") from e
    if not isinstance(raw, dict):
        raise ConfigError("config must be a mapping")

    base = path.parent
    roots = []
    seen = set()
    for entry in raw.get("roots") or []:
        if not isinstance(entry, dict) or "path" not in entry:
            raise ConfigError("each root needs a 'path'")
        p = Path(entry["path"]).expanduser()
        if not p.is_absolute():
            p = base / p
        p = p.resolve()
        name = str(entry.get("name") or p.name)
        if name in seen:
            raise ConfigError(f"duplicate root name: {name}")
        seen.add(name)
        roots.append(Root(name, p))
    if not roots:
        raise ConfigError("config must define at least one root")

    data_dir = Path(raw.get("data_dir", "./data")).expanduser()
    if not data_dir.is_absolute():
        data_dir = base / data_dir
    slideshow = raw.get("slideshow") or {}
    return Config(
        roots=roots,
        data_dir=data_dir.resolve(),
        host=str(raw.get("host", "127.0.0.1")),
        port=int(raw.get("port", 8000)),
        seconds_per_image=float(slideshow.get("seconds_per_image", 8)),
    )
