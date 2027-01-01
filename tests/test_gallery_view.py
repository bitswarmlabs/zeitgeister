import re
from pathlib import Path

import pytest
from PIL import Image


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
        text.replace(
            "name: Photos",
            "name: Photos\n"
            '    teaser: "**Best** of <script>x</script>"\n'
            '    body: "Trip *notes*"\n'
            "    max_per_page: 2",
        ),
        encoding="utf-8",
    )
    return make_app(config_yaml).test_client()


def thumbnails(html: str) -> list[str]:
    return re.findall(r'src="(/_thumb/[^"]+)"', html)


def media_links(html: str) -> list[str]:
    return re.findall(r'href="/Photos/([^"?]+\.(?:png|mp4))"', html)


def test_front_page_lists_galleries_with_covers(client, photos):
    assert "placeholder.svg" in client.get("/").text

    picture(photos / "a.png")
    client.get("/Photos/")
    page = client.get("/index.html")

    assert page.status_code == 200
    assert 'href="/Photos/"' in page.text
    assert len(thumbnails(page.text)) == 1
    assert "<strong>Best</strong>" in page.text
    assert "<script>" not in page.text


def test_gallery_shows_own_files_subgalleries_and_pages(client, photos):
    for name in ("c.png", "a.png", "B.png", "trip/deep/d.png"):
        picture(photos / name)
    (photos / "clip.mp4").write_bytes(b"video")

    first = client.get("/Photos/").text

    assert "<em>notes</em>" in first
    assert 'href="/Photos/trip/"' in first
    assert media_links(first) == ["a.png", "B.png"]
    assert "Page 1 of 2" in first

    last = client.get("/Photos/?page=99").text

    assert media_links(last) == ["c.png", "clip.mp4"]
    assert 'class="badge">video<' in last
    assert 'href="/Photos/trip/"' not in last
    assert media_links(client.get("/Photos/?page=x").text) == ["a.png", "B.png"]


def test_subgallery_breadcrumb_and_empty_gallery(client, photos):
    assert "No media found" in client.get("/Photos/").text

    picture(photos / "trip/deep #1/d.png")
    page = client.get("/Photos/trip/deep%20%231/").text

    assert '<a href="/Photos/trip/">trip</a>' in page
    assert '<li aria-current="page">deep #1</li>' in page
    assert "<em>notes</em>" not in page
    assert media_links(page) == ["trip/deep%20%231/d.png"]
    assert '<a href="/">Home</a>' in page


def test_serves_indexed_originals_with_ranges(client, photos):
    picture(photos / "sub/index.html.png")
    client.get("/Photos/")

    with client.get("/_media/Photos/sub/index.html.png") as response:
        assert response.mimetype == "image/png"
        assert response.cache_control.no_cache
        assert response.data == (photos / "sub/index.html.png").read_bytes()
    with client.get(
        "/_media/Photos/sub/index.html.png", headers={"Range": "bytes=0-3"}
    ) as partial:
        assert (partial.status_code, partial.data) == (206, b"\x89PNG")


def test_refuses_anything_not_safely_indexed(client, photos, tmp_path):
    outside = tmp_path / "secret.png"
    picture(outside)
    picture(photos / "a.png")
    picture(photos / ".hidden.png")
    (photos / "notes.txt").write_text("private")
    client.get("/Photos/")
    (photos / "late.png").write_bytes(outside.read_bytes())

    for path in (
        "Photos/late.png",
        "Photos/.hidden.png",
        "Photos/notes.txt",
        "Photos/../secret.png",
        "Photos/%2e%2e/secret.png",
        "Nope/a.png",
    ):
        assert client.get(f"/_media/{path}").status_code == 404, path

    # Swapped for an escaping symlink after it was indexed.
    (photos / "a.png").unlink()
    (photos / "a.png").symlink_to(outside)
    assert client.get("/_media/Photos/a.png").status_code == 404


def test_thumbnails_are_cached_and_leave_the_root_untouched(client, photos):
    picture(photos / "a.png")
    [url] = thumbnails(client.get("/Photos/").text)

    with client.get(url) as response:
        assert response.mimetype == "image/webp"
        assert response.headers["Cache-Control"] == (
            "public, max-age=31536000, immutable"
        )

    assert [path.name for path in photos.iterdir()] == ["a.png"]
    for bad in ("0" * 64, "A" * 64, "abc"):
        assert client.get(f"/_thumb/{bad}.webp").status_code == 404
