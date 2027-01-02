import hashlib
from pathlib import Path

import pytest
from PIL import Image

from zeitgeister.thumbnails import ThumbnailError, ThumbnailService


def save(path: Path, size: tuple[int, int], **options) -> str:
    Image.new("RGB", size, "red").save(path, **options)
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def service(tmp_path):
    return ThumbnailService(tmp_path / "data", 100, 80, 80)


def test_fits_limits_without_upscaling_and_is_cached(tmp_path, service):
    large, small = tmp_path / "large.jpg", tmp_path / "small.png"
    large_hash, small_hash = save(large, (400, 200)), save(small, (10, 20))

    target = service.ensure(large_hash, large)

    assert target == (
        tmp_path / "data/thumbnails" / large_hash[:2] / f"{large_hash}-100x80-fill.webp"
    )
    with Image.open(target) as image:
        assert (image.format, image.size) == ("WEBP", (160, 80))
    with Image.open(service.ensure(small_hash, small)) as image:
        assert image.size == (10, 20)
    large.unlink()
    assert service.ensure(large_hash, large) == target


def test_wide_images_keep_enough_height_for_a_square_crop(tmp_path, service):
    wide = tmp_path / "wide.jpg"
    sha256 = save(wide, (1000, 100))

    with Image.open(service.ensure(sha256, wide)) as image:
        assert image.size == (200, 20)  # long side capped at twice the box


def test_applies_exif_orientation(tmp_path, service):
    exif = Image.Exif()
    exif[0x0112] = 6  # rotate 90 degrees
    photo = tmp_path / "photo.jpg"
    sha256 = save(photo, (400, 200), exif=exif)

    with Image.open(service.ensure(sha256, photo)) as image:
        assert image.size == (80, 160)


def test_rejects_damaged_or_changed_files(tmp_path, service):
    broken = tmp_path / "broken.jpg"
    broken.write_bytes(b"not an image")

    with pytest.raises(ThumbnailError):
        service.ensure(hashlib.sha256(broken.read_bytes()).hexdigest(), broken)
    with pytest.raises(ThumbnailError, match="changed"):
        service.ensure("0" * 64, broken)
    assert not list((tmp_path / "data").rglob("*.*"))
