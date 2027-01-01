import os
import shutil
from pathlib import Path

import pytest
from click.testing import CliRunner
from PIL import Image as PillowImage
from sqlalchemy import select
from sqlalchemy.orm import Session

from zeitgeister.cli import main
from zeitgeister.config import load_config
from zeitgeister.models import Gallery
from zeitgeister.scanning import FilesystemScanner, InvalidSubdirError
from zeitgeister.scanning import service as service_module
from zeitgeister.storage import SqliteStorage
from zeitgeister.storage.schema import Image, ImageRating, Media, Video


def write(path: Path, content: bytes = b"data") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


def scanned(root: Path, subdir: str = "", recursive: bool = True) -> list[str]:
    gallery = Gallery(name="A", path=root, recursive=recursive)
    return [file.path for file in FilesystemScanner().scan(gallery, subdir).files]


def test_scanner_recursion_case_and_ignored_files(tmp_path):
    for name in ("a.JPG", "b.webm", "notes.txt", ".hidden.png", ".dir/c.png"):
        write(tmp_path / name)
    write(tmp_path / "sub/d.Png")
    write(tmp_path / "sub/deeper/e.gif")

    assert scanned(tmp_path) == ["a.JPG", "b.webm", "sub/d.Png", "sub/deeper/e.gif"]
    assert scanned(tmp_path, "sub") == ["sub/d.Png", "sub/deeper/e.gif"]
    assert scanned(tmp_path, recursive=False) == ["a.JPG", "b.webm"]
    with pytest.raises(InvalidSubdirError):
        scanned(tmp_path, "sub", recursive=False)


def test_reserved_directory_names_are_skipped(tmp_path):
    write(tmp_path / "originals.html/a.jpg")
    gallery = Gallery(name="A", path=tmp_path, recursive=True)

    result = FilesystemScanner().scan(gallery)

    assert result.files == []
    assert [warning.path for warning in result.warnings] == ["originals.html"]
    with pytest.raises(InvalidSubdirError):
        scanned(tmp_path, "originals.html")


def test_scanner_symlinks_and_rejected_subdirs(tmp_path):
    root = tmp_path / "root"
    write(root / "real/a.jpg")
    write(tmp_path / "outside/secret.jpg")
    (root / "inside.jpg").symlink_to(root / "real/a.jpg")
    (root / "escape.jpg").symlink_to(tmp_path / "outside/secret.jpg")
    (root / "escape_dir").symlink_to(tmp_path / "outside")
    (root / "inner_dir").symlink_to(root / "real")

    assert scanned(root) == ["inside.jpg", "real/a.jpg"]
    for subdir in ("..", "real/../..", "/etc", ".hidden", "escape_dir", "inner_dir"):
        with pytest.raises(InvalidSubdirError):
            scanned(root, subdir)


@pytest.fixture
def site(tmp_path, config_yaml, make_app):
    """A running app over the recursive "Photos" gallery, plus its database."""

    class Site:
        root = tmp_path / "photos"
        client = make_app(config_yaml).test_client()
        storage = SqliteStorage(load_config(config_yaml).database_url)

        def get(self, path: str = "/Photos/index.html") -> str:
            response = self.client.get(path)
            assert response.status_code == 200
            return response.text

        def media(self) -> dict[str, Media]:
            with Session(self.storage.engine) as session:
                return {row.file_path: row for row in session.scalars(select(Media))}

        def rate(self, path: str, rating: int) -> None:
            row = self.media()[path]
            with Session(self.storage.engine) as session, session.begin():
                session.add(
                    ImageRating(
                        user_id=1,
                        media_id=row.mid,
                        image_sha256=row.sha256,
                        rating=rating,
                        flagged=True,
                    )
                )

        def ratings(self) -> list[tuple[int | None, int, bool]]:
            with Session(self.storage.engine) as session:
                return [
                    (r.media_id, r.rating, r.flagged)
                    for r in session.scalars(select(ImageRating))
                ]

    yield Site()
    Site.storage.close()


def test_page_records_media_once(site, monkeypatch):
    PillowImage.new("RGB", (4, 3)).save(site.root / "cat.png")
    write(site.root / "trip/clip.mp4")

    page = site.get()

    assert 'href="/Photos/cat.png"' in page
    assert 'href="/Photos/trip/"' in page
    assert "added 2, updated 0" in page
    rows = site.media()
    with Session(site.storage.engine) as session:
        image = session.scalars(select(Image)).one()
        video = session.scalars(select(Video)).one()
    assert (image.mid, image.width, image.height) == (rows["cat.png"].mid, 4, 3)
    assert video.mid == rows["trip/clip.mp4"].mid

    def no_hashing(path):
        raise AssertionError(f"rehashed {path}")

    monkeypatch.setattr(service_module, "_hash", no_hashing)
    assert "added 0, updated 0, moved 0, restored 0, missing 0, total 2" in site.get()


def test_change_remove_and_restore_preserve_rating(site, tmp_path):
    cat = write(site.root / "cat.jpg", b"cat")
    site.get()
    site.rate("cat.jpg", 4)
    mid = site.media()["cat.jpg"].mid

    shutil.move(cat, tmp_path / "away.jpg")
    assert "missing 1, total 0" in site.get()
    assert site.media()["cat.jpg"].missing
    assert site.ratings() == [(mid, 4, True)]

    shutil.move(tmp_path / "away.jpg", cat)
    assert "restored 1, missing 0, total 1" in site.get()

    cat.write_bytes(b"a different cat")
    assert "updated 1" in site.get()
    # The rating belongs to the old content, which is no longer anywhere.
    assert site.ratings() == [(None, 4, True)]


def test_moved_file_keeps_its_row_and_rating(site):
    write(site.root / "cat.jpg", b"cat")
    site.get()
    site.rate("cat.jpg", 5)
    mid = site.media()["cat.jpg"].mid

    (site.root / "pets").mkdir()
    (site.root / "cat.jpg").rename(site.root / "pets/tom.jpg")

    assert "added 0, updated 0, moved 1, restored 0, missing 0" in site.get()
    assert [(path, row.mid) for path, row in site.media().items()] == [
        ("pets/tom.jpg", mid)
    ]
    assert site.ratings() == [(mid, 5, True)]


def test_duplicates_share_a_rating_that_follows_the_survivor(site):
    write(site.root / "a.jpg", b"same")
    write(site.root / "b.jpg", b"same")
    site.get()
    site.rate("a.jpg", 3)
    rows = site.media()
    assert rows["a.jpg"].sha256 == rows["b.jpg"].sha256

    (site.root / "a.jpg").unlink()
    site.get()

    assert site.ratings() == [(rows["b.jpg"].mid, 3, True)]


def test_subdirectory_scan_only_marks_its_own_files(site):
    top = write(site.root / "top.jpg", b"1")
    nested = write(site.root / "sub/nested.jpg", b"2")
    site.get()
    top.unlink()
    nested.unlink()

    assert "missing 1" in site.get("/Photos/sub/index.html")

    rows = site.media()
    assert rows["sub/nested.jpg"].missing
    assert not rows["top.jpg"].missing


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores permissions")
def test_unreadable_directory_keeps_its_rows(site):
    write(site.root / "locked/a.jpg")
    site.get()
    (site.root / "locked").chmod(0)
    try:
        page = site.get()
    finally:
        (site.root / "locked").chmod(0o755)

    assert "locked: cannot read directory" in page
    assert not site.media()["locked/a.jpg"].missing


def test_directory_urls_and_unknown_pages(site):
    write(site.root / "sub/a.jpg")

    assert 'href="/Photos/sub/"' in site.get("/Photos/")
    for url in ("/Photos/sub/", "/Photos/sub/index.html"):
        assert 'href="/Photos/sub/a.jpg"' in site.get(url)
    for url in ("/Nope/index.html", "/Photos/nope/", "/Photos/.git/index.html"):
        assert site.client.get(url).status_code == 404


def test_build_scans_galleries_and_fails_on_unreadable_root(tmp_path, config_yaml):
    write(tmp_path / "photos/a.jpg")
    arguments = ["--config", str(config_yaml), "build"]

    result = CliRunner().invoke(main, arguments)

    assert result.exit_code == 0
    assert "Photos: added 1, updated 0" in result.output

    if os.geteuid() == 0:
        return
    (tmp_path / "photos").chmod(0)
    try:
        # The config check only needs the directory to exist.
        result = CliRunner().invoke(main, arguments)
    finally:
        (tmp_path / "photos").chmod(0o755)
    assert result.exit_code == 1
    assert "Unreadable gallery root: Photos" in result.output
