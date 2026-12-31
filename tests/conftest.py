import os

import pytest
from PIL import Image

from zeitgeist.app import create_app
from zeitgeist.config import Config, Root


def make_img(path, size=(40, 20), color="red", mtime=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color).save(path)
    if mtime:
        os.utime(path, (mtime, mtime))


@pytest.fixture
def photos(tmp_path):
    root = tmp_path / "photos"
    make_img(root / "a.jpg", mtime=1000)
    make_img(root / "b.png", size=(20, 40), mtime=3000)
    make_img(root / "sub" / "c.jpg", mtime=2000)
    (root / "notes.txt").write_text("not an image")
    (root / "broken.jpg").write_text("not really a jpg")
    return root


@pytest.fixture
def config(tmp_path, photos):
    return Config(roots=[Root("Photos", photos)], data_dir=tmp_path / "data")


@pytest.fixture
def client(config):
    return create_app(config).test_client()
