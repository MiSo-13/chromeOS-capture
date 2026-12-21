"""원본 픽셀을 보존하며 회전, 반전과 크기 조절을 적용합니다."""

from dataclasses import dataclass
from math import isclose, isfinite

from PyQt6.QtCore import QRect, QRectF, QSize, Qt
from PyQt6.QtGui import QImage, QPainter, QTransform

MAX_RESIZE_DIMENSION = 16_384
MAX_RESIZE_PIXELS = 64 * 1024 * 1024


@dataclass(frozen=True)
class ImageGeometry:
    matrix: QTransform
    size: QSize
    original_region: QRectF

    @classmethod
    def initial(cls, image: QImage):
        return cls(QTransform(), image.size(), QRectF(image.rect()))

    def transformed(self, crop: QRect, local: QTransform, size: QSize):
        # 현재 자르기 영역을 원본 좌표로 역변환해 다음 변환의 경계로 사용합니다.
        inverse, valid = self.matrix.inverted()
        if not valid:
            raise ValueError("이미지 변환을 계산할 수 없습니다.")
        region = inverse.mapRect(QRectF(crop)).intersected(self.original_region)
        matrix = self.matrix * local
        if (region.isEmpty() or not matrix.isInvertible()
                or not all(isfinite(value) for value in (matrix.m11(), matrix.m12(), matrix.m21(),
                                                        matrix.m22(), matrix.dx(), matrix.dy(), matrix.determinant()))):
            raise ValueError("이미지 변환 범위를 초과했습니다.")
        return ImageGeometry(matrix, QSize(size), region)


def geometry_operation(crop: QRect, operation: str, size: QSize | None = None):
    """현재 표시 영역을 새 이미지의 원점으로 옮기는 변환을 반환합니다."""
    width, height = crop.width(), crop.height()
    origin = QTransform.fromTranslate(-crop.x(), -crop.y())
    if operation == "rotate_left":
        local = QTransform(0, -1, 1, 0, 0, width)
        target = QSize(height, width)
    elif operation == "rotate_right":
        local = QTransform(0, 1, -1, 0, height, 0)
        target = QSize(height, width)
    elif operation == "flip_horizontal":
        local = QTransform(-1, 0, 0, 1, width, 0)
        target = crop.size()
    elif operation == "flip_vertical":
        local = QTransform(1, 0, 0, -1, 0, height)
        target = crop.size()
    elif operation == "resize" and size is not None:
        target = QSize(size)
        if (not 1 <= target.width() <= MAX_RESIZE_DIMENSION
                or not 1 <= target.height() <= MAX_RESIZE_DIMENSION
                or target.width() * target.height() > MAX_RESIZE_PIXELS):
            raise ValueError("크기 범위를 초과했습니다.")
        local = QTransform.fromScale(target.width() / width, target.height() / height)
    else:
        raise ValueError("지원하지 않는 이미지 변환입니다.")
    return origin * local, target


def render_geometry(original: QImage, geometry: ImageGeometry) -> QImage:
    if original.isNull():
        return QImage()
    if geometry == ImageGeometry.initial(original):
        return QImage(original)
    image = QImage(geometry.size, QImage.Format.Format_ARGB32_Premultiplied)
    if image.isNull():
        raise MemoryError("이미지 변환 메모리가 부족합니다.")
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    try:
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        matrix = geometry.matrix
        # 90도 회전/반전에서는 보간 없이 정확한 픽셀을 유지합니다.
        pixel_aligned = (
            isclose(abs(matrix.m11()) + abs(matrix.m21()), 1.0)
            and isclose(abs(matrix.m12()) + abs(matrix.m22()), 1.0)
            and isclose(matrix.dx(), round(matrix.dx()), abs_tol=1e-9)
            and isclose(matrix.dy(), round(matrix.dy()), abs_tol=1e-9)
        )
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, not pixel_aligned)
        painter.setTransform(matrix)
        painter.drawImage(geometry.original_region, original, geometry.original_region)
    finally:
        painter.end()
    return image
