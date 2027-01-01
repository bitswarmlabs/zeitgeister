from pathlib import Path

import pytest
from PIL import Image

from zeitgeister.config import load_config
from zeitgeister.storage import SqliteStorage


def picture(path: Path, color: str = "red") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (8, 6), color).save(path)


@pytest.fixture
def photos(tmp_path, config_yaml):
    return tmp_path / "photos"


@pytest.fixture
def client(photos, config_yaml, make_app):
    for name, color in (
        ("b.png", "blue"),
        ("a.png", "red"),
        ("c.png", "green"),
        ("trip/z.png", "white"),
        ("trip/y.png", "black"),
    ):
        picture(photos / name, color)
    (photos / "clip.mp4").write_bytes(b"\x00" * 16)
    client = make_app(config_yaml).test_client()
    assert client.get("/Photos/").status_code == 200
    return client


@pytest.fixture
def storage(client, config_yaml):
    storage = SqliteStorage(load_config(config_yaml).database_url)
    yield storage
    storage.close()


def playlist(client, query: str = "") -> dict:
    response = client.get(f"/_playlist/Photos?{query}")
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    return response.get_json()


def paths(data: dict) -> list[str]:
    return [slide["path"] for slide in data["slides"]]


def test_playlist_lists_directory_then_subdirectories_in_sort_order(client):
    data = playlist(client)

    assert paths(data) == [
        "a.png",
        "b.png",
        "c.png",
        "clip.mp4",
        "trip/y.png",
        "trip/z.png",
    ]
    assert data["start_index"] == 0
    assert data["settings"]["seconds_per_slide"] == 5
    assert data["slides"][0]["url"] == "/_media/Photos/a.png"


def test_playlist_scoped_to_a_subdirectory_and_start_index(client):
    data = playlist(client, "dir=trip&start=trip/z.png")

    assert paths(data) == ["trip/y.png", "trip/z.png"]
    assert data["start_index"] == 1
    assert playlist(client, "start=missing.png")["start_index"] == 0


def test_playlist_follows_the_sticky_filter_and_sort(client, storage):
    storage.set_rating("Photos", "b.png", 4, 1)
    storage.set_flag("Photos", "trip/z.png", True, 1)
    response = client.post(
        "/_view/Photos", data={"min_rating": "0", "flagged": "hide", "descending": "1"}
    )
    assert response.status_code == 303

    assert paths(playlist(client))[:3] == ["clip.mp4", "c.png", "b.png"]
    assert "trip/z.png" not in paths(playlist(client))
    assert playlist(client)["slides"][2]["rating"] == 4


def test_seeded_shuffle_is_repeatable_and_starts_at_the_start_item(client):
    first = playlist(client, "shuffle=1&seed=7")
    again = playlist(client, "shuffle=1&seed=7")
    assert paths(first) == paths(again)
    assert sorted(paths(first)) == sorted(paths(playlist(client)))

    turned = playlist(client, "shuffle=1&seed=7&start=c.png")
    assert paths(turned)[0] == "c.png"
    assert turned["start_index"] == 0
    # Same cyclic order, so a reload at another slide doesn't reshuffle.
    doubled = paths(first) * 2
    offset = doubled.index("c.png")
    assert doubled[offset : offset + len(paths(first))] == paths(turned)


def test_videos_can_be_left_out(client, config_yaml, make_app):
    assert "clip.mp4" in paths(playlist(client))
    config_yaml.write_text(
        config_yaml.read_text(encoding="utf-8").replace(
            "    default: true",
            "    default: true\n    slideshow: {include_videos: false}",
        ),
        encoding="utf-8",
    )

    quiet = make_app(config_yaml).test_client()

    assert "clip.mp4" not in paths(playlist(quiet))


def test_slideshow_pages_and_buttons(client):
    assert client.get("/Photos/slideshow.html").status_code == 200
    page = client.get("/Photos/trip/slideshow.html")
    assert page.status_code == 200
    assert b'data-playlist="/_playlist/Photos?dir=trip"' in page.data
    assert client.get("/Nope/slideshow.html").status_code == 404
    assert client.get("/_playlist/Nope").status_code == 404
    assert client.get("/_playlist/Photos?dir=../x").status_code == 404

    assert b'href="/Photos/slideshow.html"' in client.get("/Photos/originals.html").data
    assert b"/Photos/trip/slideshow.html" in client.get("/Photos/trip/").data
    image = client.get("/Photos/a.png").data
    assert b'href="/Photos/slideshow.html?start=a.png"' in image


def test_a_file_named_slideshow_html_is_never_indexed(client, photos):
    (photos / "slideshow.html").write_bytes(b"x")
    assert client.get("/Photos/").status_code == 200
    assert "slideshow.html" not in paths(playlist(client))
