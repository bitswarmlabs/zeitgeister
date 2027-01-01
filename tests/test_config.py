import pytest

from zeitgeister.config import (
    DEFAULT_DATABASE_URL,
    ConfigError,
    effective_slideshow,
    load_config,
)


def test_load_valid_config(config_yaml):
    config = load_config(config_yaml)

    assert config.name == "Test"
    assert config.webserver.port == 8081
    assert config.galleries[0].recursive is True


def test_database_url_defaults_to_data_db(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text("name: Test\n", encoding="utf-8")

    assert load_config(path).database_url == DEFAULT_DATABASE_URL


@pytest.mark.parametrize("content", [None, "", "# only a comment\n"])
def test_missing_or_empty_file_gives_defaults(tmp_path, monkeypatch, content):
    monkeypatch.delenv("ZEITGEISTER_HOST", raising=False)
    path = tmp_path / "config.yaml"
    if content is not None:
        path.write_text(content, encoding="utf-8")

    config = load_config(path)

    assert (config.name, config.webserver.host) == ("My Galleries", "localhost")
    assert config.galleries == []


def test_host_environment_variable_only_changes_the_default(tmp_path, monkeypatch):
    monkeypatch.setenv("ZEITGEISTER_HOST", "0.0.0.0")
    path = tmp_path / "config.yaml"

    assert load_config(path).webserver.host == "0.0.0.0"
    path.write_text("webserver: {port: 9000}\n", encoding="utf-8")
    assert load_config(path).webserver.host == "0.0.0.0"
    path.write_text("webserver: {host: 127.0.0.1}\n", encoding="utf-8")
    assert load_config(path).webserver.host == "127.0.0.1"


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
        ("slideshow: {max_zoom: 0.9}", "slideshow.max_zoom"),
        (
            "slideshow: {seconds_per_slide: 2, transition_seconds: 2}",
            "transition_seconds must be less than seconds_per_slide",
        ),
        (
            "galleries: [{name: A, path: /, slideshow: {max_zoom: 0.5}}]",
            "galleries.0.slideshow.max_zoom",
        ),
        (
            (
                "slideshow: {seconds_per_slide: 10}\n"
                "galleries: [{name: A, path: /, slideshow: {seconds_per_slide: 1}}]"
            ),
            "gallery 'A' slideshow: .*transition_seconds must be less",
        ),
    ],
)
def test_load_invalid_config(tmp_path, body, message):
    path = tmp_path / "config.yaml"
    body = body.replace("{tmp}", str(tmp_path))
    path.write_text(f"name: Test\n{body}\n", encoding="utf-8")

    with pytest.raises(ConfigError, match=message):
        load_config(path)


def test_gallery_slideshow_overrides_global_values(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text(
        f"""name: Test
slideshow: {{seconds_per_slide: 8, shuffle: true}}
galleries:
  - {{name: A, path: {tmp_path}, slideshow: {{seconds_per_slide: 3, loop: false}}}}
  - {{name: B, path: {tmp_path}}}
""",
        encoding="utf-8",
    )
    config = load_config(path)
    first, second = (effective_slideshow(config.slideshow, g) for g in config.galleries)

    assert (first.seconds_per_slide, first.loop, first.shuffle) == (3, False, True)
    assert (second.seconds_per_slide, second.loop, second.max_zoom) == (8, True, 1.25)
