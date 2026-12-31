import pytest

from zeitgeist.config import ConfigError, load_config


def test_load_config_resolves_paths(tmp_path):
    (tmp_path / "pics").mkdir()
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text(
        "port: 9000\nroots:\n  - name: P\n    path: ./pics\nslideshow:\n  seconds_per_image: 5\n"
    )
    cfg = load_config(cfg_file)
    assert cfg.port == 9000
    assert cfg.roots[0].path == (tmp_path / "pics").resolve()
    assert cfg.data_dir == (tmp_path / "data").resolve()
    assert cfg.seconds_per_image == 5


@pytest.mark.parametrize(
    "text",
    ["roots: []", "roots:\n  - name: x", "roots:\n  - {name: a, path: /x}\n  - {name: a, path: /y}"],
)
def test_invalid_config(tmp_path, text):
    f = tmp_path / "c.yaml"
    f.write_text(text)
    with pytest.raises(ConfigError):
        load_config(f)


def test_missing_config_file(tmp_path):
    with pytest.raises(ConfigError):
        load_config(tmp_path / "nope.yaml")
