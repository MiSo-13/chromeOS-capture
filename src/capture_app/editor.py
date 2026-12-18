"""원본 이미지와 주석을 분리하여 미리보기와 내보내기를 처리합니다."""

from __future__ import annotations

from dataclasses import dataclass, replace
from math import hypot

from PyQt6.QtCore import QPointF, QRect, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import (
    QColor, QFont, QFontMetricsF, QImage, QPainter, QPen, QPolygonF,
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
    effect_strength: int = 20


EFFECT_TOOLS = frozenset({"mosaic", "blur", "redact"})
RESIZABLE_TOOLS = frozenset({"rectangle", "ellipse"}) | EFFECT_TOOLS
DocumentState = tuple[list[Annotation], QRect]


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
    elif item.tool == "number":
        bounds = annotation_bounds(item)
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


def annotation_bounds(item: Annotation) -> QRectF:
    """텍스트의 실제 글꼴 크기와 도형의 좌표를 사용합니다."""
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


def move_annotation(item: Annotation, delta: QPointF) -> Annotation:
    return replace(item, points=tuple(point + delta for point in item.points))


def resize_annotation(item: Annotation, end: QPointF) -> Annotation:
    """영역 도구의 왼쪽 위를 고정하고 오른쪽 아래를 이동합니다."""
    bounds = annotation_bounds(item)
    start = bounds.topLeft()
    target = QPointF(max(start.x() + 1, end.x()), max(start.y() + 1, end.y()))
    return replace(item, points=(start, target))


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
        width = max(1, (region.width() + size - 1) // size)
        height = max(1, (region.height() + size - 1) // size)
        mode = (Qt.TransformationMode.FastTransformation if item.tool == "mosaic"
                else Qt.TransformationMode.SmoothTransformation)
        patch = image.copy(region).scaled(width, height, Qt.AspectRatioMode.IgnoreAspectRatio,
                                         Qt.TransformationMode.SmoothTransformation)
        patch = patch.scaled(region.size(), Qt.AspectRatioMode.IgnoreAspectRatio, mode)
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
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    try:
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
                    painter.begin(image)
                    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
                paint_annotation(painter, annotation)
    finally:
        if painter.isActive():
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
        preview = self.canvas.preview
        drag = self.canvas.drag_index
        # 효과가 있는 문서는 동일한 합성 경로를 사용해 내보내기와 화면을 일치시킵니다.
        if any(item.tool in EFFECT_TOOLS for item in self.canvas.annotations):
            if drag is not None and preview is not None and preview.tool not in EFFECT_TOOLS:
                items = self.canvas.annotations.copy()
                items[drag] = preview
                image = render_image(self.canvas.source, items)
            else:
                image = self.canvas.composite()
            painter.drawImage(QPointF(0, 0), image)
        else:
            painter.drawImage(QPointF(0, 0), self.canvas.source)
            for index, item in enumerate(self.canvas.annotations):
                paint_annotation(painter, preview if index == drag and preview is not None else item)
        if preview is not None:
            if preview.tool in EFFECT_TOOLS or preview.tool == "crop":
                # 드래그 중에는 영역만 표시하고 놓는 시점에 효과를 합성합니다.
                rect = annotation_bounds(preview)
                pen = QPen(QColor("#2563eb"), 1, Qt.PenStyle.DashLine)
                pen.setCosmetic(True)
                painter.setPen(pen)
                painter.setBrush(QColor(37, 99, 235, 45))
                painter.drawRect(rect)
            elif drag is None:
                paint_annotation(painter, preview)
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
            if selected.tool in RESIZABLE_TOOLS:
                painter.setPen(QPen(QColor("#2563eb"), 1))
                painter.setBrush(QColor("white"))
                painter.drawRect(self.canvas.resize_handle(selected))
        painter.restore()


class Canvas(QGraphicsView):
    changed = pyqtSignal()
    selection_changed = pyqtSignal()
    zoom_changed = pyqtSignal(float)

    def __init__(self):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.setRenderHints(QPainter.RenderHint.Antialiasing |
                            QPainter.RenderHint.TextAntialiasing |
                            QPainter.RenderHint.SmoothPixmapTransform)
        self.source = QImage()
        self.annotations: list[Annotation] = []
        self.crop_rect = QRect()
        self.undo_items: list[DocumentState] = []
        self.redo_items: list[DocumentState] = []
        self._composite_cache: QImage | None = None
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
        self.effect_strength = 20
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
        self.resizing = False
        self.preview = None
        self.crop_rect = self.source.rect()
        self._composite_cache = None
        self._rebuild_scene()
        self.changed.emit()
        self.selection_changed.emit()

    def _rebuild_scene(self) -> None:
        self.layer = None
        self.scene().clear()
        self.scene().setSceneRect(QRectF(self.crop_rect))
        # 원본과 합성 결과를 겹쳐 그리지 않아 투명 이미지의 알파값을 보존합니다.
        self.layer = AnnotationLayer(self)
        self.scene().addItem(self.layer)
        self.fit_image()

    def state(self) -> DocumentState:
        return self.annotations.copy(), QRect(self.crop_rect)

    def composite(self) -> QImage:
        if self._composite_cache is None:
            self._composite_cache = render_image(self.source, self.annotations)
        return self._composite_cache

    def fit_image(self) -> None:
        self.fit_mode = True
        if not self.source.isNull():
            self.fitInView(self.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
            self.zoom_changed.emit(self.transform().m11())

    def set_zoom(self, ratio: float) -> None:
        if self.source.isNull():
            return
        self.fit_mode = False
        ratio = max(0.05, min(8.0, ratio))
        self.scale(ratio / self.transform().m11(), ratio / self.transform().m22())
        self.zoom_changed.emit(self.transform().m11())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.fit_mode:
            self.fit_image()

    def wheelEvent(self, event):
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier and not self.source.isNull():
            factor = 1.2 if event.angleDelta().y() > 0 else 1 / 1.2
            self.set_zoom(self.transform().m11() * factor)
            event.accept()
        else:
            super().wheelEvent(event)

    def _point(self, event) -> QPointF:
        point = self.mapToScene(event.position().toPoint())
        bounds = QRectF(self.crop_rect)
        # 자르기와 효과 영역은 이미지의 마지막 픽셀까지 선택할 수 있습니다.
        edge = 0 if self.tool == "crop" or self.tool in EFFECT_TOOLS or self.resizing else 1
        return QPointF(max(bounds.left(), min(bounds.right() - edge, point.x())),
                       max(bounds.top(), min(bounds.bottom() - edge, point.y())))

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
                          self.font_size, self.fill, self.opacity, self.effect_strength)

    def _restore(self, state: DocumentState) -> None:
        annotations, crop = state
        changed_crop = crop != self.crop_rect
        self.annotations = annotations.copy()
        self.crop_rect = QRect(crop)
        self._composite_cache = None
        if changed_crop:
            self.selected_index = None
            self._rebuild_scene()
            self.selection_changed.emit()
        else:
            self.layer.update()
        self.changed.emit()

    def _commit(self, annotations: list[Annotation], crop: QRect | None = None) -> None:
        next_state = annotations, QRect(self.crop_rect if crop is None else crop)
        if next_state == self.state():
            return
        # 자르기 역시 원본을 유지하며 좌표와 주석 목록만 이력에 저장합니다.
        self.undo_items.append(self.state())
        if len(self.undo_items) > 100:
            self.undo_items.pop(0)
        self.redo_items.clear()
        self._restore(next_state)

    def crop_to(self, area: QRectF) -> None:
        rect = area.normalized().toAlignedRect().intersected(self.crop_rect)
        if rect.width() >= 2 and rect.height() >= 2:
            self._commit(self.annotations, rect)

    def add_number(self, point: QPointF) -> None:
        number = max((int(item.text) for item in self.annotations if item.tool == "number"),
                     default=0) + 1
        self._append(self._annotation([point], str(number)))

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
            self.resizing = bool(item is not None and item.tool in RESIZABLE_TOOLS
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
        if self.tool == "number":
            self.add_number(point)
        elif self.tool == "text":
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
                delta.setX(max(self.crop_rect.left() + 1 - bounds.right(),
                               min(self.crop_rect.right() - bounds.left(), delta.x())))
                delta.setY(max(self.crop_rect.top() + 1 - bounds.bottom(),
                               min(self.crop_rect.bottom() - bounds.top(), delta.y())))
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
        if item.tool == "crop":
            self.crop_to(annotation_bounds(item))
            self.layer.update()
        elif item.tool in EFFECT_TOOLS and effect_region(item, self.source).isEmpty():
            self.layer.update()
        else:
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
            self.redo_items.append(self.state())
            self.select(None)
            self._restore(self.undo_items.pop())

    def redo(self):
        self.cancel_gesture()
        if self.redo_items:
            self.undo_items.append(self.state())
            self.select(None)
            self._restore(self.redo_items.pop())

    def result(self) -> QImage:
        if self.source.isNull():
            return QImage()
        return self.composite().copy(self.crop_rect)
