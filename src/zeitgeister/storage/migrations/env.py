"""Alembic environment. Every applied or reverted revision is journaled."""

from typing import Any

import sqlalchemy as sa
from alembic import context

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
)


def record(ctx: Any, step: Any, **_: Any) -> None:
    revision = step.up_revision
    ctx.connection.execute(
        journal.insert().values(
            revision=revision.revision,
            name=revision.doc,
            action="upgrade" if step.is_upgrade else "downgrade",
            applied_at=utcnow(),
        )
    )


def run() -> None:
    connection = context.config.attributes["connection"]
    with connection.begin():
        journal.create(connection, checkfirst=True)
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
