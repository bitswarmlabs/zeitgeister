import re
from pathlib import Path
from urllib.parse import unquote

import pytest
from PIL import Image

from zeitgeister.config import load_config
from zeitgeister.static_site import (
    BuildOptions,
    Manifest,
    OutputInsideRootError,
)


def picture(path: Path, color: str = "red") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (8, 6), color).save(path)


def fake_fetch(url: str) -> bytes:
    return f"/* {url} */".encode()


@pytest.fixture
def photos(tmp_path, config_yaml):
    for name, color in (("a.png", "red"), ("b.png", "blue"), ("trip/z.png", "white")):
        picture(tmp_path / "photos" / name, color)
    return tmp_path / "photos"


@pytest.fixture
def app(photos, config_yaml, make_app):
    app = make_app(config_yaml)
    assert app.test_client().get("/Photos/").status_code == 200  # scans
    app.extensions["zeitgeister_rebuilder"].builder.fetch = fake_fetch
    return app


@pytest.fixture
def rebuilder(app):
    return app.extensions["zeitgeister_rebuilder"]


@pytest.fixture
def site(rebuilder):
    return rebuilder.output


def build(rebuilder, site, **options):
    return rebuilder.builder.build(BuildOptions(output=site, **options))


def files(site: Path) -> set[str]:
    return {p.relative_to(site).as_posix() for p in site.rglob("*") if p.is_file()}


def test_builds_pages_and_every_link_resolves(rebuilder, site):
    result = build(rebuilder, site)

    assert not result.failures
    names = files(site)
    assert {
        "index.html",
        "Photos/index.html",
        "Photos/thumbnails.html",
        "Photos/originals.html",
        "Photos/slideshow.html",
        "Photos/a.png.html",
        "Photos/trip/index.html",
        "Photos/trip/z.png.html",
        "_media/Photos/a.png",
        "_vendor/vegas/vegas.iife.min.js",
    } <= names
    for page in (site / name for name in names if name.endswith(".html")):
        html = page.read_text(encoding="utf-8")
        for target in re.findall(r'(?:href|src)="([^"]+)"', html):
            if target.startswith(("#", "data:")):
                continue
            assert not re.match(r"[a-z]+:|/", target), (page.name, target)
            path = (page.parent / unquote(target.split("#")[0].split("?")[0])).resolve()
            if target.startswith("?") or not target.split("?")[0]:
                continue
            assert path.exists() or path.with_name("index.html").exists(), (
                page.relative_to(site),
                target,
            )


def test_static_pages_have_no_editing_controls(rebuilder, site):
    build(rebuilder, site)

    for name in ("Photos/index.html", "Photos/a.png.html", "Photos/originals.html"):
        html = (site / name).read_text(encoding="utf-8")
        assert "<form" not in html
        assert "marks.js" not in html and "Make Cover" not in html
        assert "Filter" not in html
    slideshow = (site / "Photos/slideshow.html").read_text(encoding="utf-8")
    assert 'id="playlist"' in slideshow
    assert "rate_url" not in slideshow and "shoelace" not in slideshow.lower()


def test_unchanged_rebuild_writes_nothing(rebuilder, site):
    build(rebuilder, site)
    again = build(rebuilder, site)

    assert again.written == again.removed == again.media_copied == 0
    assert again.unchanged > 0


def test_filter_and_flags_shape_the_site(rebuilder, site, app):
    build(rebuilder, site)
    client = app.test_client()
    client.post("/_flag/Photos/a.png", data={"flagged": "1"})
    client.post("/_view/Photos", data={"flagged": "only", "action": "apply"})
    build(rebuilder, site)

    assert files(site) >= {"Photos/a.png.html", "_media/Photos/a.png"}
    assert not (site / "Photos/b.png.html").exists()
    assert not (site / "_media/Photos/b.png").exists()
    assert not (site / "Photos/trip").exists()


def test_removed_source_is_removed_and_unlisted_files_stay(rebuilder, site, photos):
    build(rebuilder, site)
    (site / "notes.txt").write_text("mine")
    (photos / "b.png").unlink()
    assert app_scan(rebuilder, photos)
    build(rebuilder, site)

    assert not (site / "_media/Photos/b.png").exists()
    assert not (site / "Photos/b.png.html").exists()
    assert (site / "notes.txt").read_text() == "mine"


def app_scan(rebuilder, photos) -> bool:
    gallery = next(g for g in rebuilder.builder.config.galleries)
    from zeitgeister.scanning import ScanService

    return ScanService(rebuilder.storage).scan(gallery).changed


def test_link_mode_hard_links_and_skip_mode_has_no_media(rebuilder, site, photos):
    build(rebuilder, site, media="link")
    assert (site / "_media/Photos/a.png").samefile(photos / "a.png")

    skipped = site.parent / "skipped"
    build(rebuilder, skipped, media="skip")
    assert not any(name.startswith("_media/") for name in files(skipped))


def test_output_inside_an_image_root_is_refused(rebuilder, photos):
    with pytest.raises(OutputInsideRootError):
        build(rebuilder, photos / "site")


def test_a_burst_of_changes_causes_one_rebuild(rebuilder, site, app):
    build(rebuilder, site)
    rebuilder.delay = 0.2
    client = app.test_client()
    before = rebuilder.builds
    for number in range(3):
        client.post("/_rate/Photos/a.png", data={"rating": str(number)})
    assert rebuilder.wait_idle()

    assert rebuilder.builds == before + 1


def test_site_is_not_rebuilt_before_the_first_build(rebuilder, site, app):
    app.test_client().post("/_rate/Photos/a.png", data={"rating": "3"})

    assert rebuilder.wait_idle() and rebuilder.builds == 0
    assert not Manifest.exists(rebuilder.output)


def test_locking_renders_then_freezes_changes(rebuilder, app):
    client = app.test_client()
    json = {"Accept": "application/json"}
    assert (
        client.post("/_lock/Photos", data={"locked": "1"}, headers=json).status_code
        == 200
    )
    assert Manifest.exists(rebuilder.output)
    assert client.get("/_static/Photos").get_json() == {
        "locked": True,
        "status": "idle",
    }

    assert (
        client.post(
            "/_flag/Photos/a.png", data={"flagged": "1"}, headers=json
        ).status_code
        == 409
    )
    assert client.post("/_view/Photos", data={"min_rating": "3"}).status_code == 409
    assert client.post("/_cover/Photos/a.png").status_code == 409
    builds = rebuilder.builds
    assert (
        client.post(
            "/_rate/Photos/a.png", data={"rating": "4"}, headers=json
        ).status_code
        == 200
    )
    assert rebuilder.wait_idle() and rebuilder.builds == builds

    client.post("/_lock/Photos", data={"locked": "0"}, headers=json)
    assert rebuilder.wait_idle()
    assert (
        client.post(
            "/_flag/Photos/a.png", data={"flagged": "1"}, headers=json
        ).status_code
        == 200
    )


def test_scan_of_a_locked_gallery_leaves_the_site_alone(rebuilder, app, photos):
    client = app.test_client()
    client.post("/_lock/Photos", data={"locked": "1"})
    before = (rebuilder.output / "Photos/index.html").read_bytes()
    picture(photos / "new.png", "green")
    client.get("/Photos/")

    assert rebuilder.wait_idle()
    assert (rebuilder.output / "Photos/index.html").read_bytes() == before
    assert not (rebuilder.output / "Photos/new.png.html").exists()


def test_static_config_rejects_unknown_keys_and_outputs_inside_a_root(
    tmp_path, config_yaml
):
    text = config_yaml.read_text() + "static:\n  bogus: 1\n"
    config_yaml.write_text(text)
    with pytest.raises(ValueError):
        load_config(config_yaml)
    config_yaml.write_text(
        text.replace("bogus: 1", f"output_dir: {tmp_path}/photos/site")
    )
    with pytest.raises(ValueError):
        load_config(config_yaml)


def test_locked_gallery_links_to_its_rendered_pages(app, site):
    client = app.test_client()
    assert "view rendered" not in client.get("/Photos/").text

    assert client.post("/_lock/Photos", data={"locked": "1"}).status_code == 303

    page = client.get("/Photos/").text
    assert 'href="/_site/Photos/" target="_blank"' in page
    assert (
        'href="/_site/Photos/trip/originals.html"'
        in client.get("/Photos/trip/originals.html").text
    )
    assert client.get("/_site/Photos/").status_code == 200
    assert "Filter" not in client.get("/_site/Photos/").text
    assert client.get("/_site/Photos").status_code == 308
    assert client.get("/_site/%2e%2e/secret").status_code == 404
    assert client.get("/_site/nope.html").status_code == 404
