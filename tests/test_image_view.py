import re
from pathlib import Path

import pytest
from PIL import Image

from zeitgeister.config import load_config
from zeitgeister.models import ScanScope
from zeitgeister.storage import SqliteStorage


def picture(path: Path, color: str = "red") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (8, 6), color).save(path)


@pytest.fixture
def photos(tmp_path, config_yaml):
    return tmp_path / "photos"


@pytest.fixture
def client(photos, config_yaml, make_app):
    text = config_yaml.read_text(encoding="utf-8")
    config_yaml.write_text(
        text.replace("name: Photos", "name: Photos\n    max_per_page: 2"),
        encoding="utf-8",
    )
    return make_app(config_yaml).test_client()


@pytest.fixture
def storage(client, config_yaml):
    storage = SqliteStorage(load_config(config_yaml).database_url)
    yield storage
    storage.close()


def scan(client, *urls: str) -> None:
    for url in urls or ("/Photos/",):
        assert client.get(url).status_code == 200


def link(html: str, attribute: str) -> str | None:
    found = re.search(rf'<a {attribute} href="([^"]+)"', html)
    return found and found[1]


def front_thumbnail(client) -> str:
    return re.search(r'src="(/_thumb/[^"]+)"', client.get("/").text)[1]


def test_storage_details_and_cover(client, photos, storage):
    picture(photos / "a.png", "red")
    picture(photos / "b.png", "blue")
    (photos / "clip.mp4").write_bytes(b"video")
    scan(client)

    image = storage.media_details("Photos", "a.png")
    assert (image.width, image.height, image.mime_type) == (8, 6, "image/png")
    assert image.size == (photos / "a.png").stat().st_size
    video = storage.media_details("Photos", "clip.mp4")
    assert (video.size, video.width) == (5, None)
    assert storage.media_details("Photos", "nope.png") is None
    assert storage.media_details("Nope", "a.png") is None
    root = ScanScope("", recursive=False)
    assert storage.list_media_details("Photos", root) == [
        image,
        storage.media_details("Photos", "b.png"),
        video,
    ]

    blue = storage.find_media("Photos", "b.png").sha256
    assert storage.get_cover("Photos").path in {"a.png", "b.png"}
    assert not storage.set_cover("Photos", video.sha256)
    assert not storage.set_cover("Photos", "0" * 64)
    assert not storage.set_cover("Nope", blue)
    assert storage.set_cover("Photos", blue)
    assert storage.get_cover("Photos").path == "b.png"

    storage.sync_galleries(storage.list_galleries())
    assert storage.get_cover("Photos").path == "b.png"

    (photos / "b.png").rename(photos / "z.png")
    scan(client)
    assert storage.get_cover("Photos").path == "z.png"
    (photos / "z.png").unlink()
    scan(client)
    assert storage.get_cover("Photos").path == "a.png"
    assert [i.path for i in storage.list_media_details("Photos", root)] == [
        "a.png",
        "clip.mp4",
    ]


def test_image_urls_and_directory_routes(client, photos):
    picture(photos / "a.png")
    picture(photos / "trip/b.png")
    picture(photos / "gone.png", "blue")
    picture(photos / ".hidden/c.png")
    scan(client)
    (photos / "gone.png").unlink()
    scan(client)

    for url in ("/Photos/a.png", "/Photos/trip/b.png"):
        assert '<div class="viewer">' in client.get(url).text

    redirected = client.get("/Photos/trip?page=2")
    assert redirected.status_code == 308
    assert redirected.location == "/Photos/trip/?page=2"
    for url in ("/Photos/trip/", "/Photos/trip/index.html", "/Photos/index.html"):
        assert '<ol class="grid' in client.get(url).text

    for url in (
        "/Nope/a.png",
        "/Photos/nope.png",
        "/Photos/gone.png",
        "/Photos/.hidden/c.png",
        "/Photos/.hidden",
        "/Photos/%2e%2e/photos",
        "/Photos/a.png/",
        "/_cover/Photos/a.png",
    ):
        assert client.get(url).status_code == 404, url

    assert client.get("/healthz").is_json
    with client.get("/_media/Photos/a.png") as original:
        assert original.mimetype == "image/png"
    with client.get("/static/js/image.js") as script:
        assert script.status_code == 200
    with client.get(front_thumbnail(client)) as thumbnail:
        assert thumbnail.mimetype == "image/webp"


def test_image_page_content_and_navigation(client, photos):
    for name in ("c.png", "a.png", "B.png", "trip/d.png"):
        picture(photos / name)
    (photos / "clip.mp4").write_bytes(b"video")
    scan(client)

    first = client.get("/Photos/a.png").text
    assert '<img src="/_media/Photos/a.png" alt="a.png">' in first
    assert "<dd>image/png</dd>" in first
    assert "8 &times; 6" in first
    assert "1 of 4" in first
    assert '<a href="/Photos/">Photos</a>' in first
    assert link(first, 'rel="prev"') is None
    assert link(first, 'rel="next"') == "/Photos/B.png"
    assert link(first, 'class="back"') == "/Photos/thumbnails.html"
    assert 'class="toolbar"' in first

    last = client.get("/Photos/clip.mp4").text
    assert '<video data-player preload="metadata" src="/_media/Photos/clip.mp4"' in last
    assert link(last, 'rel="next"') is None
    assert link(last, 'class="back"') == "/Photos/thumbnails.html?page=2"
    assert "Make Cover" not in last

    nested = client.get("/Photos/trip/d.png").text
    assert '<a href="/Photos/trip/">trip</a>' in nested
    assert link(nested, 'class="back"') == "/Photos/trip/thumbnails.html"

    gallery = client.get("/Photos/").text
    assert 'href="/Photos/a.png"' in gallery
    assert 'class="viewbar"' in gallery


def test_special_filenames_link_and_resolve(client, photos):
    picture(photos / "sub #1/a b?%é.png")
    scan(client, "/Photos/sub%20%231/")

    page = client.get("/Photos/sub%20%231/").text
    url = re.search(r'href="(/Photos/sub%20%231/a%20b[^"]+)"', page)[1]
    image = client.get(url)

    assert image.status_code == 200
    source = re.search(r'<img src="([^"]+)"', image.text)[1]
    with client.get(source) as original:
        assert original.status_code == 200


def test_cover_goes_to_the_viewed_directory_not_the_files_own(client, photos, storage):
    picture(photos / "a.png", "red")
    picture(photos / "trip" / "b.png", "blue")
    scan(client)
    blue = storage.find_media("Photos", "trip/b.png").sha256

    assert client.post("/_cover/Photos/trip/b.png", data={"dir": ""}).status_code == 303
    assert storage.covers("Photos")[""] == blue

    picture(photos / "trip" / "c.png", "green")
    scan(client)
    green = storage.find_media("Photos", "trip/c.png").sha256
    assert client.post("/_cover/Photos/trip/c.png").status_code == 303
    assert storage.covers("Photos")["trip"] == green
    assert storage.covers("Photos")[""] == blue
    # A directory that isn't the file's own or an ancestor of it is ignored.
    client.post("/_cover/Photos/a.png", data={"dir": "trip"})
    assert storage.covers("Photos")["trip"] == green


def test_make_cover(client, photos):
    picture(photos / "a.png", "red")
    picture(photos / "b.png", "blue")
    (photos / "clip.mp4").write_bytes(b"video")
    scan(client)
    assert client.post("/_cover/Photos/a.png").status_code == 303
    before = front_thumbnail(client)

    for headers in (
        {"Origin": "http://evil.example"},
        {"Origin": "null"},
        {"Sec-Fetch-Site": "cross-site"},
    ):
        response = client.post("/_cover/Photos/b.png", headers=headers)
        assert response.status_code == 403, headers
    assert client.post("/_cover/Photos/clip.mp4").status_code == 400
    assert client.post("/_cover/Photos/nope.png").status_code == 404
    assert client.post("/_cover/Nope/b.png").status_code == 404
    assert front_thumbnail(client) == before

    for _ in range(2):
        response = client.post(
            "/_cover/Photos/b.png",
            headers={"Origin": "http://localhost", "Sec-Fetch-Site": "same-origin"},
        )
        assert (response.status_code, response.location) == (303, "/Photos/b.png")
    assert front_thumbnail(client) != before
    assert "This is the cover" in client.get("/Photos/b.png").text
    assert "Make Cover" in client.get("/Photos/a.png").text


def test_cover_belongs_to_directory_shared_by_galleries(
    photos, config_yaml, make_app, storage
):
    picture(photos / "top.png", "green")
    picture(photos / "sub" / "a.png", "red")
    picture(photos / "sub" / "b.png", "blue")
    text = config_yaml.read_text(encoding="utf-8")
    config_yaml.write_text(
        text + f"  - name: Sub\n    path: {photos / 'sub'}\n", encoding="utf-8"
    )
    client = make_app(config_yaml).test_client()
    scan(client, "/Photos/", "/Photos/sub/", "/Sub/")

    blue = storage.find_media("Sub", "b.png").sha256
    assert client.post("/_cover/Photos/top.png").status_code == 303
    assert client.post("/_cover/Photos/sub/b.png").status_code == 303

    assert f"/_thumb/{blue}" in client.get("/Photos/").text
    assert storage.get_cover("Sub").sha256 == blue
    assert storage.get_cover("Photos", "sub").sha256 == blue
    front = client.get("/").text
    assert front.count(f"/_thumb/{blue}") == 1
    assert storage.get_cover("Photos").path != "sub/b.png"


def test_missing_covers_are_picked_at_random_and_kept(client, photos, storage):
    for name in ("a.png", "sub/b.png", "sub/c.png"):
        picture(photos / name, "red" if name == "a.png" else "blue")
    (photos / "sub/c.png").write_bytes((photos / "sub/c.png").read_bytes() + b"x")
    scan(client, "/Photos/", "/Photos/sub/")

    covers = storage.ensure_covers("Photos")

    assert set(covers) == {"", "sub"}
    assert storage.ensure_covers("Photos") == covers
    assert storage.get_cover("Photos", "sub").path.startswith("sub/")


def test_deleted_or_removed_cover_is_replaced(client, photos, storage):
    picture(photos / "a.png", "red")
    picture(photos / "b.png", "blue")
    scan(client)
    chosen = storage.find_media("Photos", "a.png")
    assert storage.set_cover("Photos", chosen.sha256)

    assert client.post("/_uncover/Photos/a.png").status_code == 303
    assert storage.get_cover("Photos").path == "b.png"  # not the one just removed

    assert storage.set_cover("Photos", storage.find_media("Photos", "b.png").sha256)
    (photos / "b.png").unlink()
    scan(client)
    assert storage.get_cover("Photos").path == "a.png"
