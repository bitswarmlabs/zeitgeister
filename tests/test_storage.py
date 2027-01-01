import shutil

import pytest
from alembic import op
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import func, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from zeitgeister.models import Gallery
from zeitgeister.storage import MigrationError, SqliteStorage
from zeitgeister.storage import sqlite as sqlite_module
from zeitgeister.storage.schema import Base, GalleryRecord, Image, ImageRating, User

SHA = "a" * 64


@pytest.fixture
def storage(tmp_path):
    storage = SqliteStorage(f"sqlite:///{tmp_path}/db/test.db")
    storage.migrate()
    yield storage
    storage.close()


@pytest.fixture
def second_revision(tmp_path, monkeypatch):
    """Add a 0002 revision, with the given upgrade body, to a copy of the scripts."""

    def add(body: str) -> None:
        scripts = tmp_path / "migrations"
        shutil.copytree(sqlite_module.MIGRATIONS_DIR, scripts)
        (scripts / "versions" / "0002_test.py").write_text(
            '"""test"""\n'
            "import sqlalchemy as sa\n"
            "from alembic import op\n"
            "revision = '0002'\n"
            "down_revision = '0001'\n"
            f"def upgrade():\n    {body}\n"
        )
        monkeypatch.setattr(sqlite_module, "MIGRATIONS_DIR", scripts)

    return add


def _pragma_version(storage) -> int:
    with storage.engine.connect() as connection:
        return connection.exec_driver_sql("PRAGMA user_version").scalar_one()


def test_migrations_match_orm_and_seed_users(storage):
    with storage.engine.connect() as connection:
        context = MigrationContext.configure(connection)
        differences = [
            diff
            for diff in compare_metadata(context, Base.metadata)
            # The journal is deliberately outside the ORM.
            if not (diff[0] == "remove_table" and diff[1].name == "migrations")
        ]
    with Session(storage.engine) as session:
        users = session.execute(select(User.id, User.username).order_by(User.id))
        assert users.all() == [(0, "anonymous"), (1, "admin")]
    assert differences == []


def test_journal_records_versions_for_upgrade_and_rollback(storage):
    storage.migrate()  # already current: nothing new is journaled
    assert storage.current_version() == _pragma_version(storage) == 1

    storage.rollback()

    assert not inspect(storage.engine).has_table("images")
    assert [(e.action, e.user_version) for e in storage.history()] == [
        ("upgrade", 1),
        ("downgrade", 0),
    ]
    assert _pragma_version(storage) == 0


def test_pending_migration_increments_version(storage, second_revision):
    second_revision("op.create_table('extra', sa.Column('id', sa.Integer))")

    storage.migrate()

    assert storage.current_version() == _pragma_version(storage) == 2


def test_failed_migration_is_logged_and_rolled_back(storage, second_revision, caplog):
    second_revision(
        "op.create_table('extra', sa.Column('id', sa.Integer)); op.execute('NOT SQL')"
    )

    with pytest.raises(MigrationError, match="user_version 1"):
        storage.migrate()

    assert "Migration failed" in caplog.text
    assert not inspect(storage.engine).has_table("extra")
    assert storage.current_version() == _pragma_version(storage) == 1


def test_database_newer_than_application_is_refused(
    storage, second_revision, monkeypatch
):
    original = sqlite_module.MIGRATIONS_DIR
    second_revision("pass")
    storage.migrate()
    monkeypatch.setattr(sqlite_module, "MIGRATIONS_DIR", original)

    with pytest.raises(MigrationError, match="newer than this application"):
        storage.migrate()


def test_unversioned_journal_is_backfilled(storage):
    with storage.engine.begin() as connection:
        connection.exec_driver_sql("ALTER TABLE migrations DROP COLUMN user_version")
        connection.exec_driver_sql("PRAGMA user_version = 0")

    storage.migrate()

    assert [e.user_version for e in storage.history()] == [1]
    assert _pragma_version(storage) == 1


def test_failed_migration_leaves_no_partial_schema(tmp_path, monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(op, "create_index", fail)
    storage = SqliteStorage(f"sqlite:///{tmp_path}/test.db")

    with pytest.raises(MigrationError):
        storage.migrate()

    tables = set(inspect(storage.engine).get_table_names())
    assert tables <= {"migrations", "alembic_version"}
    assert storage.history() == []
    storage.close()


def test_sync_galleries_updates_and_deactivates(storage, tmp_path):
    first = Gallery(name="A", path=tmp_path)
    second = Gallery(name="B", path=tmp_path)
    storage.sync_galleries([first, second])
    storage.sync_galleries([first.model_copy(update={"recursive": True})])

    assert [(g.name, g.recursive) for g in storage.list_galleries()] == [("A", True)]
    with Session(storage.engine) as session:
        assert session.scalar(select(func.count(GalleryRecord.id))) == 2


def test_rating_outlives_its_image_row(storage, tmp_path):
    storage.sync_galleries([Gallery(name="A", path=tmp_path)])
    with Session(storage.engine) as session, session.begin():
        image = Image(gallery_id=1, file_path="cat.jpg", sha256=SHA)
        session.add(image)
        session.flush()
        session.add(
            ImageRating(user_id=1, image_id=image.id, image_sha256=SHA, rating=5)
        )
        session.flush()
        session.delete(image)

    with Session(storage.engine) as session:
        rating = session.scalars(select(ImageRating)).one()
        assert (rating.image_id, rating.image_sha256, rating.rating) == (None, SHA, 5)


def test_rating_out_of_range_is_rejected(storage):
    with pytest.raises(IntegrityError), Session(storage.engine) as session:
        session.add(ImageRating(user_id=1, image_sha256=SHA, rating=6))
        session.commit()
