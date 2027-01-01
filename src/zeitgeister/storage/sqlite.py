from datetime import datetime
from pathlib import Path

from alembic import command
from alembic.config import Config as AlembicConfig
from sqlalchemy import Engine, create_engine, event, inspect, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from zeitgeister.models import Gallery
from zeitgeister.storage.base import JournalEntry, Storage
from zeitgeister.storage.schema import GalleryRecord

MIGRATIONS_DIR = Path(__file__).parent / "migrations"


def _engine(url: str, *, foreign_keys: bool) -> Engine:
    engine = create_engine(url)

    # pysqlite skips BEGIN before DDL; issue it ourselves so migrations are atomic.
    @event.listens_for(engine, "connect")
    def _connect(dbapi_connection, _record) -> None:
        dbapi_connection.isolation_level = None
        state = "ON" if foreign_keys else "OFF"
        dbapi_connection.execute(f"PRAGMA foreign_keys={state}")

    @event.listens_for(engine, "begin")
    def _begin(connection) -> None:
        connection.exec_driver_sql("BEGIN")

    return engine


class SqliteStorage(Storage):
    def __init__(self, database_url: str) -> None:
        self.database_url = database_url
        self.database_path = Path(make_url(database_url).database)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.engine = _engine(database_url, foreign_keys=True)

    def _alembic(self, operation, revision: str) -> None:
        config = AlembicConfig()
        config.set_main_option("script_location", str(MIGRATIONS_DIR))
        # Table rebuilds during a migration must not trigger cascades.
        engine = _engine(self.database_url, foreign_keys=False)
        try:
            with engine.connect() as connection:
                config.attributes["connection"] = connection
                operation(config, revision)
        finally:
            engine.dispose()

    def migrate(self, revision: str = "head") -> None:
        self._alembic(command.upgrade, revision)

    def rollback(self, revision: str = "-1") -> None:
        self._alembic(command.downgrade, revision)

    def history(self) -> list[JournalEntry]:
        if not inspect(self.engine).has_table("migrations"):
            return []
        query = text(
            "SELECT id, revision, name, action, applied_at FROM migrations ORDER BY id"
        )
        with self.engine.connect() as connection:
            return [
                JournalEntry(
                    id=row.id,
                    revision=row.revision,
                    name=row.name,
                    action=row.action,
                    applied_at=datetime.fromisoformat(row.applied_at),
                )
                for row in connection.execute(query)
            ]

    def sync_galleries(self, galleries: list[Gallery]) -> None:
        with Session(self.engine) as session, session.begin():
            records = {
                record.name: record for record in session.scalars(select(GalleryRecord))
            }
            for record in records.values():
                record.active = False
            for gallery in galleries:
                record = records.get(gallery.name)
                if record is None:
                    record = GalleryRecord(name=gallery.name)
                    session.add(record)
                record.path = str(gallery.path)
                record.recursive = gallery.recursive
                record.is_default = gallery.default
                record.active = True

    def list_galleries(self) -> list[Gallery]:
        query = (
            select(GalleryRecord).where(GalleryRecord.active).order_by(GalleryRecord.id)
        )
        with Session(self.engine) as session:
            # Stored rows were validated on the way in; a folder may since have gone.
            return [
                Gallery.model_construct(
                    name=record.name,
                    path=Path(record.path),
                    recursive=record.recursive,
                    default=record.is_default,
                )
                for record in session.scalars(query)
            ]

    def close(self) -> None:
        self.engine.dispose()
