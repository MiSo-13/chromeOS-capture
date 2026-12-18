"""원본 이미지와 주석을 분리하여 미리보기와 내보내기를 처리합니다."""

from __future__ import annotations

from dataclasses import dataclass
from math import hypot

from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import (
    QColor, QFont, QImage, QPainter, QPen, QPixmap, QPolygonF,
)
from PyQt6.QtWidgets import QGraphicsItem, QGraphicsScene, QGraphicsView, QInputDialog


@dataclass(frozen=True)
class Annotation:
    tool: str
    points: tuple[QPointF, ...]
    color: str
    width: int
    text: str = ""
    font_size: int = 18


def paint_annotation(painter: QPainter, item: Annotation) -> None:
    painter.save()
    color = QColor(item.color)
    if item.tool == "highlighter":
        color.setAlpha(90)
    pen = QPen(color, item.width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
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


def render_image(source: QImage, annotations: list[Annotation]) -> QImage:
    image = source.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    image.setDevicePixelRatio(1)
    painter = QPainter(image)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        for annotation in annotations:
            paint_annotation(painter, annotation)
    finally:
        painter.end()
    return image


class AnnotationLayer(QGraphicsItem):
    def __init__(self, canvas: Canvas):
        super().__init__()
        self.canvas = canvas

    def boundingRect(self) -> QRectF:
        return QRectF(self.canvas.sceneRect())

    def paint(self, painter, option, widget=None):
        painter.save()
        painter.setClipRect(self.boundingRect())
        for item in self.canvas.annotations:
            paint_annotation(painter, item)
        if self.canvas.preview is not None:
            paint_annotation(painter, self.canvas.preview)
        painter.restore()


class Canvas(QGraphicsView):
    changed = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.setRenderHints(QPainter.RenderHint.Antialiasing |
                            QPainter.RenderHint.TextAntialiasing |
                            QPainter.RenderHint.SmoothPixmapTransform)
        self.source = QImage()
        self.annotations: list[Annotation] = []
        self.redo_items: list[Annotation] = []
        self.preview: Annotation | None = None
        self.layer: AnnotationLayer | None = None
        self.tool = "rectangle"
        self.color = "#ff3030"
        self.stroke_width = 3
        self.font_size = 18
        self.fit_mode = True
        self.setBackgroundBrush(QColor("#303238"))

    def set_image(self, image: QImage) -> None:
        self.source = image.copy()
        self.source.setDevicePixelRatio(1)
        self.annotations.clear()
        self.redo_items.clear()
        self.preview = None
        self.scene().clear()
        self.scene().setSceneRect(QRectF(self.source.rect()))
        self.scene().addPixmap(QPixmap.fromImage(self.source))
        self.layer = AnnotationLayer(self)
        self.scene().addItem(self.layer)
        self.fit_image()
        self.changed.emit()

    def fit_image(self) -> None:
        self.fit_mode = True
        if not self.source.isNull():
            self.fitInView(self.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.fit_mode:
            self.fit_image()

    def wheelEvent(self, event):
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier and not self.source.isNull():
            self.fit_mode = False
            factor = 1.2 if event.angleDelta().y() > 0 else 1 / 1.2
            if 0.05 <= self.transform().m11() * factor <= 8:
                self.scale(factor, factor)
            event.accept()
        else:
            super().wheelEvent(event)

    def _point(self, event) -> QPointF:
        point = self.mapToScene(event.position().toPoint())
        return QPointF(max(0, min(self.source.width() - 1, point.x())),
                       max(0, min(self.source.height() - 1, point.y())))

    def _annotation(self, points, text="") -> Annotation:
        width = max(12, self.stroke_width * 4) if self.tool == "highlighter" else self.stroke_width
        return Annotation(self.tool, tuple(points), self.color, width, text, self.font_size)

    def _append(self, annotation: Annotation) -> None:
        self.annotations.append(annotation)
        self.redo_items.clear()
        self.layer.update()
        self.changed.emit()

    def mousePressEvent(self, event):
        if (event.button() != Qt.MouseButton.LeftButton or self.source.isNull()
                or not self.sceneRect().contains(self.mapToScene(event.position().toPoint()))):
            return super().mousePressEvent(event)
        point = self._point(event)
        if self.tool == "text":
            text, ok = QInputDialog.getMultiLineText(self, "텍스트 입력", "내용")
            if ok and text.strip():
                self._append(self._annotation([point], text))
        else:
            self.preview = self._annotation([point])
            self.layer.update()
        event.accept()

    def mouseMoveEvent(self, event):
        if self.preview is None:
            return super().mouseMoveEvent(event)
        point = self._point(event)
        previous = self.preview
        points = previous.points + (point,) if previous.tool in ("pen", "highlighter") else (previous.points[0], point)
        self.preview = Annotation(previous.tool, points, previous.color, previous.width,
                                  previous.text, previous.font_size)
        self.layer.update()
        event.accept()

    def mouseReleaseEvent(self, event):
        if self.preview is None or event.button() != Qt.MouseButton.LeftButton:
            return super().mouseReleaseEvent(event)
        self.mouseMoveEvent(event)
        item, self.preview = self.preview, None
        self._append(item)
        event.accept()

    def undo(self):
        if self.annotations:
            self.redo_items.append(self.annotations.pop())
            self.layer.update()
            self.changed.emit()

    def redo(self):
        if self.redo_items:
            self.annotations.append(self.redo_items.pop())
            self.layer.update()
            self.changed.emit()

    def result(self) -> QImage:
        return render_image(self.source, self.annotations)
