"""주석 모델 및 원본 픽셀 합성 엔진을 관리합니다."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from math import hypot

from PyQt6.QtCore import QPointF, QRect, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter, QPen, QPolygonF, QTransform


@dataclass(frozen=True)
class Annotation:
    tool: str
    points: tuple[QPointF, ...]
    color: str
    width: int
    text: str = ""
    font_size: int = 18
    fill: bool = False
    opacity: int = 100
    effect_strength: int = 20
    matrix: QTransform = field(default_factory=QTransform)
    image: QImage | None = None


EFFECT_TOOLS = frozenset({"mosaic", "blur", "redact"})


def _check_mark(item: Annotation) -> tuple[QPolygonF, float]:
    # 글꼴 대신 선으로 그려 환경에 상관없이 같은 체크 모양을 표시합니다.
    size = item.font_size
    center = item.points[0]
    points = QPolygonF([
        center + QPointF(-size * 0.42, -size * 0.02),
        center + QPointF(-size * 0.12, size * 0.29),
        center + QPointF(size * 0.42, -size * 0.29),
    ])
    return points, max(1.0, size * 0.16)


def paint_annotation(painter: QPainter, item: Annotation) -> None:
    painter.save()
    painter.setTransform(item.matrix, True)
    if item.tool == "image":
        if item.image is not None and not item.image.isNull():
            painter.setOpacity(item.opacity / 100)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawImage(_local_bounds(item), item.image, QRectF(item.image.rect()))
        painter.restore()
        return
    color = QColor(item.color)
    color.setAlpha(round(255 * item.opacity / 100 * (0.35 if item.tool == "highlighter" else 1)))
    pen = QPen(color, item.width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    if item.fill and item.tool in ("rectangle", "ellipse"):
        painter.setBrush(color)
    start, end = item.points[0], item.points[-1]
    rect = QRectF(start, end).normalized()
    if item.tool == "rectangle":
        painter.drawRect(rect)
    elif item.tool == "ellipse":
        painter.drawEllipse(rect)
    elif item.tool in ("line", "arrow"):
        painter.drawLine(start, end)
        if item.tool == "arrow":
            dx, dy = end.x() - start.x(), end.y() - start.y()
            length = hypot(dx, dy)
            if length > 0:
                ux, uy = dx / length, dy / length
                size = min(length, max(12, item.width * 4))
                left = QPointF(end.x() - size * ux - size * 0.45 * uy,
                               end.y() - size * uy + size * 0.45 * ux)
                right = QPointF(end.x() - size * ux + size * 0.45 * uy,
                                end.y() - size * uy - size * 0.45 * ux)
                painter.drawPolyline(QPolygonF([left, end, right]))
    elif item.tool == "check":
        points, width = _check_mark(item)
        pen.setWidthF(width)
        painter.setPen(pen)
        painter.drawPolyline(points)
    elif item.tool == "number":
        bounds = _local_bounds(item)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawEllipse(bounds)
        font = QFont()
        font.setPixelSize(item.font_size)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor("black") if color.lightness() > 155 else QColor("white"))
        painter.drawText(bounds, Qt.AlignmentFlag.AlignCenter.value, item.text)
    elif item.tool == "text":
        font = QFont()
        font.setPixelSize(item.font_size)
        painter.setFont(font)
        metrics = painter.fontMetrics()
        for index, line in enumerate(item.text.splitlines()):
            painter.drawText(start + QPointF(0, metrics.ascent() + index * metrics.lineSpacing()), line)
    elif len(item.points) == 1:
        painter.drawPoint(start)
    else:
        painter.drawPolyline(QPolygonF(list(item.points)))
    painter.restore()


def _local_bounds(item: Annotation) -> QRectF:
    """텍스트의 실제 글꼴 크기와 도형의 좌표를 사용합니다."""
    if item.tool == "check":
        points, width = _check_mark(item)
        return points.boundingRect().adjusted(-width / 2, -width / 2, width / 2, width / 2)
    if item.tool == "number":
        font = QFont()
        font.setPixelSize(item.font_size)
        font.setBold(True)
        metrics = QFontMetricsF(font)
        diameter = max(metrics.height(), metrics.horizontalAdvance(item.text)) + 10
        center = item.points[0]
        return QRectF(center.x() - diameter / 2, center.y() - diameter / 2,
                      diameter, diameter)
    if item.tool == "text":
        font = QFont()
        font.setPixelSize(item.font_size)
        metrics = QFontMetricsF(font)
        lines = item.text.splitlines() or [""]
        return QRectF(item.points[0].x(), item.points[0].y(),
                      max(1.0, max(metrics.horizontalAdvance(line) for line in lines)),
                      metrics.height() + (len(lines) - 1) * metrics.lineSpacing())
    xs = [point.x() for point in item.points]
    ys = [point.y() for point in item.points]
    return QRectF(QPointF(min(xs), min(ys)), QPointF(max(xs), max(ys)))


def annotation_bounds(item: Annotation) -> QRectF:
    return item.matrix.mapRect(_local_bounds(item))


def transform_annotation(item: Annotation, matrix: QTransform) -> Annotation:
    # 원래 좌표와 글자/선 속성을 보존하여 변환 후에도 객체를 수정할 수 있습니다.
    return replace(item, matrix=item.matrix * matrix)


def move_annotation(item: Annotation, delta: QPointF) -> Annotation:
    inverse, valid = item.matrix.inverted()
    if not valid:
        return item
    local_delta = inverse.map(delta) - inverse.map(QPointF())
    return replace(item, points=tuple(point + local_delta for point in item.points))


def resize_annotation(item: Annotation, end: QPointF) -> Annotation:
    """변환된 영역 도구의 왼쪽 위를 고정하고 오른쪽 아래를 이동합니다."""
    bounds = annotation_bounds(item)
    start = bounds.topLeft()
    target = QPointF(max(start.x() + 1, end.x()), max(start.y() + 1, end.y()))
    if item.tool == "image" and not bounds.isEmpty():
        # 사진은 가로세로 비율을 유지합니다.
        ratio = min((target.x() - start.x()) / bounds.width(),
                    (target.y() - start.y()) / bounds.height())
        target = start + QPointF(bounds.width() * ratio, bounds.height() * ratio)
    inverse, valid = item.matrix.inverted()
    if not valid:
        return item
    local = inverse.mapRect(QRectF(start, target))
    return replace(item, points=(local.topLeft(), local.bottomRight()))


def effect_region(item: Annotation, image: QImage) -> QRect:
    return annotation_bounds(item).toAlignedRect().intersected(image.rect())


def apply_effect(image: QImage, item: Annotation) -> None:
    """합성된 픽셀을 처리하며 가리기 도구는 항상 불투명하게 덮습니다."""
    region = effect_region(item, image)
    if region.isEmpty():
        return
    patch = None
    if item.tool != "redact":
        size = max(8, min(64, item.effect_strength))
        scale_x = hypot(item.matrix.m11(), item.matrix.m21())
        scale_y = hypot(item.matrix.m12(), item.matrix.m22())
        block_x = max(1, round(size * scale_x))
        block_y = max(1, round(size * scale_y))
        width = max(1, (region.width() + block_x - 1) // block_x)
        height = max(1, (region.height() + block_y - 1) // block_y)
        mode = (Qt.TransformationMode.FastTransformation if item.tool == "mosaic"
                else Qt.TransformationMode.SmoothTransformation)
        patch = image.copy(region).scaled(width, height, Qt.AspectRatioMode.IgnoreAspectRatio,
                                         Qt.TransformationMode.SmoothTransformation)
        patch = patch.scaled(region.size(), Qt.AspectRatioMode.IgnoreAspectRatio, mode)
        if patch.isNull():
            raise MemoryError("효과를 적용할 메모리가 부족합니다.")
    painter = QPainter(image)
    try:
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        if patch is None:
            painter.fillRect(region, QColor("black"))
        else:
            painter.drawImage(region.topLeft(), patch)
    finally:
        painter.end()


def render_image(source: QImage, annotations: list[Annotation]) -> QImage:
    if source.isNull():
        return QImage()
    # 원본 메타데이터나 편집 객체를 결과 파일에 포함하지 않고 픽셀만 합성합니다.
    image = QImage(source.size(), QImage.Format.Format_ARGB32_Premultiplied)
    if image.isNull():
        raise MemoryError("이미지 편집에 필요한 메모리가 부족합니다.")
    painter = QPainter(image)
    try:
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        painter.drawImage(QRectF(image.rect()), source, QRectF(source.rect()))
    finally:
        painter.end()
    # 효과는 앞서 그린 주석까지 포함한 픽셀을 대상으로 순서대로 적용합니다.
    painter = QPainter()
    try:
        for annotation in annotations:
            if annotation.tool in EFFECT_TOOLS:
                if painter.isActive():
                    painter.end()
                apply_effect(image, annotation)
            else:
                if not painter.isActive():
                    if not painter.begin(image):
                        raise MemoryError("이미지를 편집할 수 없습니다.")
                    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
                paint_annotation(painter, annotation)
    finally:
        if painter.isActive():
            painter.end()
    return image

