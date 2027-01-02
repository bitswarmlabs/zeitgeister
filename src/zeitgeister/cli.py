import logging
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path

import click
from alembic.util import CommandError
from sqlalchemy.exc import SQLAlchemyError

from zeitgeister.config import Config, load_config
from zeitgeister.scanning import ScanService
from zeitgeister.storage import MigrationError, SqliteStorage, Storage
from zeitgeister.web import create_app
from zeitgeister.web.logging import QuietProbeRequestHandler
from zeitgeister.web.metrics import serve_metrics

LOG_LEVELS = {
    "DEBUG": logging.DEBUG,
    "INFO": logging.INFO,
    "WARNING": logging.WARNING,
    "ERROR": logging.ERROR,
    "FATAL": logging.CRITICAL,
}


@click.group()
@click.option(
    "--config", "config_path", default="./config.yaml", type=click.Path(path_type=Path)
)
@click.option(
    "--log-level",
    type=click.Choice(LOG_LEVELS, case_sensitive=False),
    default="INFO",
    show_default=True,
    help="How much to log.",
)
@click.pass_context
def main(context: click.Context, config_path: Path, log_level: str) -> None:
    _configure_logging(LOG_LEVELS[log_level.upper()])
    context.ensure_object(dict)
    context.obj["config_path"] = config_path


def _configure_logging(level: int) -> None:
    # Only our own logger gets a handler, so Werkzeug keeps its default access log.
    logger = logging.getLogger("zeitgeister")
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
    logger.handlers = [handler]
    logger.setLevel(level)
    logging.getLogger("werkzeug").setLevel(level)


def _metrics_path(value: str) -> str:
    if not value.startswith("/"):
        raise click.BadParameter("must start with '/'")
    return value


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
        storage.sync_galleries(config.galleries, config.effective_sections)


@main.command()
@click.option(
    "--metrics-exposed",
    is_flag=True,
    help="Serve Prometheus metrics on their own port.",
)
@click.option(
    "--metrics-path",
    default="/metrics",
    show_default=True,
    callback=lambda _context, _param, value: _metrics_path(value),
    help="URL path of the metrics.",
)
@click.option(
    "--metrics-port",
    type=click.IntRange(1, 65535),
    default=9113,
    show_default=True,
    help="Port the metrics are served on.",
)
@click.pass_context
def run(
    context: click.Context, metrics_exposed: bool, metrics_path: str, metrics_port: int
) -> None:
    config = _load(context)
    if metrics_exposed and metrics_port == config.webserver.port:
        raise click.UsageError("--metrics-port must differ from webserver.port")
    _prepare_database(config)
    storage = SqliteStorage(config.database_url)
    try:
        app = create_app(config, storage)
        if metrics_exposed:
            serve_metrics(
                app.extensions["zeitgeister_metrics"],
                config.webserver.host,
                metrics_port,
                metrics_path,
            )
        app.run(
            host=config.webserver.host,
            port=config.webserver.port,
            request_handler=QuietProbeRequestHandler,
        )
    finally:
        storage.close()


@main.command()
@click.option("--static", "export", is_flag=True, help="Also render the static site.")
@click.option(
    "--output",
    type=click.Path(path_type=Path),
    help="Static site folder (default: static.output_dir).",
)
@click.option(
    "--media",
    type=click.Choice(["copy", "link", "skip"]),
    help="How originals reach the static site (default: static.media).",
)
@click.option("--no-slideshow", is_flag=True, help="Leave out the slideshow pages.")
@click.option("--clean", is_flag=True, help="Delete what earlier builds wrote first.")
@click.option("--gallery", "only", multiple=True, help="Render only this gallery.")
@click.pass_context
def build(
    context: click.Context,
    export: bool,
    output: Path | None,
    media: str | None,
    no_slideshow: bool,
    clean: bool,
    only: tuple[str, ...],
) -> None:
    """Scan every gallery and record its media; with --static, render the site."""
    options = (output, media, no_slideshow, clean, only)
    if not export and any(options):
        raise click.UsageError(
            "--output, --media, --no-slideshow, --clean and --gallery need --static"
        )
    config = _load(context)
    _prepare_database(config)
    unreadable = []
    with _storage(config) as storage:
        scans = ScanService(storage, cache=config.media_cache())
        galleries = storage.list_galleries()
        if not galleries:
            click.echo("No galleries configured")
        for gallery in galleries:
            report = scans.scan(gallery)
            counts = asdict(report.counts)
            summary = ", ".join(f"{name} {value}" for name, value in counts.items())
            click.echo(f"{gallery.name}: {summary}")
            for warning in report.warnings:
                click.echo(f"  warning: {warning}")
            if report.root_unreadable:
                unreadable.append(gallery.name)
        if export:
            _export(config, storage, output, media, no_slideshow, clean, only)
    if unreadable:
        raise click.ClickException(f"Unreadable gallery root: {', '.join(unreadable)}")


def _export(
    config: Config,
    storage: Storage,
    output: Path | None,
    media: str | None,
    no_slideshow: bool,
    clean: bool,
    only: tuple[str, ...],
) -> None:
    from zeitgeister.static_site import (
        BuildOptions,
        OutputInsideRootError,
        StaticSiteBuilder,
        VendorError,
    )

    known = {gallery.name for gallery in config.galleries}
    if unknown := set(only) - known:
        raise click.ClickException(f"Unknown gallery: {', '.join(sorted(unknown))}")
    builder = StaticSiteBuilder(config, storage)
    options = BuildOptions(
        output=output or config.static_output_dir,
        media=media or config.static.media,
        slideshow=not no_slideshow,
        clean=clean,
        galleries=frozenset(only) or None,
    )
    try:
        result = builder.build(options)
    except (OutputInsideRootError, VendorError) as exc:
        raise click.ClickException(str(exc)) from exc
    for warning in result.warnings:
        click.echo(f"  warning: {warning}")
    click.echo(f"Static site in {options.output}: {result.summary()}")
    if result.failures:
        raise click.ClickException("Rendering failed: " + "; ".join(result.failures))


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
