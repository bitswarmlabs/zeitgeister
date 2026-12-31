import sqlite3
from abc import ABC, abstractmethod
from pathlib import Path


class Storage(ABC):
    @abstractmethod
    def close(self) -> None:
        pass


class SqliteStorage(Storage):
    def __init__(self, data_dir: str | Path) -> None:
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.database_path = self.data_dir / "zeitgeister.db"
        self.connection = sqlite3.connect(self.database_path)

    def close(self) -> None:
        self.connection.close()
