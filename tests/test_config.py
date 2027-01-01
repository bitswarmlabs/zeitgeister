import pytest

from zeitgeister.config import DEFAULT_DATABASE_URL, ConfigError, load_config


def test_load_valid_config(config_yaml):
    config = load_config(config_yaml)

    assert config.name == "Test"
    assert config.webserver.port == 8081
    assert config.galleries[0].recursive is True


def test_database_url_defaults_to_data_db(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text("name: Test\n", encoding="utf-8")

    assert load_config(path).database_url == DEFAULT_DATABASE_URL


@pytest.mark.parametrize(
    ("body", "message"),
    [
        ("sqlite: {type: sqlite, data_dir: ./data}", "sqlite: Extra inputs"),
        ("database_url: postgresql://db/z", "only sqlite"),
        ("database_url: 'sqlite://'", "must name a database file"),
        ("webserver: {port: '8080'}", "webserver.port"),
        ("galleries: [{name: A, path: /no/such/dir}]", "galleries.0.path"),
        (
            "galleries: [{name: A, path: /}, {name: A, path: /}]",
            "duplicate gallery names: A",
        ),
        (
            "galleries: [{name: A, path: /}, {name: B, display_name: A, path: /}]",
            "duplicate gallery display names: A",
        ),
        (
            (
                "galleries: [{name: A, path: /, default: true},"
                " {name: B, path: /, default: true}]"
            ),
            "only one gallery may be the default, got: A, B",
        ),
        (
            (
                "database_url: sqlite:///{tmp}/data/z.db\n"
                "galleries: [{name: A, path: {tmp}}]"
            ),
            "database_url must not be inside gallery 'A'",
        ),
        (
            (
                "database_url: sqlite:////elsewhere/z.db\n"
                "data_dir: {tmp}/data\n"
                "galleries: [{name: A, path: {tmp}}]"
            ),
            "data_dir must not be inside gallery 'A'",
        ),
        ("galleries: [{name: a/b, path: /}]", "not a URL segment"),
        ("galleries: [{name: _media, path: /}]", "not a URL segment"),
        ("galleries: [{name: static, path: /}]", "reserved gallery name"),
        ("galleries: [{name: A, path: /, max_per_page: -1}]", "max_per_page"),
        ("thumbnails: {max_width: 0}", "thumbnails.max_width"),
        ("thumbnails: {quality: 101}", "thumbnails.quality"),
    ],
)
def test_load_invalid_config(tmp_path, body, message):
    path = tmp_path / "config.yaml"
    body = body.replace("{tmp}", str(tmp_path))
    path.write_text(f"name: Test\n{body}\n", encoding="utf-8")

    with pytest.raises(ConfigError, match=message):
        load_config(path)
