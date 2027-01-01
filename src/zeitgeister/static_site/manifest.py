"""Record of the files a build wrote, so later builds change only what differs."""

import json
from dataclasses import dataclass, field
from pathlib import Path

MANIFEST_NAME = ".zeitgeister-manifest.json"
GLOBAL = ""  # owner of files that no single gallery accounts for


@dataclass
class Entry:
    signature: str
    owners: set[str] = field(default_factory=set)


@dataclass
class Manifest:
    entries: dict[str, Entry] = field(default_factory=dict)

    @classmethod
    def path(cls, output: Path) -> Path:
        return output / MANIFEST_NAME

    @classmethod
    def exists(cls, output: Path) -> bool:
        return cls.path(output).is_file()

    @classmethod
    def load(cls, output: Path) -> Manifest:
        try:
            raw = json.loads(cls.path(output).read_text(encoding="utf-8"))
            return cls(
                {
                    name: Entry(value["signature"], set(value["owners"]))
                    for name, value in raw["files"].items()
                }
            )
        except OSError, ValueError, KeyError, TypeError:
            return cls()

    def save(self, output: Path) -> None:
        files = {
            name: {"signature": entry.signature, "owners": sorted(entry.owners)}
            for name, entry in sorted(self.entries.items())
        }
        target = self.path(output)
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(".tmp")
        temporary.write_text(json.dumps({"files": files}, indent=1), encoding="utf-8")
        temporary.replace(target)
