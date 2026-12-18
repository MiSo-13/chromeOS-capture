"""원본 이미지와 주석을 분리하여 미리보기와 내보내기를 처리합니다."""

from __future__ import annotations

from dataclasses import dataclass, replace
from math import hypot

from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import (
    QColor, QFont, QFontMetricsF, QImage, QPainter, QPen, QPixmap, QPolygonF,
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
    fill: bool = False
    opacity: int = 100


def paint_annotation(painter: QPainter, item: Annotation) -> None:
    painter.save()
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


def annotation_bounds(item: Annotation) -> QRectF:
    """텍스트의 실제 글꼴 크기와 도형의 좌표를 사용합니다."""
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


def move_annotation(item: Annotation, delta: QPointF) -> Annotation:
    return replace(item, points=tuple(point + delta for point in item.points))


def resize_annotation(item: Annotation, end: QPointF) -> Annotation:
    """사각형과 타원의 왼쪽 위를 고정하고 오른쪽 아래를 이동합니다."""
    bounds = annotation_bounds(item)
    start = bounds.topLeft()
    target = QPointF(max(start.x() + 1, end.x()), max(start.y() + 1, end.y()))
    return replace(item, points=(start, target))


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
        for index, item in enumerate(self.canvas.annotations):
            if index == self.canvas.drag_index and self.canvas.preview is not None:
                paint_annotation(painter, self.canvas.preview)
            else:
                paint_annotation(painter, item)
        if self.canvas.preview is not None and self.canvas.drag_index is None:
            paint_annotation(painter, self.canvas.preview)
        selected = self.canvas.selected_item()
        if selected is not None:
            if self.canvas.drag_index is not None and self.canvas.preview is not None:
                selected = self.canvas.preview
            bounds = annotation_bounds(selected)
            pen = QPen(QColor("#2563eb"), 1, Qt.PenStyle.DashLine)
            pen.setCosmetic(True)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(bounds.adjusted(-2, -2, 2, 2))
            if selected.tool in ("rectangle", "ellipse"):
                painter.setPen(QPen(QColor("#2563eb"), 1))
                painter.setBrush(QColor("white"))
                painter.drawRect(self.canvas.resize_handle(selected))
        painter.restore()


class Canvas(QGraphicsView):
    changed = pyqtSignal()
    selection_changed = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.setRenderHints(QPainter.RenderHint.Antialiasing |
                            QPainter.RenderHint.TextAntialiasing |
                            QPainter.RenderHint.SmoothPixmapTransform)
        self.source = QImage()
        self.annotations: list[Annotation] = []
        self.undo_items: list[list[Annotation]] = []
        self.redo_items: list[list[Annotation]] = []
        self.selected_index: int | None = None
        self.drag_index: int | None = None
        self.drag_origin = QPointF()
        self.resizing = False
        self.preview: Annotation | None = None
        self.layer: AnnotationLayer | None = None
        self.tool = "rectangle"
        self.color = "#ff3030"
        self.stroke_width = 3
        self.font_size = 18
        self.fill = False
        self.opacity = 100
        self.fit_mode = True
        self.setBackgroundBrush(QColor("#303238"))

    def set_image(self, image: QImage) -> None:
        self.source = image.copy()
        self.source.setDevicePixelRatio(1)
        self.annotations.clear()
        self.undo_items.clear()
        self.redo_items.clear()
        self.selected_index = None
        self.drag_index = None
        self.preview = None
        self.scene().clear()
        self.scene().setSceneRect(QRectF(self.source.rect()))
        self.scene().addPixmap(QPixmap.fromImage(self.source))
        self.layer = AnnotationLayer(self)
        self.scene().addItem(self.layer)
        self.fit_image()
        self.changed.emit()
        self.selection_changed.emit()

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

    def set_tool(self, tool: str) -> None:
        self.cancel_gesture()
        self.tool = tool
        self.select(None)
        self.setCursor(Qt.CursorShape.ArrowCursor if tool == "select" else Qt.CursorShape.CrossCursor)

    def selected_item(self) -> Annotation | None:
        if self.selected_index is None or self.selected_index >= len(self.annotations):
            return None
        return self.annotations[self.selected_index]

    def select(self, index: int | None) -> None:
        self.selected_index = index
        if self.layer is not None:
            self.layer.update()
        self.selection_changed.emit()

    def resize_handle(self, item: Annotation) -> QRectF:
        center = annotation_bounds(item).bottomRight()
        size = 8 / max(0.01, abs(self.transform().m11()))
        return QRectF(center.x() - size / 2, center.y() - size / 2, size, size)

    def _hit(self, point: QPointF) -> int | None:
        # 가장 위에 그려진 객체를 먼저 선택합니다.
        margin = 6 / max(0.01, abs(self.transform().m11()))
        for index in range(len(self.annotations) - 1, -1, -1):
            item = self.annotations[index]
            padding = max(margin, item.width / 2)
            if annotation_bounds(item).adjusted(-padding, -padding, padding, padding).contains(point):
                return index
        return None

    def _annotation(self, points, text="") -> Annotation:
        width = max(12, self.stroke_width * 4) if self.tool == "highlighter" else self.stroke_width
        return Annotation(self.tool, tuple(points), self.color, width, text,
                          self.font_size, self.fill, self.opacity)

    def _commit(self, annotations: list[Annotation]) -> None:
        if annotations == self.annotations:
            return
        # 이동이나 속성 변경도 그리기와 동일하게 한 번의 작업으로 기록합니다.
        self.undo_items.append(self.annotations.copy())
        if len(self.undo_items) > 100:
            self.undo_items.pop(0)
        self.annotations = annotations
        self.redo_items.clear()
        self.layer.update()
        self.changed.emit()

    def _append(self, annotation: Annotation) -> None:
        self._commit([*self.annotations, annotation])

    def replace_selected(self, **changes) -> None:
        item = self.selected_item()
        if item is None:
            return
        updated = self.annotations.copy()
        updated[self.selected_index] = replace(item, **changes)
        self._commit(updated)

    def delete_selected(self) -> None:
        if self.selected_item() is None:
            return
        updated = self.annotations.copy()
        updated.pop(self.selected_index)
        self.select(None)
        self._commit(updated)

    def edit_text(self) -> None:
        item = self.selected_item()
        if item is None or item.tool != "text":
            return
        text, ok = QInputDialog.getMultiLineText(self, "텍스트 수정", "내용", item.text)
        if ok and text.strip():
            self.replace_selected(text=text)

    def cancel_gesture(self) -> None:
        self.preview = None
        self.drag_index = None
        self.resizing = False
        if self.layer is not None:
            self.layer.update()

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton or self.source.isNull():
            return super().mousePressEvent(event)
        raw = self.mapToScene(event.position().toPoint())
        if self.tool == "select":
            item = self.selected_item()
            self.resizing = bool(item is not None and item.tool in ("rectangle", "ellipse")
                                 and self.resize_handle(item).contains(raw))
            if not self.resizing:
                self.select(self._hit(raw))
            self.drag_index = self.selected_index
            self.drag_origin = raw
            event.accept()
            return
        if not self.sceneRect().contains(raw):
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
        if self.drag_index is not None:
            item = self.annotations[self.drag_index]
            raw = self.mapToScene(event.position().toPoint())
            if self.resizing:
                self.preview = resize_annotation(item, self._point(event))
            else:
                delta = raw - self.drag_origin
                bounds = annotation_bounds(item)
                # 객체 전체가 이미지 밖으로 사라지지 않도록 이동 범위를 제한합니다.
                delta.setX(max(1 - bounds.right(), min(self.source.width() - 1 - bounds.left(), delta.x())))
                delta.setY(max(1 - bounds.bottom(), min(self.source.height() - 1 - bounds.top(), delta.y())))
                self.preview = move_annotation(item, delta)
            self.layer.update()
            event.accept()
            return
        if self.preview is None:
            return super().mouseMoveEvent(event)
        point = self._point(event)
        previous = self.preview
        points = previous.points + (point,) if previous.tool in ("pen", "highlighter") else (previous.points[0], point)
        self.preview = replace(previous, points=points)
        self.layer.update()
        event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return super().mouseReleaseEvent(event)
        if self.drag_index is not None:
            index = self.drag_index
            if self.preview is not None:
                self.mouseMoveEvent(event)
                updated = self.annotations.copy()
                updated[index] = self.preview
                self.cancel_gesture()
                self._commit(updated)
            else:
                self.cancel_gesture()
            event.accept()
            return
        if self.preview is None:
            return super().mouseReleaseEvent(event)
        self.mouseMoveEvent(event)
        item, self.preview = self.preview, None
        self._append(item)
        event.accept()

    def mouseDoubleClickEvent(self, event):
        if self.tool == "select" and event.button() == Qt.MouseButton.LeftButton:
            self.cancel_gesture()
            self.select(self._hit(self.mapToScene(event.position().toPoint())))
            self.edit_text()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def undo(self):
        self.cancel_gesture()
        if self.undo_items:
            self.redo_items.append(self.annotations.copy())
            self.annotations = self.undo_items.pop()
            self.select(None)
            self.changed.emit()

    def redo(self):
        self.cancel_gesture()
        if self.redo_items:
            self.undo_items.append(self.annotations.copy())
            self.annotations = self.redo_items.pop()
            self.select(None)
            self.changed.emit()

    def result(self) -> QImage:
        return render_image(self.source, self.annotations)
