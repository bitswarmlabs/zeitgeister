import pytest

from zeitgeister.config import load_config
from zeitgeister.storage import SqliteStorage
from zeitgeister.web import create_app


@pytest.fixture
def make_app():
    """Build the app for a config file, with a migrated and synced database."""
    opened = []

    def make(config_path, background_refresh=False):
        config = load_config(config_path)
        storage = SqliteStorage(config.database_url)
        opened.append(storage)
        storage.migrate()
        storage.sync_galleries(config.galleries, config.effective_sections)
        return create_app(config, storage, background_refresh=background_refresh)

    yield make
    for storage in opened:
        storage.close()


@pytest.fixture
def config_yaml(tmp_path):
    photos = tmp_path / "photos"
    photos.mkdir()
    path = tmp_path / "config.yaml"
    path.write_text(
        f"""name: Test
webserver:
  host: 127.0.0.1
  port: 8081
database_url: sqlite:///{tmp_path}/db/test.db
data_dir: {tmp_path}/data
galleries:
  - name: Photos
    path: {photos}
    recursive: true
    default: true
""",
        encoding="utf-8",
    )
    return path
