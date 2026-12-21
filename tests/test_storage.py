from datetime import datetime
from random import Random

import pytest

from PyQt6.QtGui import QColor, QImage, QImageReader

from capture_app.export_options import filename_stem, format_path
from capture_app.storage import export_image, next_filename, read_image


@pytest.mark.parametrize("image_format, extension, codec", [
    ("png", ".png", b"png"),
    ("jpg", ".jpg", b"jpeg"),
    ("webp", ".webp", b"webp"),
])
def test_export_formats_and_transparency(tmp_path, image_format, extension, codec):
    image = QImage(64, 64, QImage.Format.Format_ARGB32)
    image.fill(QColor(0, 0, 0, 0))
    for y in range(32):
        for x in range(64):
            image.setPixelColor(x, y, QColor(255, 0, 0, 255))
    path = tmp_path / f"capture{extension}"
    export_image(image, path, image_format, 90)
    if image_format == "webp":
        assert path.read_bytes()[8:12] == b"WEBP"
    else:
        assert bytes(QImageReader.imageFormat(str(path))) == codec
    result = read_image(path)
    assert result.size() == image.size()
    if image_format == "jpg":
        assert result.pixelColor(20, 50) == QColor("white")
    else:
        assert result.pixelColor(20, 50).alpha() == 0
    assert result.pixelColor(20, 10).red() >= 245
    assert image.pixelColor(20, 50).alpha() == 0  # 클립보드/원본은 변경하지 않습니다.


@pytest.mark.parametrize("image_format", ["jpg", "webp"])
def test_quality_changes_encoded_size(tmp_path, image_format):
    rng = Random(2026)
    image = QImage(96, 96, QImage.Format.Format_RGB32)
    for y in range(image.height()):
        for x in range(image.width()):
            image.setPixelColor(x, y, QColor(*(rng.randrange(256) for _ in range(3))))
    low = tmp_path / f"low.{image_format}"
    high = tmp_path / f"high.{image_format}"
    export_image(image, low, image_format, 15)
    export_image(image, high, image_format, 95)
    assert low.stat().st_size < high.stat().st_size
    assert read_image(low).size() == read_image(high).size() == image.size()


def test_custom_filename_and_collisions(tmp_path):
    now = datetime(2026, 12, 21, 9, 5, 3)
    pattern = "캡처_{year}-{month}-{day}_{hour}{minute}{second}"
    first = next_filename(tmp_path, now, image_format="webp", pattern=pattern)
    assert first.name == "캡처_2026-12-21_090503.webp"
    first.write_bytes(b"existing")
    second = next_filename(tmp_path, now, image_format="webp", pattern=pattern)
    assert second.name == "캡처_2026-12-21_090503_01.webp"
    second.symlink_to(tmp_path / "missing")
    assert next_filename(tmp_path, now, image_format="webp", pattern=pattern).name.endswith("_02.webp")
    assert first.read_bytes() == b"existing"


@pytest.mark.parametrize("pattern", ["../outside", "a/b", "a\\b", "{unknown}", "{date", "",
                                      "name\n", "CON", "파일" * 40, "capture.png"])
def test_invalid_filename_patterns(pattern):
    with pytest.raises(ValueError):
        filename_stem(pattern)


def test_format_path_respects_chosen_filter(tmp_path):
    assert format_path(tmp_path / "capture.png", "jpg").name == "capture.jpg"
    assert format_path(tmp_path / "capture.JPEG", "jpg").name == "capture.JPEG"
    assert format_path(tmp_path / "capture.v2", "webp").name == "capture.v2.webp"
    assert format_path(tmp_path / "capture", "png").name == "capture.png"


def test_failed_encoding_preserves_existing_file(tmp_path, monkeypatch):
    from capture_app import storage

    class FailingWriter:
        def __init__(self, device, codec):
            self.device = device

        def setQuality(self, quality):
            pass

        def write(self, image):
            self.device.write(b"partial")
            return False

        def errorString(self):
            return "encoder failure"

    image = QImage(10, 10, QImage.Format.Format_RGB32)
    image.fill(QColor("white"))
    path = tmp_path / "existing.jpg"
    path.write_bytes(b"original")
    monkeypatch.setattr(storage, "QImageWriter", FailingWriter)
    with pytest.raises(OSError):
        export_image(image, path, "jpg")
    assert path.read_bytes() == b"original"


def test_export_rejects_mismatched_extension_and_symlink(tmp_path):
    image = QImage(2, 2, QImage.Format.Format_RGB32)
    image.fill(QColor("white"))
    path = tmp_path / "file.png"
    with pytest.raises(ValueError):
        export_image(image, path, "jpg")
    assert not path.exists()
    target = tmp_path / "target.png"
    target.write_bytes(b"existing")
    path.symlink_to(target)
    with pytest.raises(OSError):
        export_image(image, path, "png")
    assert target.read_bytes() == b"existing"

def test_webp_encoding_failure_preserves_existing_file(tmp_path, monkeypatch):
    from capture_app import storage

    def fail(*args):
        raise OSError("encoder failure")

    image = QImage(10, 10, QImage.Format.Format_RGB32)
    image.fill(QColor("white"))
    path = tmp_path / "existing.webp"
    path.write_bytes(b"original")
    monkeypatch.setattr(storage, "encode_webp", fail)
    with pytest.raises(OSError):
        export_image(image, path, "webp")
    assert path.read_bytes() == b"original"
