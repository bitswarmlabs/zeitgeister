import re
from pathlib import Path

import pytest
from PIL import Image

from zeitgeister.config import load_config
from zeitgeister.models import (
    Mark,
    MediaDetails,
    MediaItem,
    MediaKind,
    ScanScope,
    ViewSettings,
)
from zeitgeister.storage import SqliteStorage
from zeitgeister.web.listing import ordered_files

ROOT = ScanScope("", recursive=False)
JSON = {"Accept": "application/json"}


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
    for name, color in (("a.png", "red"), ("b.png", "blue"), ("c.png", "green")):
        picture(photos / name, color)
    picture(photos / "trip/d.png", "white")
    client = make_app(config_yaml).test_client()
    assert client.get("/Photos/").status_code == 200
    return client


@pytest.fixture
def storage(client, config_yaml):
    storage = SqliteStorage(load_config(config_yaml).database_url)
    yield storage
    storage.close()


def names(html: str) -> list[str]:
    return re.findall(r'href="/Photos/((?:trip/)?[^"/?]+\.png)"', html)


def mark_of(storage, path: str) -> Mark:
    sha256 = storage.find_media("Photos", path).sha256
    scope = ScanScope("", recursive=True)
    return storage.marks("Photos", scope, 1).get(sha256, Mark())


def test_marks_are_independent_scoped_and_validated(client, storage):
    assert storage.set_rating("Photos", "a.png", 4, 1) == Mark(4, False)
    assert storage.set_flag("Photos", "a.png", True, 1) == Mark(4, True)
    assert storage.set_rating("Photos", "a.png", 2, 1) == Mark(2, True)
    assert storage.set_flag("Photos", "trip/d.png", True, 1) == Mark(0, True)

    assert list(storage.marks("Photos", ROOT, 1).values()) == [Mark(2, True)]
    assert storage.marks("Photos", ROOT, 0) == {}
    for rating in (6, -1):
        with pytest.raises(ValueError, match="0-5"):
            storage.set_rating("Photos", "a.png", rating, 1)
    assert storage.set_rating("Photos", "nope.png", 1, 1) is None
    assert storage.set_flag("Nope", "a.png", True, 1) is None


def test_marks_follow_content_and_settings_are_kept_per_gallery(
    client, storage, photos
):
    (photos / "clip.mp4").write_bytes(b"video")
    (photos / "copy.png").write_bytes((photos / "a.png").read_bytes())
    client.get("/Photos/")
    storage.set_rating("Photos", "a.png", 5, 1)
    assert storage.set_flag("Photos", "clip.mp4", True, 1) == Mark(0, True)

    (photos / "a.png").rename(photos / "z.png")
    client.get("/Photos/")

    assert mark_of(storage, "z.png") == mark_of(storage, "copy.png") == Mark(5)
    assert mark_of(storage, "clip.mp4") == Mark(0, True)

    chosen = ViewSettings(2, "only", "x", "rating", True)
    assert storage.set_view_settings("Photos", chosen, 1)
    storage.sync_galleries(storage.list_galleries())
    assert storage.get_view_settings("Photos", 1) == chosen
    assert storage.get_view_settings("Other", 1) == ViewSettings()
    assert not storage.set_view_settings("Other", chosen, 1)


def item(path: str) -> MediaItem:
    return MediaItem(path, MediaKind.IMAGE, "image/png", sha256=path)


@pytest.mark.parametrize(
    ("settings", "expected"),
    [
        (ViewSettings(), ["a", "B", "c"]),
        (ViewSettings(descending=True), ["c", "B", "a"]),
        (ViewSettings(min_rating=3), ["a", "c"]),
        (ViewSettings(flagged="only"), ["B", "c"]),
        (ViewSettings(flagged="hide"), ["a"]),
        (ViewSettings(name_contains="b"), ["B"]),
        (ViewSettings(min_rating=3, flagged="only"), ["c"]),
        (ViewSettings(name_contains="dir"), []),
        (ViewSettings(sort="rating"), ["B", "a", "c"]),
        (ViewSettings(sort="rating", descending=True), ["a", "c", "B"]),
        (ViewSettings(sort="flagged"), ["a", "B", "c"]),
        (ViewSettings(sort="flagged", descending=True), ["B", "c", "a"]),
    ],
)
def test_ordered_files(settings, expected):
    items = [item(f"dir/{name}") for name in ("c", "B", "a")]
    marks = {
        "dir/a": Mark(3),
        "dir/B": Mark(1, True),
        "dir/c": Mark(3, True),
    }

    result = ordered_files(items, marks, settings)

    assert [entry.path.removeprefix("dir/") for entry in result] == expected


@pytest.mark.parametrize(
    ("sort", "descending", "expected"),
    [
        ("modified", False, ["b", "a", "c"]),
        ("modified", True, ["c", "a", "b"]),
        ("added", False, ["c", "b", "a"]),
        ("added", True, ["a", "b", "c"]),
    ],
)
def test_ordered_files_by_date(sort, descending, expected):
    def details(name, modified, added):
        return MediaDetails(
            name, MediaKind.IMAGE, "image/png", name, 1, modified, added_at=added
        )

    items = [details("a", 20, 3.0), details("b", 10, 2.0), details("c", 30, 1.0)]

    result = ordered_files(items, {}, ViewSettings(sort=sort, descending=descending))

    assert [entry.path for entry in result] == expected


def test_date_sorts_are_sticky_choices(client):
    for sort, label in (("added", "Date added"), ("modified", "Date modified")):
        assert client.post("/_view/Photos", data={"sort": sort}).status_code < 400
        page = client.get("/Photos/").text
        assert f'aria-label="{label}" aria-pressed="true"' in page


def test_reset_button_only_appears_when_something_is_chosen(client):
    assert "Reset filter and sort" not in client.get("/Photos/").text
    client.post("/_view/Photos", data={"sort": "rating"})
    assert "Reset filter and sort" in client.get("/Photos/").text
    client.post("/_view/Photos", data={"action": "reset"})
    assert "Reset filter and sort" not in client.get("/Photos/").text


def test_write_endpoints(client, storage):
    rated = client.post("/_rate/Photos/a.png", data={"rating": "3"}, headers=JSON)
    assert rated.json == {"rating": 3, "flagged": False, "hidden": False}
    flagged = client.post(
        "/_flag/Photos/a.png", data={"flagged": "1", "next": "/Photos/?page=2"}
    )
    assert (flagged.status_code, flagged.location) == (303, "/Photos/?page=2")
    assert mark_of(storage, "a.png") == Mark(3, True)

    for unsafe in ("//evil.example", "https://evil.example", "/\\evil", "/\t/evil"):
        response = client.post(
            "/_rate/Photos/a.png", data={"rating": "3", "next": unsafe}
        )
        assert response.location == "/Photos/a.png", unsafe

    for url, data, status in (
        ("/_rate/Photos/a.png", {"rating": "6"}, 400),
        ("/_rate/Photos/a.png", {}, 400),
        ("/_flag/Photos/a.png", {"flagged": "yes"}, 400),
        ("/_rate/Photos/nope.png", {"rating": "1"}, 404),
        ("/_flag/Nope/a.png", {"flagged": "1"}, 404),
        ("/_view/Nope", {}, 404),
        ("/_view/Photos", {"sort": "size"}, 400),
        ("/_view/Photos", {"min_rating": "9"}, 400),
        ("/_view/Photos", {"descending": "maybe"}, 400),
        ("/_view/Photos", {"action": "drop"}, 400),
    ):
        assert client.post(url, data=data).status_code == status, (url, data)

    for url in ("/_rate/Photos/b.png", "/_flag/Photos/b.png", "/_view/Photos"):
        for headers in (
            {"Origin": "http://evil.example"},
            {"Sec-Fetch-Site": "cross-site"},
        ):
            data = {"rating": "1", "flagged": "1"}
            assert client.post(url, data=data, headers=headers).status_code == 403
    assert mark_of(storage, "b.png") == Mark()

    saved = client.post(
        "/_view/Photos", data={"min_rating": "2", "descending": "1"}, headers=JSON
    )
    assert (saved.json["min_rating"], saved.json["descending"]) == (2, True)
    reset = client.post("/_view/Photos", data={"action": "reset"})
    assert reset.location == "/Photos/"
    assert storage.get_view_settings("Photos", 1) == ViewSettings()


def test_pages_follow_sticky_filter_and_sort(client, config_yaml, make_app):
    client.post("/_rate/Photos/c.png", data={"rating": "5"})
    client.post("/_rate/Photos/b.png", data={"rating": "2"})
    plain = client.get("/Photos/").text
    assert names(plain) == ["a.png", "b.png"]
    assert "shown" not in plain
    assert 'aria-label="Rate 5 stars"' in plain

    client.post(
        "/_view/Photos",
        data={"min_rating": "1", "sort": "rating", "descending": "1"},
    )
    restarted = make_app(config_yaml).test_client()

    for url in ("/Photos/", "/Photos/originals.html"):
        page = restarted.get(url).text
        assert names(page) == ["c.png", "b.png"]
        assert "2 of 4 shown" in page
        assert "Page 1 of" not in page
        assert "Clear filter" in page
        assert "data-filtering" in page
        assert 'href="/Photos/trip/"' in page  # subdirectories aren't filtered
    assert "0 of 1 shown" in restarted.get("/Photos/trip/").text

    first = restarted.get("/Photos/c.png").text
    assert "1 of 2" in first
    assert 'rel="next" href="/Photos/b.png"' in first

    # A file that doesn't match stays reachable, in its sorted place.
    hidden = restarted.get("/Photos/a.png").text
    assert "3 of 3" in hidden
    assert 'rel="prev" href="/Photos/b.png"' in hidden
    assert 'class="back" href="/Photos/thumbnails.html?page=2"' in hidden

    restarted.post("/_view/Photos", data={"sort": "rating", "descending": "1"})
    cleared = restarted.get("/Photos/").text
    assert names(cleared) == ["c.png", "b.png"]
    assert "Page 1 of 2" in cleared
    assert "shown" not in cleared


def test_hiding_is_for_everyone_and_shown_on_request(client, storage):
    hidden = client.post("/_hide/Photos/b.png", data={"hidden": "1"}, headers=JSON)
    assert hidden.json == {"rating": 0, "flagged": False, "hidden": True}
    assert (
        client.post("/_hide/Photos/nope.png", data={"hidden": "1"}).status_code == 404
    )
    assert client.post("/_hide/Photos/b.png", data={"hidden": "2"}).status_code == 400
    assert storage.marks("Photos", ROOT, 2)[
        storage.find_media("Photos", "b.png").sha256
    ].hidden

    page = client.get("/Photos/").text
    assert names(page) == ["a.png", "c.png"]
    assert "2 of 3" not in page  # hidden files are not counted as filtered out

    client.post("/_view/Photos", data={"show_hidden": "1"})
    shown = client.get("/Photos/").text
    assert names(shown) == ["a.png", "b.png"]
    assert 'data-hidden="true"' in shown
    assert "hidden-mark" in shown and "hidden-mark" not in page
    assert ">Show</button>" in shown

    client.post("/_hide/Photos/b.png", data={"hidden": "0"})
    assert not storage.marks("Photos", ROOT, 1)


def test_hiding_belongs_to_the_gallery_but_ratings_follow_the_content(
    client, photos, config_yaml, make_app, storage
):
    other = photos.parent / "other"
    (other).mkdir()
    (other / "copy.png").write_bytes((photos / "b.png").read_bytes())
    config_yaml.write_text(
        config_yaml.read_text(encoding="utf-8")
        + f"  - name: Other\n    path: {other}\n",
        encoding="utf-8",
    )
    both = make_app(config_yaml).test_client()
    assert both.get("/Other/").status_code == 200

    both.post("/_rate/Photos/b.png", data={"rating": "4"})
    both.post("/_hide/Photos/b.png", data={"hidden": "1"})

    sha256 = storage.find_media("Photos", "b.png").sha256
    assert storage.find_media("Other", "copy.png").sha256 == sha256
    assert storage.marks("Photos", ROOT, 1)[sha256] == Mark(4, False, True)
    assert storage.marks("Other", ROOT, 1)[sha256] == Mark(4, False, False)

    (photos / "b.png").rename(photos / "trip" / "moved.png")
    both.get("/Photos/")
    moved = storage.find_media("Photos", "trip/moved.png")
    assert storage.marks("Photos", ScanScope("", recursive=True), 1)[
        moved.sha256
    ] == Mark(4, False, True)


def test_thumbnail_menu_offers_actions_by_kind(client, photos):
    (photos / "clip.mp4").write_bytes(b"video")
    client.get("/Photos/")
    html = client.get("/Photos/?page=2").text

    assert html.count('class="more"') == 2
    assert html.count(" cover photo</button>") == 1  # images only, not the video
    assert ">Flag</button>" in html
    assert ">Hide</button>" in html
    assert 'aria-label="Rate 5 stars"' in html


def test_thumbnails_carry_lightbox_data(client, photos):
    (photos / "clip.mp4").write_bytes(b"video")
    client.get("/Photos/")
    html = client.get("/Photos/?page=2").text
    assert 'data-full="/_media/Photos/clip.mp4" data-kind="video"' in html
    html = client.get("/Photos/?page=3").text

    assert 'data-full="/_media/Photos/trip/d.png" data-kind="image"' in html
    assert 'data-key="trip/d.png"' in html
    assert "js/lightbox.js" in html
