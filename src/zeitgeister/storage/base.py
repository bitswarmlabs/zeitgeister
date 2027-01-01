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


class Storage(ABC):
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
