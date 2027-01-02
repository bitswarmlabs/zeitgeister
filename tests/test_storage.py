import shutil

import pytest
from alembic import op
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import func, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from zeitgeister.models import Gallery, ViewSettings
from zeitgeister.storage import MigrationError, SqliteStorage
from zeitgeister.storage import sqlite as sqlite_module
from zeitgeister.storage.schema import (
    Base,
    GalleryRecord,
    Image,
    ImageRating,
    Media,
    User,
    Video,
)

SHA = "a" * 64


@pytest.fixture
def storage(tmp_path):
    storage = SqliteStorage(f"sqlite:///{tmp_path}/db/test.db")
    storage.migrate()
    yield storage
    storage.close()


@pytest.fixture
def next_revision(tmp_path, monkeypatch):
    """Add a 0013 revision, with the given upgrade body, to a copy of the scripts."""

    def add(body: str) -> None:
        scripts = tmp_path / "migrations"
        shutil.copytree(sqlite_module.MIGRATIONS_DIR, scripts)
        (scripts / "versions" / "0013_test.py").write_text(
            '"""test"""\n'
            "import sqlalchemy as sa\n"
            "from alembic import op\n"
            "revision = '0013'\n"
            "down_revision = '0012'\n"
            f"def upgrade():\n    {body}\n"
        )
        monkeypatch.setattr(sqlite_module, "MIGRATIONS_DIR", scripts)

    return add


def _pragma_version(storage) -> int:
    with storage.engine.connect() as connection:
        return connection.exec_driver_sql("PRAGMA user_version").scalar_one()


def _schema_differences(storage) -> list:
    with storage.engine.connect() as connection:
        context = MigrationContext.configure(connection)
        return [
            diff
            for diff in compare_metadata(context, Base.metadata)
            # The journal is deliberately outside the ORM.
            if not (diff[0] == "remove_table" and diff[1].name == "migrations")
        ]


def test_migrations_match_orm_and_seed_users(storage):
    with Session(storage.engine) as session:
        users = session.execute(select(User.id, User.username).order_by(User.id))
        assert users.all() == [(0, "anonymous"), (1, "admin")]
    assert _schema_differences(storage) == []


def test_journal_records_versions_for_upgrade_and_rollback(storage):
    storage.migrate()  # already current: nothing new is journaled
    assert storage.current_version() == _pragma_version(storage) == 12

    storage.rollback("0001")

    assert not inspect(storage.engine).has_table("media")
    assert [(e.action, e.user_version) for e in storage.history()] == [
        ("upgrade", 1),
        ("upgrade", 2),
        ("upgrade", 3),
        ("upgrade", 4),
        ("upgrade", 5),
        ("upgrade", 6),
        ("upgrade", 7),
        ("upgrade", 8),
        ("upgrade", 9),
        ("upgrade", 10),
        ("upgrade", 11),
        ("upgrade", 12),
        ("downgrade", 11),
        ("downgrade", 10),
        ("downgrade", 9),
        ("downgrade", 8),
        ("downgrade", 7),
        ("downgrade", 6),
        ("downgrade", 5),
        ("downgrade", 4),
        ("downgrade", 3),
        ("downgrade", 2),
        ("downgrade", 1),
    ]
    assert _pragma_version(storage) == 1


def test_cover_migration_keeps_galleries_both_ways(tmp_path):
    storage = SqliteStorage(f"sqlite:///{tmp_path}/test.db")
    storage.migrate("0002")
    with storage.engine.begin() as connection:
        connection.exec_driver_sql(
            "INSERT INTO galleries VALUES (1, 'A', '/a', 0, 0, 1, '2026-01-01')"
        )

    storage.migrate("0003")
    with storage.engine.connect() as connection:
        query = "SELECT cover_sha256 FROM galleries WHERE id = 1"
        assert connection.exec_driver_sql(query).scalar_one() is None

    storage.rollback()
    columns = {c["name"] for c in inspect(storage.engine).get_columns("galleries")}
    assert "cover_sha256" not in columns
    with storage.engine.connect() as connection:
        rows = connection.exec_driver_sql("SELECT id, name FROM galleries").all()
    assert rows == [(1, "A")]
    storage.close()


def test_view_settings_migration_keeps_data_both_ways(tmp_path):
    storage = SqliteStorage(f"sqlite:///{tmp_path}/test.db")
    storage.migrate("0003")
    with storage.engine.begin() as connection:
        connection.exec_driver_sql(
            "INSERT INTO galleries VALUES (1, 'A', '/a', 0, 0, 1, '2026-01-01', NULL)"
        )

    storage.migrate()
    storage.set_view_settings("A", ViewSettings(min_rating=3), 1)
    storage.sync_galleries([])
    storage.sync_galleries([Gallery(name="A", path=tmp_path)])
    assert storage.get_view_settings("A", 1).min_rating == 3

    storage.rollback("0003")
    assert not inspect(storage.engine).has_table("view_settings")
    with storage.engine.connect() as connection:
        names = connection.exec_driver_sql("SELECT name FROM galleries").scalars()
        assert names.all() == ["A"]
    storage.close()


def test_media_migration_keeps_data_both_ways(tmp_path):
    storage = SqliteStorage(f"sqlite:///{tmp_path}/test.db")
    storage.migrate("0001")
    with storage.engine.begin() as connection:
        for statement in (
            "INSERT INTO galleries VALUES (1, 'A', '/a', 0, 0, 1, '2026-01-01')",
            (
                f"INSERT INTO images VALUES (7, 1, 'x/cat.PNG', '{SHA}', "
                """'{"k": 1}', '2026-01-01', '2026-01-01')"""
            ),
            (
                "INSERT INTO image_ratings VALUES "
                f"(1, 1, 7, '{SHA}', 4, 1, '2026-01-01', '2026-01-01')"
            ),
        ):
            connection.exec_driver_sql(statement)

    storage.migrate()

    with Session(storage.engine) as session:
        media = session.get(Media, 7)
        assert (media.type, media.file_path, media.mime_type, media.uid) == (
            "image",
            "x/cat.PNG",
            "image/png",
            1,
        )
        assert (media.size, media.mtime_ns) == (0, 0)
        assert session.get(Image, 7).image_metadata == {"k": 1}
        assert session.scalars(select(ImageRating)).one().media_id == 7

    with Session(storage.engine) as session, session.begin():
        video = Media(
            gid=1,
            type="video",
            file_path="v.mp4",
            mime_type="video/mp4",
            size=1,
            mtime_ns=1,
            sha256="b" * 64,
        )
        session.add(video)
        session.flush()
        session.add(Video(mid=video.mid))
        session.add(
            ImageRating(user_id=1, media_id=video.mid, image_sha256="b" * 64, rating=2)
        )

    storage.rollback("0001")

    with storage.engine.connect() as connection:
        images = connection.exec_driver_sql(
            "SELECT id, gallery_id, file_path, sha256, metadata FROM images"
        ).all()
        links = connection.exec_driver_sql(
            "SELECT image_id, rating FROM image_ratings ORDER BY id"
        ).all()
        broken = connection.exec_driver_sql("PRAGMA foreign_key_check").all()
    assert images == [(7, 1, "x/cat.PNG", SHA, '{"k": 1}')]
    assert links == [(7, 4), (None, 2)]
    assert broken == []

    storage.migrate()
    assert _schema_differences(storage) == []
    storage.close()


def test_pending_migration_increments_version(storage, next_revision):
    next_revision("op.create_table('extra', sa.Column('id', sa.Integer))")

    storage.migrate()

    assert storage.current_version() == _pragma_version(storage) == 13


def test_failed_migration_is_logged_and_rolled_back(storage, next_revision, caplog):
    next_revision(
        "op.create_table('extra', sa.Column('id', sa.Integer)); op.execute('NOT SQL')"
    )

    with pytest.raises(MigrationError, match="user_version 12"):
        storage.migrate()

    assert "Migration failed" in caplog.text
    assert not inspect(storage.engine).has_table("extra")
    assert storage.current_version() == _pragma_version(storage) == 12


def test_database_newer_than_application_is_refused(
    storage, next_revision, monkeypatch
):
    original = sqlite_module.MIGRATIONS_DIR
    next_revision("pass")
    storage.migrate()
    monkeypatch.setattr(sqlite_module, "MIGRATIONS_DIR", original)

    with pytest.raises(MigrationError, match="newer than this application"):
        storage.migrate()


def test_unversioned_journal_is_backfilled(storage):
    with storage.engine.begin() as connection:
        connection.exec_driver_sql("ALTER TABLE migrations DROP COLUMN user_version")
        connection.exec_driver_sql("PRAGMA user_version = 0")

    storage.migrate()

    assert [e.user_version for e in storage.history()] == [
        1,
        2,
        3,
        4,
        5,
        6,
        7,
        8,
        9,
        10,
        11,
        12,
    ]
    assert _pragma_version(storage) == 12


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


def test_rating_outlives_its_media_row(storage, tmp_path):
    storage.sync_galleries([Gallery(name="A", path=tmp_path)])
    with Session(storage.engine) as session, session.begin():
        media = Media(
            gid=1,
            type="image",
            file_path="cat.jpg",
            mime_type="image/jpeg",
            size=1,
            mtime_ns=1,
            sha256=SHA,
        )
        session.add(media)
        session.flush()
        session.add(Image(mid=media.mid))
        session.add(
            ImageRating(user_id=1, media_id=media.mid, image_sha256=SHA, rating=5)
        )
        session.flush()
        session.delete(media)

    with Session(storage.engine) as session:
        rating = session.scalars(select(ImageRating)).one()
        assert (rating.media_id, rating.image_sha256, rating.rating) == (None, SHA, 5)
        assert session.scalar(select(func.count(Image.mid))) == 0


def test_rating_out_of_range_is_rejected(storage):
    with pytest.raises(IntegrityError), Session(storage.engine) as session:
        session.add(ImageRating(user_id=1, image_sha256=SHA, rating=6))
        session.commit()


def test_cover_migration_moves_choice_to_directory(tmp_path):
    storage = SqliteStorage(f"sqlite:///{tmp_path}/test.db")
    storage.migrate("0006")
    with storage.engine.begin() as connection:
        connection.exec_driver_sql(
            "INSERT INTO galleries (id, name, path, recursive, is_default, active, "
            f"created_at, cover_sha256) VALUES (1, 'A', '/a/', 0, 0, 1, '2026-01-01', '{SHA}')"
        )

    storage.migrate()
    assert storage.covers("A") == {"": SHA}

    storage.rollback("0006")
    with storage.engine.connect() as connection:
        query = "SELECT cover_sha256 FROM galleries WHERE id = 1"
        assert connection.exec_driver_sql(query).scalar_one() == SHA
    storage.close()
