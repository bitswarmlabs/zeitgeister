import pytest


@pytest.fixture
def config_yaml(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text(
        """name: Test
webserver:
  host: 127.0.0.1
  port: 8081
sqlite:
  type: sqlite
  data_dir: ./test-data
galleries:
  - name: Photos
    path: /tmp/photos
    recursive: true
    default: true
""",
        encoding="utf-8",
    )
    return path
