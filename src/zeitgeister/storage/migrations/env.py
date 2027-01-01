"""Alembic environment. Every applied or reverted revision is journaled."""

from typing import Any

import sqlalchemy as sa
from alembic import context

from zeitgeister.storage.base import resulting_version
from zeitgeister.storage.schema import utcnow

# Not part of any revision, so the journal survives a downgrade to base.
journal = sa.Table(
    "migrations",
    sa.MetaData(),
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("revision", sa.String, nullable=False),
    sa.Column("name", sa.String, nullable=False),
    sa.Column("action", sa.String, nullable=False),
    sa.Column("applied_at", sa.DateTime, nullable=False),
    sa.Column("user_version", sa.Integer, nullable=False, server_default="0"),
)


def set_user_version(connection: sa.Connection, version: int) -> None:
    connection.exec_driver_sql(f"PRAGMA user_version = {int(version)}")


def prepare_journal(connection: sa.Connection) -> None:
    journal.create(connection, checkfirst=True)
    columns = sa.inspect(connection).get_columns(journal.name)
    if any(column["name"] == "user_version" for column in columns):
        return

    # Journals written before versioning: add the column and backfill it.
    connection.exec_driver_sql(
        "ALTER TABLE migrations ADD COLUMN user_version INTEGER NOT NULL DEFAULT 0"
    )
    query = sa.select(journal.c.id, journal.c.revision, journal.c.action)
    for row in connection.execute(query.order_by(journal.c.id)).all():
        version = resulting_version(row.revision, row.action)
        connection.execute(
            journal.update().where(journal.c.id == row.id).values(user_version=version)
        )
        set_user_version(connection, version)


def record(ctx: Any, step: Any, **_: Any) -> None:
    revision = step.up_revision
    action = "upgrade" if step.is_upgrade else "downgrade"
    version = resulting_version(revision.revision, action)
    ctx.connection.execute(
        journal.insert().values(
            revision=revision.revision,
            name=revision.doc,
            action=action,
            applied_at=utcnow(),
            user_version=version,
        )
    )
    set_user_version(ctx.connection, version)


def run() -> None:
    connection = context.config.attributes["connection"]
    with connection.begin():
        prepare_journal(connection)
    context.configure(
        connection=connection,
        transactional_ddl=True,
        transaction_per_migration=True,
        render_as_batch=True,
        on_version_apply=record,
    )
    with context.begin_transaction():
        context.run_migrations()


run()
