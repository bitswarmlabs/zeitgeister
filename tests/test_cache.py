import os
from pathlib import Path

import pytest
from PIL import Image

from zeitgeister.config import ConfigError, load_config


def picture(path: Path, color: str = "red") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (8, 6), color).save(path)


@pytest.fixture
def cached(tmp_path, config_yaml, make_app):
    config_yaml.write_text(
        config_yaml.read_text(encoding="utf-8")
        + f"cache:\n  enabled: true\n  dir: {tmp_path}/cache\n",
        encoding="utf-8",
    )
    app = make_app(config_yaml)
    return app, app.test_client(), tmp_path / "photos", tmp_path / "cache" / "Photos"


def test_scan_mirrors_media_and_only_media(cached):
    _, client, photos, cache = cached
    picture(photos / "a.png")
    picture(photos / "trip/b.png", "blue")
    (photos / "notes.txt").write_text("x")
    os.utime(photos / "a.png", (1_000_000, 1_000_000))

    assert client.get("/Photos/").status_code == 200
    assert sorted(
        p.relative_to(cache).as_posix() for p in cache.rglob("*") if p.is_file()
    ) == [
        "a.png",
        "trip/b.png",
    ]
    assert (cache / "a.png").stat().st_mtime == 1_000_000


def test_cached_files_are_kept_and_vanished_ones_removed(cached):
    _, client, photos, cache = cached
    picture(photos / "a.png")
    picture(photos / "trip/b.png", "blue")
    client.get("/Photos/")
    before = (cache / "a.png").read_bytes()

    picture(photos / "a.png", "green")  # changed at the source: not copied again
    (photos / "trip/b.png").unlink()
    (photos / "trip").rmdir()
    client.post("/_reindex/Photos")

    assert (cache / "a.png").read_bytes() == before
    assert not (cache / "trip").exists()


def test_unreadable_source_leaves_the_cache_alone(cached):
    _, client, photos, cache = cached
    picture(photos / "a.png")
    client.get("/Photos/")
    photos.rename(photos.with_name("gone"))

    client.post("/_reindex/Photos")

    assert (cache / "a.png").is_file()


def test_media_is_served_from_the_cache_first(cached):
    _, client, photos, cache = cached
    picture(photos / "a.png")
    client.get("/Photos/")
    (cache / "a.png").write_bytes(b"from the cache")
    assert client.get("/_media/Photos/a.png").data == b"from the cache"

    (cache / "a.png").unlink()
    assert client.get("/_media/Photos/a.png").data == (photos / "a.png").read_bytes()


def test_delete_from_source_also_deletes_the_cached_copy(cached):
    _, client, photos, cache = cached
    picture(photos / "sub/a.png")
    picture(photos / "b.png", "blue")
    client.get("/Photos/")
    assert (cache / "sub/a.png").is_file()

    result = client.post(
        "/_delete/Photos/sub/a.png", headers={"Accept": "application/json"}
    )
    assert result.status_code == 200
    assert not (photos / "sub/a.png").exists()
    assert not (cache / "sub").exists() and (cache / "b.png").is_file()


def test_disabling_the_cache_clears_the_cache_directory(
    tmp_path, config_yaml, make_app
):
    cache = tmp_path / "cache"
    (cache / "Photos/sub").mkdir(parents=True)
    (cache / "Photos/sub/a.png").write_bytes(b"old")
    (cache / "stray.txt").write_text("old")
    config_yaml.write_text(
        config_yaml.read_text(encoding="utf-8")
        + f"cache:\n  enabled: false\n  dir: {cache}\n",
        encoding="utf-8",
    )
    make_app(config_yaml)
    assert cache.is_dir() and not any(cache.iterdir())


def test_cache_is_not_created_when_disabled(tmp_path, config_yaml, make_app):
    picture(tmp_path / "photos/a.png")
    make_app(config_yaml).test_client().get("/Photos/")
    assert not (tmp_path / "cache").exists()


@pytest.mark.parametrize(
    "cache",
    [
        "enabled: true",
        "enabled: true\n  dir: {photos}/cache",
        "enabled: true\n  dir: {tmp}",
    ],
)
def test_cache_config_is_validated(tmp_path, config_yaml, cache):
    config_yaml.write_text(
        config_yaml.read_text(encoding="utf-8")
        + "cache:\n  "
        + cache.format(photos=tmp_path / "photos", tmp=tmp_path),
        encoding="utf-8",
    )
    with pytest.raises(ConfigError, match="cache"):
        load_config(config_yaml)


def test_cache_operations_are_logged_at_the_right_levels(cached, caplog):
    _, client, photos, cache = cached
    picture(photos / "a.png")
    with caplog.at_level("DEBUG", logger="zeitgeister"):
        client.get("/Photos/")
        client.get("/_media/Photos/a.png")
    levels = {(r.levelname, r.getMessage()) for r in caplog.records}
    size = (cache / "a.png").stat().st_size
    assert ("DEBUG", f"Photos: copied a.png into the cache ({size} bytes)") in levels
    assert any(r == "INFO" and "cache updated: copied 1" in m for r, m in levels)
    assert any("serving from the cache" in m for _, m in levels)
    (cache / "a.png").unlink()
    caplog.clear()
    with caplog.at_level("DEBUG", logger="zeitgeister"):
        client.get("/_media/Photos/a.png")
    assert any("serving from the source" in r.getMessage() for r in caplog.records)


def test_clearing_a_disabled_cache_warns(tmp_path, config_yaml, make_app, caplog):
    cache = tmp_path / "cache"
    (cache / "Photos").mkdir(parents=True)
    (cache / "Photos/a.png").write_bytes(b"old")
    config_yaml.write_text(
        config_yaml.read_text(encoding="utf-8")
        + f"cache:\n  enabled: false\n  dir: {cache}\n",
        encoding="utf-8",
    )
    with caplog.at_level("INFO", logger="zeitgeister"):
        make_app(config_yaml)
    assert any(
        r.levelname == "WARNING" and "cache is disabled" in r.getMessage()
        for r in caplog.records
    )
