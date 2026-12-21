"""파일명 충돌을 피하고 선택한 형식으로 이미지를 저장합니다."""

from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import QIODevice, QSaveFile, Qt
from PyQt6.QtGui import QImage, QImageWriter, QPainter

from capture_app.export_options import (
    DEFAULT_FILENAME_PATTERN, DEFAULT_FORMAT, DEFAULT_QUALITY, FORMATS, filename_stem,
    format_from_path,
)
from capture_app.webp_codec import encode_webp, read_webp


def next_filename(directory: Path, now: datetime | None = None, *,
                  image_format: str = DEFAULT_FORMAT, pattern: str = DEFAULT_FILENAME_PATTERN) -> Path:
    if image_format not in FORMATS:
        raise ValueError("지원하지 않는 저장 형식입니다.")
    stem = filename_stem(pattern, now)
    extension = FORMATS[image_format].extension
    path = directory / f"{stem}{extension}"
    number = 1
    while path.exists() or path.is_symlink():
        path = directory / f"{stem}_{number:02d}{extension}"
        number += 1
    return path


def read_image(path: Path) -> QImage:
    if format_from_path(path) == "webp":
        return read_webp(path)
    return QImage(str(path))


def _flatten_jpg(image: QImage) -> QImage:
    if not image.hasAlphaChannel():
        return image
    # JPG는 투명도를 지원하지 않으므로 흰색 배경에 합성합니다.
    opaque = QImage(image.size(), QImage.Format.Format_RGB32)
    if opaque.isNull():
        raise MemoryError("JPG 이미지 메모리가 부족합니다.")
    opaque.fill(Qt.GlobalColor.white)
    painter = QPainter(opaque)
    try:
        painter.drawImage(opaque.rect(), image, image.rect())
    finally:
        painter.end()
    return opaque


def export_image(image: QImage, path: Path, image_format: str, quality: int = DEFAULT_QUALITY) -> None:
    if image.isNull():
        raise OSError("저장할 이미지가 없습니다.")
    if image_format not in FORMATS or path.suffix.lower() not in FORMATS[image_format].extensions:
        raise ValueError("저장 형식과 파일 확장자가 일치하지 않습니다.")
    if path.is_symlink():
        raise OSError("심볼릭 링크에 저장할 수 없습니다.")
    if image_format != "png" and not 1 <= quality <= 100:
        raise ValueError("이미지 품질은 1~100 사이여야 합니다.")
    if image_format == "jpg":
        image = _flatten_jpg(image)
    encoded = encode_webp(image, quality) if image_format == "webp" else None
    output = QSaveFile(str(path))
    if not output.open(QIODevice.OpenModeFlag.WriteOnly):
        raise OSError(output.errorString())
    if encoded is not None:
        if output.write(encoded) != len(encoded):
            output.cancelWriting()
            raise OSError(output.errorString())
    else:
        writer = QImageWriter(output, FORMATS[image_format].codec)
        if image_format == "jpg":
            writer.setQuality(quality)
        if not writer.write(image):
            output.cancelWriting()
            raise OSError(f"{FORMATS[image_format].label} 저장 실패: {writer.errorString()}")
    if not output.commit():
        raise OSError(output.errorString())


def export_png(image: QImage, path: Path) -> None:
    export_image(image, path, "png")
