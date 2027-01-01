from pathlib import Path

import click

from zeitgeister.config import load_config
from zeitgeister.storage import SqliteStorage
from zeitgeister.web import create_app
from zeitgeister.web.logging import QuietProbeRequestHandler


@click.group()
@click.option(
    "--config", "config_path", default="./config.yaml", type=click.Path(path_type=Path)
)
@click.pass_context
def main(context: click.Context, config_path: Path) -> None:
    context.ensure_object(dict)
    context.obj["config_path"] = config_path


@main.command()
@click.pass_context
def run(context: click.Context) -> None:
    config_path = context.find_root().obj["config_path"]
    try:
        config = load_config(config_path)
    except ValueError as exc:
        raise click.ClickException(str(exc)) from exc

    app = create_app(config)
    app.run(
        host=config.webserver.host,
        port=config.webserver.port,
        request_handler=QuietProbeRequestHandler,
    )


@main.command()
@click.pass_context
def build(context: click.Context) -> None:
    config_path = context.find_root().obj["config_path"]
    try:
        config = load_config(config_path)
    except ValueError as exc:
        raise click.ClickException(str(exc)) from exc

    storage = SqliteStorage(config.sqlite.data_dir)
    storage.close()
    names = ", ".join(gallery.name for gallery in config.galleries) or "(none)"
    click.echo(f"Loaded galleries: {names}")
