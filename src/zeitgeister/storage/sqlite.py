import logging
from datetime import datetime
from pathlib import Path

from alembic import command
from alembic.config import Config as AlembicConfig
from alembic.script import ScriptDirectory
from alembic.util import CommandError
from sqlalchemy import Engine, create_engine, event, inspect, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from zeitgeister.models import Gallery
from zeitgeister.storage.base import (
    JournalEntry,
    MigrationError,
    Storage,
    resulting_version,
)
from zeitgeister.storage.schema import GalleryRecord

MIGRATIONS_DIR = Path(__file__).parent / "migrations"

logger = logging.getLogger(__name__)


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

    def _alembic_config(self) -> AlembicConfig:
        config = AlembicConfig()
        config.set_main_option("script_location", str(MIGRATIONS_DIR))
        return config

    def _alembic(self, operation, revision: str) -> None:
        config = self._alembic_config()
        # Table rebuilds during a migration must not trigger cascades.
        engine = _engine(self.database_url, foreign_keys=False)
        try:
            with engine.connect() as connection:
                config.attributes["connection"] = connection
                operation(config, revision)
        except CommandError:
            raise
        except Exception as exc:
            # Each migration is its own transaction, so the failed one left no trace.
            message = (
                f"Migration failed; database is at user_version "
                f"{self.current_version()}: {exc}"
            )
            logger.exception(message)
            raise MigrationError(message) from exc
        finally:
            engine.dispose()

    def current_version(self) -> int:
        entries = self.history()
        return entries[-1].user_version if entries else 0

    def migrate(self, revision: str = "head") -> None:
        current = self.current_version()
        head = ScriptDirectory.from_config(self._alembic_config()).get_current_head()
        latest = int(head)
        if current > latest:
            message = (
                f"Database user_version {current} is newer than this application "
                f"supports ({latest}); upgrade zeitgeister"
            )
            logger.error(message)
            raise MigrationError(message)
        if current < latest:
            logger.info("Migrating database from user_version %s", current)
        self._alembic(command.upgrade, revision)

    def rollback(self, revision: str = "-1") -> None:
        self._alembic(command.downgrade, revision)

    def history(self) -> list[JournalEntry]:
        if not inspect(self.engine).has_table("migrations"):
            return []
        query = text("SELECT * FROM migrations ORDER BY id")
        with self.engine.connect() as connection:
            return [
                JournalEntry(
                    id=row["id"],
                    revision=row["revision"],
                    name=row["name"],
                    action=row["action"],
                    applied_at=datetime.fromisoformat(row["applied_at"]),
                    # Absent until an older journal has been upgraded.
                    user_version=row.get(
                        "user_version",
                        resulting_version(row["revision"], row["action"]),
                    ),
                )
                for row in connection.execute(query).mappings()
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
