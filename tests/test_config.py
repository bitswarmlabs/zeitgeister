from zeitgeister.config import load_config


def test_load_valid_config(config_yaml):
    config = load_config(config_yaml)

    assert config.name == "Test"
    assert config.webserver.port == 8081
    assert config.galleries[0].recursive is True


def test_load_invalid_config(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text("name: Test\n", encoding="utf-8")

    try:
        load_config(path)
    except ValueError as exc:
        assert "webserver" in str(exc)
    else:
        raise AssertionError("Expected invalid config to raise ValueError")
