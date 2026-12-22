import pytest
from PyQt6.QtCore import QPointF, QRectF, QSize, Qt
from PyQt6.QtGui import QColor, QImage
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QMessageBox

from capture_app.editor import Canvas
from capture_app.history import CaptureHistory
from capture_app.rendering import Annotation, annotation_bounds, resize_annotation
from capture_app.window import MainWindow


def image(width, height, color):
    result = QImage(width, height, QImage.Format.Format_ARGB32)
    result.fill(QColor(color))
    return result


@pytest.fixture
def window(monkeypatch, tmp_path):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    widget = MainWindow()
    widget.show()
    widget.activateWindow()
    app.processEvents()
    try:
        yield widget
    finally:
        monkeypatch.setattr(widget, "_confirm_replace", lambda: True)
        widget.close()
        widget.deleteLater()
        app.processEvents()


def test_clipboard_shortcuts_and_export(window, tmp_path):
    app = QApplication.instance()
    clipboard = app.clipboard()
    base = image(160, 120, "white")
    photo = image(60, 40, "red")
    photo.setPixelColor(0, 0, QColor("transparent"))
    clipboard.setImage(base)
    QTest.keyClick(window, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier)
    app.processEvents()
    assert len(window.history.entries) == 1
    first = window.current_entry
    clipboard.setImage(photo)
    window.canvas.setFocus()
    QTest.keyClick(window.canvas, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier)
    app.processEvents()

    assert window.current_entry is first
    assert len(window.history.entries) == 1
    assert first.dirty
    assert window.canvas.tool == "select"
    assert window.tool_actions["select"].isChecked()
    item = window.canvas.selected_item()
    assert item.tool == "image"
    assert item.image == photo
    assert annotation_bounds(item) == QRectF(50, 40, 60, 40)
    assert window.tool_label.text() == "사진"
    assert all(action.isVisible() for action in window.opacity_widgets)
    assert not any(action.isVisible() for action in window.color_widgets)
    result = window.canvas.result()
    assert result.pixelColor(50, 40) == QColor("white")
    assert result.pixelColor(80, 60) == QColor("red")
    assert base.pixelColor(80, 60) == QColor("white")
    assert first.thumbnail.pixelColor(first.thumbnail.width() // 2,
                                      first.thumbnail.height() // 2) == QColor("red")

    assert window.copy_image()
    assert clipboard.image() == result
    assert window._export(tmp_path / "merged.png")
    assert QImage(str(tmp_path / "merged.png")).pixelColor(80, 60) == QColor("red")

    clipboard.setImage(image(20, 20, "blue"))
    QTest.keyClick(window.canvas, Qt.Key.Key_V,
                   Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
    app.processEvents()
    assert len(window.history.entries) == 2
    assert window.canvas.source.size() == QSize(20, 20)
    assert not window.canvas.annotations
    assert window._show_entry(first)
    assert window.canvas.annotations[0] == item


def test_drag_resize_delete_history_and_transform():
    app = QApplication.instance() or QApplication([])
    canvas = Canvas()
    canvas.resize(350, 250)
    canvas.show()
    canvas.set_image(image(200, 150, "white"))
    canvas.set_zoom(1)
    app.processEvents()
    try:
        photo = image(80, 40, "green")
        photo.setDevicePixelRatio(2)
        assert canvas.add_image(photo)
        original = canvas.selected_item()
        assert original.image.devicePixelRatio() == 1
        assert annotation_bounds(original) == QRectF(60, 55, 80, 40)

        start = annotation_bounds(original).center()
        target = start + QPointF(-20, -10)
        QTest.mousePress(canvas.viewport(), Qt.MouseButton.LeftButton, pos=canvas.mapFromScene(start))
        QTest.mouseMove(canvas.viewport(), canvas.mapFromScene(target))
        QTest.mouseRelease(canvas.viewport(), Qt.MouseButton.LeftButton, pos=canvas.mapFromScene(target))
        moved = canvas.selected_item()
        assert annotation_bounds(moved) == QRectF(40, 45, 80, 40)

        start = annotation_bounds(moved).bottomRight()
        target = annotation_bounds(moved).topLeft() + QPointF(120, 80)
        QTest.mousePress(canvas.viewport(), Qt.MouseButton.LeftButton, pos=canvas.mapFromScene(start))
        QTest.mouseMove(canvas.viewport(), canvas.mapFromScene(target))
        QTest.mouseRelease(canvas.viewport(), Qt.MouseButton.LeftButton, pos=canvas.mapFromScene(target))
        resized = canvas.selected_item()
        assert annotation_bounds(resized) == QRectF(40, 45, 120, 60)
        assert resized.image is original.image
        canvas.undo()
        assert canvas.annotations == [moved]
        canvas.redo()
        assert canvas.annotations == [resized]
        canvas.select(0)
        canvas.delete_selected()
        assert not canvas.annotations
        canvas.undo()
        assert canvas.annotations == [resized]
        assert canvas.transform_image("rotate_right")
        rotated = canvas.annotations[0]
        bounds = annotation_bounds(rotated)
        assert bounds.size().width() == 60
        assert bounds.size().height() == 120
        assert canvas.result().pixelColor(bounds.center().toPoint()) == QColor("green")
        scaled = resize_annotation(rotated, bounds.topLeft() + QPointF(30, 100))
        assert annotation_bounds(scaled).size().width() == 30
        assert annotation_bounds(scaled).size().height() == 60
        canvas.undo()
        assert canvas.annotations == [resized]
    finally:
        canvas.close()


def test_multiple_overlays_crop_opacity_and_effect_order():
    app = QApplication.instance() or QApplication([])
    canvas = Canvas()
    canvas.set_image(image(120, 100, "white"))
    canvas.crop_to(QRectF(20, 20, 80, 60))
    # 큰 이미지라도 현재 자르기 영역에 맞추고 원본 해상도를 보관합니다.
    big = image(240, 120, "red")
    assert canvas.add_image(big)
    first = canvas.selected_item()
    assert annotation_bounds(first) == QRectF(30, 35, 60, 30)
    assert first.image.size() == big.size()
    assert canvas.add_image(image(24, 24, "blue"))
    canvas.replace_selected(opacity=50)
    assert len(canvas.annotations) == 2
    center = canvas.result().pixelColor(40, 30)
    assert center.red() in (127, 128)
    assert center.blue() in (127, 128)
    assert canvas.result().size() == QSize(80, 60)
    # 이후 그린 가리기 효과도 삽입된 사진을 포함해 적용됩니다.
    canvas._append(Annotation("redact", (QPointF(50, 40), QPointF(70, 60)), "#000000", 1))
    assert canvas.result().pixelColor(40, 30) == QColor("black")
    canvas.undo()
    assert canvas.result().pixelColor(40, 30) == center
    canvas.close()
    assert app is not None


def test_overlay_memory_limit_and_empty_clipboard(window, monkeypatch):
    base = image(100, 80, "white")
    photo = image(40, 20, "red")
    window.history = CaptureHistory(max_source_bytes=base.sizeInBytes() + photo.sizeInBytes())
    assert window._load(base)
    clipboard = QApplication.clipboard()
    clipboard.setImage(photo)
    window.paste_image()
    entry = window.current_entry
    assert entry.source_bytes == base.sizeInBytes() + photo.sizeInBytes()
    # 속성을 수정하거나 실행 취소해도 같은 사진의 픽셀은 한 번만 계산합니다.
    window.canvas.replace_selected(opacity=80)
    window.canvas.undo()
    assert entry.source_bytes == base.sizeInBytes() + photo.sizeInBytes()
    window.paste_image()
    assert len(window.canvas.annotations) == 1
    assert "공간이 부족" in window.statusBar().currentMessage()

    clipboard.clear()
    alerts = []
    monkeypatch.setattr(QMessageBox, "information", lambda *args: alerts.append(args[2]))
    window.paste_image()
    assert alerts == ["클립보드에 이미지가 없습니다."]
    assert len(window.canvas.annotations) == 1
