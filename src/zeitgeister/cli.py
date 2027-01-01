import logging
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import click
from alembic.util import CommandError
from sqlalchemy.exc import SQLAlchemyError

from zeitgeister.config import Config, load_config
from zeitgeister.storage import MigrationError, SqliteStorage, Storage
from zeitgeister.web import create_app
from zeitgeister.web.logging import QuietProbeRequestHandler


@click.group()
@click.option(
    "--config", "config_path", default="./config.yaml", type=click.Path(path_type=Path)
)
@click.pass_context
def main(context: click.Context, config_path: Path) -> None:
    _configure_logging()
    context.ensure_object(dict)
    context.obj["config_path"] = config_path


def _configure_logging() -> None:
    # Only our own logger, so Werkzeug keeps its default access log.
    logger = logging.getLogger("zeitgeister")
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
    logger.handlers = [handler]
    logger.setLevel(logging.INFO)


def _load(context: click.Context) -> Config:
    try:
        return load_config(context.find_root().obj["config_path"])
    except ValueError as exc:
        raise click.ClickException(str(exc)) from exc


@contextmanager
def _storage(config: Config) -> Iterator[Storage]:
    try:
        storage = SqliteStorage(config.database_url)
        try:
            yield storage
        finally:
            storage.close()
    except MigrationError as exc:
        raise click.ClickException(str(exc)) from exc
    except (OSError, SQLAlchemyError, CommandError) as exc:
        raise click.ClickException(f"Database error: {exc}") from exc


def _prepare_database(config: Config) -> None:
    with _storage(config) as storage:
        storage.migrate()
        storage.sync_galleries(config.galleries)


@main.command()
@click.pass_context
def run(context: click.Context) -> None:
    config = _load(context)
    _prepare_database(config)
    app = create_app(config)
    app.run(
        host=config.webserver.host,
        port=config.webserver.port,
        request_handler=QuietProbeRequestHandler,
    )


@main.command()
@click.pass_context
def build(context: click.Context) -> None:
    config = _load(context)
    _prepare_database(config)
    names = ", ".join(gallery.name for gallery in config.galleries) or "(none)"
    click.echo(f"Loaded galleries: {names}")


@main.group()
def db() -> None:
    """Inspect and manage database migrations."""


@db.command()
@click.pass_context
def upgrade(context: click.Context) -> None:
    """Apply pending migrations."""
    with _storage(_load(context)) as storage:
        storage.migrate()


@db.command()
@click.pass_context
def history(context: click.Context) -> None:
    """Show the migration journal."""
    with _storage(_load(context)) as storage:
        for entry in storage.history():
            click.echo(
                f"{entry.id}  {entry.applied_at:%Y-%m-%d %H:%M:%S} UTC  "
                f"v{entry.user_version}  {entry.action:9}  "
                f"{entry.revision}  {entry.name}"
            )


@db.command()
@click.option("--revision", default="-1", help="Target revision, or 'base'.")
@click.confirmation_option(prompt="Rolling back can delete data. Continue?")
@click.pass_context
def rollback(context: click.Context, revision: str) -> None:
    """Revert migrations (one step by default)."""
    with _storage(_load(context)) as storage:
        storage.rollback(revision)
