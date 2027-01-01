from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime

from zeitgeister.models import Gallery


@dataclass(frozen=True)
class JournalEntry:
    id: int
    revision: str
    name: str
    action: str
    applied_at: datetime
    user_version: int


class MigrationError(RuntimeError):
    pass


def resulting_version(revision: str, action: str) -> int:
    """Schema `user_version` after `action`; revisions are numbered 0001, 0002, ..."""
    return int(revision) if action == "upgrade" else int(revision) - 1


class Storage(ABC):
    @abstractmethod
    def current_version(self) -> int: ...

    @abstractmethod
    def migrate(self, revision: str = "head") -> None: ...

    @abstractmethod
    def rollback(self, revision: str = "-1") -> None: ...

    @abstractmethod
    def history(self) -> list[JournalEntry]: ...

    @abstractmethod
    def sync_galleries(self, galleries: list[Gallery]) -> None: ...

    @abstractmethod
    def list_galleries(self) -> list[Gallery]: ...

    @abstractmethod
    def close(self) -> None: ...
