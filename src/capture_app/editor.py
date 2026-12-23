"""원본 이미지와 주석을 분리하여 미리보기와 내보내기를 처리합니다."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from math import sqrt

from PyQt6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import (
    QColor, QContextMenuEvent, QImage, QPainter, QPen,
)
from PyQt6.QtWidgets import QGraphicsItem, QGraphicsScene, QGraphicsView, QInputDialog


from capture_app.rendering import (
    Annotation, EFFECT_TOOLS, annotation_bounds, effect_region, move_annotation,
    paint_annotation, render_image, resize_annotation, transform_annotation,
)

from capture_app.geometry import ImageGeometry, geometry_operation, render_geometry

RESIZABLE_TOOLS = frozenset({"rectangle", "ellipse", "image"}) | EFFECT_TOOLS
DIAGONAL_THRESHOLD = sqrt(2) - 1


def straight_highlighter_end(start: QPointF, end: QPointF, bounds: QRect) -> QPointF:
    """가장 가까운 45도 단위 방향으로 맞추고 이미지 안에 유지합니다."""
    dx, dy = end.x() - start.x(), end.y() - start.y()
    ax, ay = abs(dx), abs(dy)
    if ay <= ax * DIAGONAL_THRESHOLD:
        return QPointF(end.x(), start.y())
    if ax <= ay * DIAGONAL_THRESHOLD:
        return QPointF(start.x(), end.y())
    sx, sy = (1 if dx > 0 else -1), (1 if dy > 0 else -1)
    limit_x = bounds.right() - start.x() if sx > 0 else start.x() - bounds.left()
    limit_y = bounds.bottom() - start.y() if sy > 0 else start.y() - bounds.top()
    distance = min((ax + ay) / 2, limit_x, limit_y)
    return start + QPointF(sx * distance, sy * distance)


@dataclass(frozen=True)
class DocumentState:
    annotations: list[Annotation]
    crop: QRect
    geometry: ImageGeometry


@dataclass(eq=False)
class CanvasDocument:
    source: QImage
    state: DocumentState
    undo_items: list[DocumentState] = field(default_factory=list)
    redo_items: list[DocumentState] = field(default_factory=list)
    fit_mode: bool = True
    zoom: float = 1.0
    center: QPointF = field(default_factory=QPointF)

    @classmethod
    def new(cls, image: QImage) -> CanvasDocument:
        source = QImage(image)
        if source.devicePixelRatio() != 1:
            source.setDevicePixelRatio(1)
        return cls(source, DocumentState([], source.rect(), ImageGeometry.initial(source)))


class AnnotationLayer(QGraphicsItem):
    def __init__(self, canvas: Canvas):
        super().__init__()
        self.canvas = canvas
        self.bounds = QRectF(canvas.crop_rect)

    def boundingRect(self) -> QRectF:
        return QRectF(self.bounds)

    def paint(self, painter, option, widget=None):
        painter.save()
        painter.setClipRect(self.boundingRect())
        preview = self.canvas.preview
        drag = self.canvas.drag_index
        # 효과가 있는 문서는 동일한 합성 경로를 사용해 내보내기와 화면을 일치시킵니다.
        if self.canvas.has_effects:
            # 효과가 있는 이미지의 이동 중에는 기존 합성과 새 위치 윤곽만 표시합니다.
            # 마우스를 놓으면 확정된 주석으로 한 번만 다시 합성합니다.
            try:
                painter.drawImage(QPointF(0, 0), self.canvas.composite())
            except MemoryError:
                # 합성 실패 시 가려지지 않은 원본 대신 오류 화면을 표시합니다.
                painter.fillRect(self.boundingRect(), QColor("#303238"))
                painter.setPen(QColor("white"))
                painter.drawText(self.boundingRect(), Qt.AlignmentFlag.AlignCenter.value,
                                 "이미지 편집에 필요한 메모리가 부족합니다.")
                painter.restore()
                return
        else:
            painter.drawImage(QPointF(0, 0), self.canvas.source)
            for index, item in enumerate(self.canvas.annotations):
                paint_annotation(painter, preview if index == drag and preview is not None else item)
        if preview is not None:
            if (preview.tool in EFFECT_TOOLS or preview.tool == "crop"
                    or drag is not None and self.canvas.has_effects):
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
    operation_failed = pyqtSignal(str)
    element_menu_requested = pyqtSignal(int, QPoint)

    def __init__(self):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.setRenderHints(QPainter.RenderHint.Antialiasing |
                            QPainter.RenderHint.TextAntialiasing |
                            QPainter.RenderHint.SmoothPixmapTransform)
        self.original = QImage()
        self.source = QImage()
        self.geometry = ImageGeometry.initial(self.original)
        self.annotations: list[Annotation] = []
        self.crop_rect = QRect()
        self.undo_items: list[DocumentState] = []
        self.redo_items: list[DocumentState] = []
        self._composite_cache: QImage | None = None
        self.has_effects = False
        self.selected_index: int | None = None
        self.drag_index: int | None = None
        self.drag_origin = QPointF()
        self.resizing = False
        self.preview: Annotation | None = None
        self._highlighter_points: list[QPointF] = []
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
        self.restore_document(CanvasDocument.new(image))

    def snapshot(self) -> CanvasDocument:
        # 픽셀과 변경되지 않는 주석 객체는 공유하고, 편집 이력 목록만 분리합니다.
        return CanvasDocument(QImage(self.original), self.state(), self.undo_items.copy(),
                              self.redo_items.copy(), self.fit_mode, self.transform().m11(),
                              self.mapToScene(self.viewport().rect().center()))

    def restore_document(self, document: CanvasDocument) -> bool:
        state = document.state
        try:
            source = render_geometry(document.source, state.geometry)
        except MemoryError as exc:
            self.operation_failed.emit(str(exc))
            return False
        self.original = QImage(document.source)
        self.source = source
        self.geometry = state.geometry
        self.annotations = state.annotations.copy()
        self.crop_rect = QRect(state.crop)
        self.undo_items = document.undo_items.copy()
        self.redo_items = document.redo_items.copy()
        self.has_effects = any(item.tool in EFFECT_TOOLS for item in self.annotations)
        self.selected_index = None
        self.cancel_gesture()
        self._composite_cache = None
        self._rebuild_scene()
        if not document.fit_mode and not self.source.isNull():
            self.set_zoom(document.zoom)
            self.centerOn(document.center)
        self.changed.emit()
        self.selection_changed.emit()
        return True

    def thumbnail(self, size: QSize) -> QImage:
        if self.source.isNull():
            return QImage()
        # 효과가 없으면 작은 이미지에 직접 주석을 그려 전체 해상도의 합성을 피합니다.
        target = self.crop_rect.size()
        target.scale(size, Qt.AspectRatioMode.KeepAspectRatio)
        thumb = QImage(max(1, target.width()), max(1, target.height()),
                       QImage.Format.Format_ARGB32_Premultiplied)
        if thumb.isNull():
            return QImage()
        thumb.fill(Qt.GlobalColor.transparent)
        image = self.composite() if self.has_effects else self.source
        painter = QPainter(thumb)
        try:
            painter.setRenderHints(QPainter.RenderHint.Antialiasing |
                                   QPainter.RenderHint.TextAntialiasing |
                                   QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawImage(QRectF(thumb.rect()), image, QRectF(self.crop_rect))
            if not self.has_effects:
                painter.scale(thumb.width() / self.crop_rect.width(),
                              thumb.height() / self.crop_rect.height())
                painter.translate(-self.crop_rect.x(), -self.crop_rect.y())
                for item in self.annotations:
                    paint_annotation(painter, item)
        finally:
            painter.end()
        return thumb

    def _rebuild_scene(self) -> None:
        self.layer = None
        self.scene().clear()
        self.scene().setSceneRect(QRectF(self.crop_rect))
        # 원본과 합성 결과를 겹쳐 그리지 않아 투명 이미지의 알파값을 보존합니다.
        self.layer = AnnotationLayer(self)
        self.scene().addItem(self.layer)
        self.fit_image()

    def state(self) -> DocumentState:
        return DocumentState(self.annotations.copy(), QRect(self.crop_rect), self.geometry)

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
            padding = margin if item.tool in {"check", "image"} else max(margin, item.width / 2)
            if annotation_bounds(item).adjusted(-padding, -padding, padding, padding).contains(point):
                return index
        return None

    def _annotation(self, points, text="") -> Annotation:
        width = max(12, self.stroke_width * 4) if self.tool == "highlighter" else self.stroke_width
        return Annotation(self.tool, tuple(points), self.color, width, text,
                          self.font_size, self.fill, self.opacity, self.effect_strength)

    def _prepare_state(self, state: DocumentState) -> QImage | None:
        if state.geometry == self.geometry:
            return self.source
        try:
            return render_geometry(self.original, state.geometry)
        except MemoryError as exc:
            self.operation_failed.emit(str(exc))
            return None

    def _restore(self, state: DocumentState, source: QImage) -> None:
        geometry_changed = state.geometry != self.geometry
        changed_crop = state.crop != self.crop_rect
        if geometry_changed or state.annotations != self.annotations:
            self.annotations = state.annotations.copy()
            self.has_effects = any(item.tool in EFFECT_TOOLS for item in self.annotations)
            self._composite_cache = None
        self.source = source
        self.geometry = state.geometry
        self.crop_rect = QRect(state.crop)
        if changed_crop or geometry_changed:
            self.selected_index = None
            self._rebuild_scene()
            self.selection_changed.emit()
        else:
            self.layer.update()
        self.changed.emit()

    def _commit(self, annotations: list[Annotation], crop: QRect | None = None,
                geometry: ImageGeometry | None = None) -> bool:
        next_state = DocumentState(annotations, QRect(self.crop_rect if crop is None else crop),
                                   self.geometry if geometry is None else geometry)
        if next_state == self.state():
            return False
        source = self._prepare_state(next_state)
        if source is None:
            return False
        # 원본 픽셀 데이터는 한 장만 보관하고, 변환 정보와 주석만 이력에 저장합니다.
        self.undo_items.append(self.state())
        if len(self.undo_items) > 100:
            self.undo_items.pop(0)
        self.redo_items.clear()
        self._restore(next_state, source)
        return True

    def transform_image(self, operation: str, size: QSize | None = None) -> bool:
        if self.source.isNull() or self.preview is not None or self.drag_index is not None:
            return False
        if operation == "resize" and size == self.crop_rect.size():
            return False
        try:
            matrix, target = geometry_operation(self.crop_rect, operation, size)
            geometry = self.geometry.transformed(self.crop_rect, matrix, target)
        except ValueError as exc:
            self.operation_failed.emit(str(exc))
            return False
        annotations = [transform_annotation(item, matrix) for item in self.annotations]
        return self._commit(annotations, QRect(0, 0, target.width(), target.height()), geometry)

    def crop_to(self, area: QRectF) -> None:
        rect = area.normalized().toAlignedRect().intersected(self.crop_rect)
        if rect.width() >= 2 and rect.height() >= 2:
            self._commit(self.annotations, rect)

    def add_number(self, point: QPointF) -> None:
        number = max((int(item.text) for item in self.annotations if item.tool == "number"),
                     default=0) + 1
        self._append(self._annotation([point], str(number)))

    def add_image(self, image: QImage, *, opacity: int = 100, position: QPointF | None = None) -> bool:
        if self.source.isNull() or image.isNull() or self.preview is not None or self.drag_index is not None:
            return False
        # 처음에는 자르기 영역 안에 맞춰 배치하고, 원본 사진은 그대로 보관합니다.
        bounds = QRectF(self.crop_rect)
        scale = min(1.0, bounds.width() * 0.75 / image.width(), bounds.height() * 0.75 / image.height())
        size = QPointF(image.width() * scale, image.height() * scale)
        center = bounds.center() if position is None else position
        top_left = center - size / 2
        top_left.setX(max(bounds.left(), min(bounds.right() - size.x(), top_left.x())))
        top_left.setY(max(bounds.top(), min(bounds.bottom() - size.y(), top_left.y())))
        source = QImage(image)
        source.setDevicePixelRatio(1)
        item = Annotation("image", (top_left, top_left + size), "#000000", 1,
                          opacity=opacity, image=source)
        if not self._commit([*self.annotations, item]):
            return False
        self.set_tool("select")
        self.select(len(self.annotations) - 1)
        return True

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

    def _can_edit_selected(self) -> bool:
        return self.selected_item() is not None and self.preview is None and self.drag_index is None

    def can_reorder_selected(self, operation: str) -> bool:
        if not self._can_edit_selected():
            return False
        index = self.selected_index
        return ((operation in {"forward", "front"} and index < len(self.annotations) - 1)
                or (operation in {"backward", "back"} and index > 0))

    def reorder_selected(self, operation: str) -> bool:
        if not self.can_reorder_selected(operation):
            return False
        index = self.selected_index
        target = {"forward": index + 1, "front": len(self.annotations) - 1,
                  "backward": index - 1, "back": 0}[operation]
        updated = self.annotations.copy()
        updated.insert(target, updated.pop(index))
        if not self._commit(updated):
            return False
        self.select(target)
        return True

    def _bounded_delta(self, item: Annotation, delta: QPointF) -> QPointF:
        bounds = annotation_bounds(item)
        # 이동한 요소가 이미지 밖으로 완전히 사라지지 않도록 제한합니다.
        min_x = min(0, self.crop_rect.left() + 1 - bounds.right())
        max_x = max(0, self.crop_rect.right() - bounds.left())
        min_y = min(0, self.crop_rect.top() + 1 - bounds.bottom())
        max_y = max(0, self.crop_rect.bottom() - bounds.top())
        return QPointF(max(min_x, min(max_x, delta.x())), max(min_y, min(max_y, delta.y())))

    def duplicate_selected(self) -> bool:
        if not self._can_edit_selected():
            return False
        item = self.selected_item()
        bounds = annotation_bounds(item)
        # 가장자리에서는 반대 방향에 복제해 가급적 전체가 보이도록 합니다.
        offset = QPointF(-10 if bounds.right() + 10 > self.crop_rect.right() + 1 else 10,
                         -10 if bounds.bottom() + 10 > self.crop_rect.bottom() + 1 else 10)
        delta = self._bounded_delta(item, offset)
        duplicate = move_annotation(item, delta)
        updated = [*self.annotations, duplicate]
        if not self._commit(updated):
            return False
        self.select(len(updated) - 1)
        return True

    def move_selected(self, delta: QPointF) -> bool:
        if not self._can_edit_selected():
            return False
        item = self.selected_item()
        delta = self._bounded_delta(item, delta)
        if delta.isNull():
            return False
        updated = self.annotations.copy()
        updated[self.selected_index] = move_annotation(item, delta)
        return self._commit(updated)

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
        self._highlighter_points.clear()
        if self.layer is not None:
            self.layer.update()

    def _update_highlighter_preview(self, straight: bool) -> None:
        if straight:
            start = self._highlighter_points[0]
            end = straight_highlighter_end(start, self._highlighter_points[-1], self.crop_rect)
            points = (start, end) if start != end else (start,)
        else:
            points = tuple(self._highlighter_points)
        self.preview = replace(self.preview, points=points)
        self.layer.update()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Shift and self._highlighter_points:
            self._update_highlighter_preview(True)
            event.accept()
            return
        directions = {Qt.Key.Key_Left: QPointF(-1, 0), Qt.Key.Key_Right: QPointF(1, 0),
                      Qt.Key.Key_Up: QPointF(0, -1), Qt.Key.Key_Down: QPointF(0, 1)}
        modifiers = event.modifiers()
        if (event.key() in directions and self._can_edit_selected()
                and not modifiers & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier
                                     | Qt.KeyboardModifier.MetaModifier)):
            step = 10 if modifiers & Qt.KeyboardModifier.ShiftModifier else 1
            self.move_selected(directions[event.key()] * step)
            event.accept()
            return
        super().keyPressEvent(event)

    def contextMenuEvent(self, event):
        if self.preview is not None or self.drag_index is not None:
            event.ignore()
            return
        index = (self.selected_index if event.reason() == QContextMenuEvent.Reason.Keyboard
                 else self._hit(self.mapToScene(event.pos())))
        if index is None:
            event.ignore()
            return
        self.element_menu_requested.emit(index, event.globalPos())
        event.accept()

    def keyReleaseEvent(self, event):
        if event.key() == Qt.Key.Key_Shift and self._highlighter_points:
            self._update_highlighter_preview(False)
            event.accept()
            return
        super().keyReleaseEvent(event)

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
        elif self.tool == "check":
            self._append(self._annotation([point]))
        elif self.tool == "text":
            text, ok = QInputDialog.getMultiLineText(self, "텍스트 입력", "내용")
            if ok and text.strip():
                self._append(self._annotation([point], text))
        else:
            self.preview = self._annotation([point])
            if self.tool == "highlighter":
                self._highlighter_points = [point]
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
                self.preview = move_annotation(item, self._bounded_delta(item, delta))
            self.layer.update()
            event.accept()
            return
        if self.preview is None:
            return super().mouseMoveEvent(event)
        point = self._point(event)
        previous = self.preview
        if previous.tool == "highlighter":
            # Shift를 중간에 눌렀다 놓아도 원래 자유선 좌표는 보존합니다.
            if self._highlighter_points[-1] != point:
                self._highlighter_points.append(point)
            self._update_highlighter_preview(bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier))
        else:
            points = previous.points + (point,) if previous.tool == "pen" else (previous.points[0], point)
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
        self._highlighter_points.clear()
        if item.tool == "crop":
            self.crop_to(annotation_bounds(item))
            self.layer.update()
        elif item.tool in EFFECT_TOOLS and effect_region(item, self.source).isEmpty():
            self.layer.update()
        else:
            self._append(item)
        event.accept()

    def mouseDoubleClickEvent(self, event):
        if self.tool == "check" and event.button() == Qt.MouseButton.LeftButton:
            self.mousePressEvent(event)
            return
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
            source = self._prepare_state(self.undo_items[-1])
            if source is not None:
                self.redo_items.append(self.state())
                self.select(None)
                self._restore(self.undo_items.pop(), source)

    def redo(self):
        self.cancel_gesture()
        if self.redo_items:
            source = self._prepare_state(self.redo_items[-1])
            if source is not None:
                self.undo_items.append(self.state())
                self.select(None)
                self._restore(self.redo_items.pop(), source)

    def result(self) -> QImage:
        if self.source.isNull():
            return QImage()
        image = self.composite()
        # 전체 영역은 얕은 복사로 반환해 불필요한 픽셀 복사를 피합니다.
        if self.crop_rect == image.rect():
            return QImage(image)
        cropped = image.copy(self.crop_rect)
        if cropped.isNull():
            raise MemoryError("이미지를 자를 메모리가 부족합니다.")
        return cropped
