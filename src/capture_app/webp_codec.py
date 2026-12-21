"""Qt WebP 플러그인의 OS 의존성 대신 Pillow의 WebP 코덱을 사용합니다."""

from io import BytesIO
from pathlib import Path

from PIL import Image
from PyQt6.QtGui import QImage

# 크기 조절 한도와 동일한 픽셀 수로 대용량 WebP 디코딩을 제한합니다.
MAX_WEBP_PIXELS = 64 * 1024 * 1024


def encode_webp(image: QImage, quality: int) -> bytes:
    rgba = image.convertToFormat(QImage.Format.Format_RGBA8888)
    if rgba.isNull():
        raise MemoryError("WebP 이미지 메모리가 부족합니다.")
    pixels = rgba.constBits()
    pixels.setsize(rgba.sizeInBytes())
    try:
        # QImage의 RGBA 픽셀을 복제하지 않고 Pillow에 전달합니다.
        with Image.frombuffer("RGBA", (rgba.width(), rgba.height()), memoryview(pixels),
                              "raw", "RGBA", rgba.bytesPerLine(), 1) as source:
            with BytesIO() as encoded:
                source.save(encoded, format="WEBP", quality=quality)
                return encoded.getvalue()
    except (OSError, ValueError, KeyError) as exc:
        raise OSError(f"WebP 저장 실패: {exc}") from exc


def read_webp(path: Path) -> QImage:
    try:
        with Image.open(path, formats=["WEBP"]) as source:
            if source.width * source.height > MAX_WEBP_PIXELS:
                return QImage()
            with source.convert("RGBA") as rgba:
                raw = rgba.tobytes()
                # Python 버퍼 수명과 분리해 편집기에서 독립적으로 사용할 수 있게 합니다.
                return QImage(raw, rgba.width, rgba.height, rgba.width * 4,
                              QImage.Format.Format_RGBA8888).copy()
    except (OSError, ValueError, KeyError, MemoryError, Image.DecompressionBombError):
        return QImage()
