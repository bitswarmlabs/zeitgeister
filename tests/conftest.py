import pytest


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
galleries:
  - name: Photos
    path: {photos}
    recursive: true
    default: true
""",
        encoding="utf-8",
    )
    return path
