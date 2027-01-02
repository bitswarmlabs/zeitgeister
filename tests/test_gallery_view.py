import os
import re
import time
from pathlib import Path

import pytest
from PIL import Image
from werkzeug.test import Client

from zeitgeister.web.metrics import metrics_app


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
    assert '<span class="count">(1)</span>' in page.text


def test_front_page_count_is_files_the_gallery_page_lists(client, photos):
    for name in ("a.png", "b.png", "trip/c.png"):
        picture(photos / name)
    client.get("/Photos/")

    assert '<span class="count">(3)</span>' in client.get("/").text


def test_gallery_shows_own_files_subgalleries_and_pages(client, photos):
    for name in ("c.png", "a.png", "B.png", "trip/deep/d.png"):
        picture(photos / name)
    (photos / "clip.mp4").write_bytes(b"video")

    first = client.get("/Photos/").text

    assert "<em>notes</em>" in first
    assert 'href="/Photos/trip/"' not in first
    assert media_links(first) == ["a.png", "B.png"]
    assert "Page 1 of 3" in first

    last = client.get("/Photos/?page=99").text

    assert media_links(last) == ["trip/deep/d.png"]
    assert 'href="/Photos/trip/"' in last
    assert last.index("trip/deep/d.png") < last.index('href="/Photos/trip/"')
    assert media_links(client.get("/Photos/?page=x").text) == ["a.png", "B.png"]
    assert media_links(client.get("/Photos/?page=2").text) == ["c.png", "clip.mp4"]
    second = client.get("/Photos/?page=2").text
    assert '<video class="thumb"' in second and 'class="play"' in second


def test_subgallery_breadcrumb_and_empty_gallery(client, photos):
    assert "No media found" in client.get("/Photos/").text

    picture(photos / "trip/deep #1/d.png")
    page = client.get("/Photos/trip/deep%20%231/").text

    assert '<a href="/Photos/trip/">trip</a>' in page
    assert '<li aria-current="page">deep #1</li>' in page
    assert "<em>notes</em>" not in page
    assert media_links(page) == ["trip/deep%20%231/d.png"]
    assert '<a href="/">Home</a>' in page


def test_tabs_share_directories_and_mark_the_active_one(client, photos):
    for name in ("b.png", "a.png", "trip/c.png"):
        picture(photos / name)

    # The first request for each URL kind scans.
    assert media_links(client.get("/Photos/originals.html").text) == ["a.png", "b.png"]
    picture(photos / "c.png")
    assert "Page 1 of 2" in client.get("/Photos/thumbnails.html").text
    assert "Page 2 of 2" in client.get("/Photos/thumbnails.html?page=2").text

    for base in ("/Photos/", "/Photos/trip/"):
        client.get(base)
        thumbs = client.get(f"{base}thumbnails.html").text
        originals = client.get(f"{base}originals.html").text

        assert client.get(base).text == thumbs
        assert client.get(f"{base}index.html").text == thumbs
        assert media_links(originals) == media_links(thumbs)
        for html, tab in ((thumbs, "thumbnails"), (originals, "originals")):
            assert f'href="{base}thumbnails.html"' in html
            assert f'href="{base}originals.html"' in html
            assert f'href="{base}{tab}.html" aria-current="page"' in html
    assert 'href="/Photos/trip/"' in client.get("/Photos/originals.html?page=2").text

    for url in ("/Nope/", "/Photos/nope/"):
        for page in ("thumbnails.html", "originals.html"):
            assert client.get(url + page).status_code == 404


def test_non_recursive_gallery_shows_own_files_then_subgalleries(
    config_yaml, photos, make_app
):
    text = config_yaml.read_text(encoding="utf-8")
    config_yaml.write_text(
        text.replace("recursive: true", "recursive: false"), encoding="utf-8"
    )
    picture(photos / "top.png")
    picture(photos / "trip/a.png")
    picture(photos / "trip/deep/b.png")
    client = make_app(config_yaml).test_client()

    root = client.get("/Photos/").text
    assert media_links(root) == ["top.png"]
    assert root.index("top.png") < root.index('href="/Photos/trip/"')

    trip = client.get("/Photos/trip/").text
    assert media_links(trip) == ["trip/a.png"]
    assert 'href="/Photos/trip/deep/"' in trip
    assert media_links(client.get("/Photos/trip/deep/").text) == ["trip/deep/b.png"]


def test_originals_rows_show_media_and_metadata(client, photos):
    picture(photos / "a<&b.png")
    (photos / "clip.mp4").write_bytes(b"video")
    os.utime(photos / "a<&b.png", (0, 86_460))

    html = client.get("/Photos/originals.html").text

    assert 'src="/_media/Photos/a%3C&amp;b.png" width="8" height="6">' in html
    assert 'loading="lazy"' in html
    assert 'href="/Photos/a%3C&amp;b.png"' in html
    assert "<dd>a&lt;&amp;b.png</dd>" in html
    assert "a<&b" not in html
    assert "<dd>image/png</dd>" in html
    assert "<dd>video/mp4</dd>" in html
    assert "<dd>5 Bytes</dd>" in html
    assert "<dd>8 &times; 6</dd>" in html
    assert "<dd>1970-01-02 00:01 UTC</dd>" in html
    assert "data-player muted" in html and 'src="/_media/Photos/clip.mp4"' in html
    assert 'class="name" href="/Photos/a%3C&amp;b.png"' in html
    # Only the file names lead to the viewer page; the media itself isn't a link.
    assert html.count('href="/Photos/a%3C&amp;b.png"') == 1
    assert html.count('href="/Photos/clip.mp4"') == 1


def test_originals_pagination_stays_on_the_tab(client, photos):
    for name in ("a.png", "b.png", "c.png", "trip/d.png"):
        picture(photos / name)

    first = client.get("/Photos/originals.html").text
    last = client.get("/Photos/originals.html?page=9").text

    assert media_links(first) == ["a.png", "b.png"]
    assert 'href="/Photos/originals.html?page=2"' in first
    assert 'href="/Photos/trip/"' not in first
    assert media_links(last) == ["c.png", "trip/d.png"]
    assert 'href="/Photos/originals.html"' in last
    assert "Page 2 of 2" in last
    assert 'href="/Photos/trip/"' in last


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


def test_front_page_orders_galleries_by_weight_then_sort_value(tmp_path, make_app):
    config = tmp_path / "order.yaml"
    rows = [("a", "Zed", 0), ("b", "apple", 0), ("c", None, 5), ("d", "Late", -1)]
    galleries = ""
    for name, display, weight in rows:
        (tmp_path / name).mkdir()
        galleries += (
            f"  - name: {name}\n    path: {tmp_path / name}\n    weight: {weight}\n"
        )
        if display:
            galleries += f"    display_name: {display}\n"
    config.write_text(
        f"name: T\ndatabase_url: sqlite:///{tmp_path}/o.db\ndata_dir: {tmp_path}/data\n"
        f"galleries:\n{galleries}",
        encoding="utf-8",
    )

    html = make_app(config).test_client().get("/").get_data(as_text=True)

    order = [html.index(f'href="/{name}/"') for name in "dbac"]
    assert order == sorted(order)


def _sections_config(tmp_path, sections, galleries):
    body = ""
    for name, in_sections in galleries:
        (tmp_path / name).mkdir(exist_ok=True)
        body += f"  - name: {name}\n    path: {tmp_path / name}\n"
        if in_sections is not None:
            body += f"    sections: {in_sections}\n"
    path = tmp_path / "sections.yaml"
    path.write_text(
        f"name: T\ndatabase_url: sqlite:///{tmp_path}/s.db\ndata_dir: {tmp_path}/data\n"
        f"sections:\n{sections}galleries:\n{body}",
        encoding="utf-8",
    )
    return path


def test_front_page_groups_galleries_into_sections(tmp_path, make_app):
    path = _sections_config(
        tmp_path,
        "  - {id: default, name: Default, is_default: true, weight: -10}\n"
        "  - {id: b, name: Beta, weight: 1}\n"
        "  - {id: a, name: Alpha, weight: 1}\n"
        "  - {id: empty, name: Empty, weight: 2}\n",
        [("one", "[a, default]"), ("two", "[b]"), ("three", None)],
    )

    html = make_app(path).test_client().get("/").get_data(as_text=True)

    heads = [html.index(f"<h2>{n}</h2>") for n in ("Default", "Alpha", "Beta")]
    assert heads == sorted(heads)
    assert "<h2>Empty</h2>" not in html
    assert html.count('href="/one/"') == 2
    default_part = html[heads[0] : heads[1]]
    assert 'href="/three/"' in default_part and 'href="/one/"' in default_part
    assert 'href="/two/"' not in default_part


def test_unknown_section_is_rejected(tmp_path):
    import pytest

    from zeitgeister.config import ConfigError, load_config

    path = _sections_config(tmp_path, "  - {id: a, name: A}\n", [("one", "[nope]")])
    with pytest.raises(ConfigError):
        load_config(path)


def test_subgallery_tiles_show_item_counts(client, photos):
    for name in ("trip/b.png", "trip/deep/c.png"):
        picture(photos / name)
    client.get("/Photos/")

    html = client.get("/Photos/").text

    assert 'class="label">trip <span class="count">(2)</span>' in html


def test_front_page_refreshes_galleries_in_the_background(
    tmp_path, config_yaml, make_app, photos
):
    picture(photos / "a.png")
    picture(photos / "trip/b.png")
    app = make_app(config_yaml, background_refresh=True)
    client = app.test_client()

    first = client.get("/").text  # not scanned yet: schedules the refresh
    assert "placeholder.svg" in first

    deadline = time.monotonic() + 20
    while (state := client.get("/_refresh").get_json())["running"]:
        assert time.monotonic() < deadline
        time.sleep(0.05)

    assert state == {"running": False, "changed": True}
    assert client.get("/_refresh").get_json() == {"running": False, "changed": False}
    page = client.get("/").text
    assert '<span class="count">(2)</span>' in page
    assert "placeholder.svg" not in page
    thumbs = list((tmp_path / "data" / "thumbnails").rglob("*.webp"))
    assert thumbs


def test_both_views_have_a_jump_bar(client, photos):
    picture(photos / "a.png")
    client.get("/Photos/")

    assert 'class="jumpbar"' in client.get("/Photos/originals.html").text
    assert 'class="jumpbar"' in client.get("/Photos/").text


def test_jump_bar_goes_home_or_up_one_level(client, photos):
    picture(photos / "a.png")
    picture(photos / "trip" / "b.png", "blue")
    picture(photos / "trip" / "deep" / "c.png", "green")
    client.get("/Photos/")

    assert 'aria-label="Home"' in client.get("/Photos/").text
    nested = client.get("/Photos/trip/deep/").text
    assert 'href="/Photos/trip/"' in nested.split('class="jumpbar"')[1]
    assert 'aria-label="Home"' not in nested


def test_metrics_are_served_only_at_their_path(client, photos):
    picture(photos / "a.png")
    client.get("/Photos/")
    assert "zeitgeister_http" not in client.get("/metrics", follow_redirects=True).text
    exposed = Client(metrics_app(client.application.extensions["zeitgeister_metrics"]))

    response = exposed.get("/metrics")

    assert response.status_code == 200
    assert response.content_type.startswith("text/plain")
    assert "zeitgeister_http_requests_total{endpoint=" in response.text
    assert 'zeitgeister_gallery_media_files{gallery="Photos"} 1.0' in response.text
    assert exposed.get("/").status_code == 404


def test_indexes_are_ordered_lists_with_ids_and_position_classes(client, photos):
    for name, color in (("a.png", "red"), ("b.png", "blue")):
        picture(photos / name, color)
    client.get("/Photos/")

    for url in ("/Photos/", "/Photos/originals.html"):
        page = client.get(url).text
        items = [
            (m[1] or m[2], m[0] or m[3])
            for m in re.findall(
                r'<li class="([^"]*)" id="(media-[^"]+)"|<li id="(media-[^"]+)" class="([^"]*)"',
                page,
            )
        ]
        assert len(items) == 2
        assert len({item_id for item_id, _ in items}) == 2
        classes = [set(c.split()) for _, c in items]
        assert {"first", "odd"} <= classes[0]
        assert {"last", "even"} <= classes[1]
    assert (
        "<ul" not in client.get("/Photos/").text.split("<main>")[1].split("<footer")[0]
    )


def test_pages_carry_the_color_filter_support(client):
    page = client.get("/Photos/").text
    assert 'id="zg-wb"' in page
    assert 'class="look-overlay"' in page
    assert "css/look.css" in page and "js/look.js" in page
    assert "css/themes/dark.css" in page
    assert 'data-look-value="overlayStrength"' in page


def test_user_themes_are_listed_and_served_from_the_themes_directory(client, tmp_path):
    themes = tmp_path / "data" / "themes"
    themes.mkdir(parents=True)
    (themes / "sunset.css").write_text(":root[data-theme] { --page-bg: #fa0; }")

    assert "/_themes/sunset.css" in client.get("/Photos/").text
    served = client.get("/_themes/sunset.css")
    assert served.status_code == 200
    assert served.mimetype == "text/css"
    assert client.get("/_themes/missing.css").status_code == 404
    assert client.get("/_themes/..%2Fconfig.css").status_code == 404


def test_subgalleries_are_their_own_section_the_bottom_button_can_target(
    client, photos
):
    picture(photos / "a.png")
    picture(photos / "sub" / "b.png", "blue")
    page = client.get("/Photos/").text
    assert '<section id="subgalleries" class="subgalleries">' in page
    assert "<h3>More inside...</h3>" in page


def test_reindex_button_rescans_unless_the_gallery_is_locked(client, photos):
    picture(photos / "a.png")
    page = client.get("/Photos/").text
    assert 'class="icon reload"' in page and "/_reindex/Photos" in page

    picture(photos / "later.png", "blue")
    result = client.post("/_reindex/Photos", headers={"Accept": "application/json"})
    assert result.status_code == 200 and result.json["changed"] is True
    assert client.post("/_reindex/nope").status_code == 404


def test_delete_from_source_removes_the_file_and_asks_first(client, photos):
    picture(photos / "a.png")
    picture(photos / "b.png", "blue")
    for view in ("thumbnails", "originals"):
        page = client.get(f"/Photos/{view}.html").text
        assert 'class="danger"' in page and "/_delete/Photos/a.png" in page
        assert "Permanently delete this image" in page
    assert "already has a cover photo" in client.get("/Photos/").text

    headers = {"Accept": "application/json"}
    assert client.post("/_delete/Photos/nope.png", headers=headers).status_code == 404
    result = client.post("/_delete/Photos/a.png", headers=headers)
    assert result.status_code == 200 and not (photos / "a.png").exists()
    assert (photos / "b.png").exists()
    assert "/Photos/a.png" not in client.get("/Photos/").text


def test_thumbnail_hover_button_links_to_the_original(client, photos):
    picture(photos / "a.png")
    page = client.get("/Photos/thumbnails.html").text
    assert ">View in gallery</a>" in page and "open-lightbox" not in page
    assert "data-hide>" in page
    anchor = re.search(r'open-original" href="/Photos/originals.html#([^"]+)"', page)
    assert anchor and anchor[1] in page
    assert f'id="{anchor[1]}"' in client.get("/Photos/originals.html").text


def test_view_in_gallery_opens_the_originals_of_the_files_own_subgallery(
    client, photos
):
    picture(photos / "a.png")
    picture(photos / "trip/b.png", "blue")
    page = client.get("/Photos/thumbnails.html").text
    links = re.findall(r'open-original" href="([^"]+)"', page)
    assert len(links) == 2
    assert any(link.startswith("/Photos/originals.html#media-a-") for link in links)
    assert any(
        link.startswith("/Photos/trip/originals.html#media-b-") for link in links
    )


def test_look_is_saved_per_gallery_and_embedded_in_its_pages(client, photos):
    picture(photos / "a.png")
    assert '"saved":null' in client.get("/Photos/").text.replace(" ", "")

    saved = client.post(
        "/_look/Photos", json={"look": {"gray": 1, "theme": "dark", "hue": 20}}
    )
    assert saved.status_code == 200 and saved.json["look"]["gray"] == 1

    page = client.get("/Photos/").text.replace(" ", "")
    assert '"saved":{' in page and '"theme":"dark"' in page and '"gray":1.0' in page
    assert '"saveUrl":"/_look/Photos"' in page
    assert '"saved":null' in client.get("/").text.replace(" ", "")

    client.post("/_look/Photos", json={"look": None})
    assert '"saved":null' in client.get("/Photos/").text.replace(" ", "")


def test_saving_a_look_rejects_bad_input(client, photos):
    picture(photos / "a.png")
    client.get("/Photos/")
    assert client.post("/_look/nope", json={"look": None}).status_code == 404
    assert client.post("/_look/Photos", json={}).status_code == 400
    assert client.post("/_look/Photos", json={"look": {"gray": 5}}).status_code == 400
    assert client.post("/_look/Photos", json={"look": {"x": 1}}).status_code == 400
    assert (
        client.post("/_look/Photos", json={"look": {"theme": "../x"}}).status_code
        == 400
    )


def test_dock_bar_holds_look_and_the_size_slider_on_both_views(client, photos):
    picture(photos / "a.png")
    client.get("/Photos/")
    thumbnails = client.get("/Photos/").text
    originals = client.get("/Photos/originals.html").text
    for page, default in ((thumbnails, "3"), (originals, "5")):
        dock = page[page.index('class="dockbar"') :]
        assert "look-toggle" in dock and 'id="look-panel"' in dock
        assert f'value="{default}"' in dock and 'data-gallery="Photos"' in dock
        assert "look-toggle" not in page[: page.index('class="dockbar"')]
    assert (
        'data-view="originals"' in originals and 'data-view="thumbnails"' in thumbnails
    )
