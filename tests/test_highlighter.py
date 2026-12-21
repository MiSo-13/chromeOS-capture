import pytest

from PyQt6.QtCore import QEvent, QPointF, Qt
from PyQt6.QtGui import QColor, QImage, QMouseEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from capture_app.editor import Canvas
from capture_app.window import MainWindow


SHIFT = Qt.KeyboardModifier.ShiftModifier
NO_MODIFIER = Qt.KeyboardModifier.NoModifier
LEFT = Qt.MouseButton.LeftButton
NO_BUTTON = Qt.MouseButton.NoButton


@pytest.fixture
def canvas():
    app = QApplication.instance() or QApplication([])
    widget = Canvas()
    widget.resize(300, 250)
    widget.show()
    image = QImage(160, 120, QImage.Format.Format_RGB32)
    image.fill(QColor("white"))
    widget.set_image(image)
    widget.set_zoom(1)
    widget.set_tool("highlighter")
    widget.color = "#ffff00"
    app.processEvents()
    yield widget
    widget.close()
    widget.deleteLater()
    app.processEvents()


def mouse(canvas, kind, point, modifiers=NO_MODIFIER):
    button = NO_BUTTON if kind == QEvent.Type.MouseMove else LEFT
    buttons = NO_BUTTON if kind == QEvent.Type.MouseButtonRelease else LEFT
    position = QPointF(canvas.mapFromScene(point))
    event = QMouseEvent(kind, position, QPointF(canvas.viewport().mapToGlobal(position.toPoint())),
                        button, buttons, modifiers)
    QApplication.sendEvent(canvas.viewport(), event)


def press(canvas, point, modifiers=NO_MODIFIER):
    mouse(canvas, QEvent.Type.MouseButtonPress, point, modifiers)


def move(canvas, point, modifiers=NO_MODIFIER):
    mouse(canvas, QEvent.Type.MouseMove, point, modifiers)


def release(canvas, point, modifiers=NO_MODIFIER):
    mouse(canvas, QEvent.Type.MouseButtonRelease, point, modifiers)


@pytest.mark.parametrize("end,expected", [
    (QPointF(120, 47), QPointF(120, 40)),
    (QPointF(47, 110), QPointF(40, 110)),
    (QPointF(100, 112), QPointF(106, 106)),
    (QPointF(4, 2), QPointF(3, 3)),
    (QPointF(155, 118), QPointF(119, 119)),
    (QPointF(40, 40), QPointF(40, 40)),
])
def test_shift_highlighter_snaps_preview_and_result(canvas, end, expected):
    start = QPointF(40, 40)
    press(canvas, start, SHIFT)
    move(canvas, QPointF(51, 54), SHIFT)
    move(canvas, end, SHIFT)
    points = (start,) if start == expected else (start, expected)
    assert canvas.preview.points == points
    release(canvas, end, SHIFT)
    assert canvas.preview is None
    assert canvas.annotations[0].points == points
    assert canvas.annotations[0].tool == "highlighter"
    assert canvas.annotations[0].width == 12
    canvas.undo()
    assert not canvas.annotations
    canvas.redo()
    assert canvas.annotations[0].points == points


def test_shift_press_release_during_stroke_preserves_freehand(canvas):
    start, middle, end = QPointF(30, 40), QPointF(55, 75), QPointF(110, 45)
    press(canvas, start)
    move(canvas, middle)
    move(canvas, end)
    freehand = (start, middle, end)
    assert canvas.preview.points == freehand

    QTest.keyPress(canvas, Qt.Key.Key_Shift)
    assert canvas.preview.points == (start, QPointF(110, 40))
    QTest.keyRelease(canvas, Qt.Key.Key_Shift)
    assert canvas.preview.points == freehand

    release(canvas, end)
    assert canvas.annotations[0].points == freehand


def test_shift_highlighter_export_and_cancel(canvas):
    start, end = QPointF(20, 40), QPointF(130, 47)
    press(canvas, start, SHIFT)
    move(canvas, QPointF(45, 70), SHIFT)
    canvas.cancel_gesture()
    assert canvas.preview is None
    assert not canvas.annotations

    press(canvas, start, SHIFT)
    move(canvas, QPointF(45, 70), SHIFT)
    release(canvas, end, SHIFT)
    result = canvas.result()
    assert result.pixelColor(75, 40) != QColor("white")
    assert result.pixelColor(45, 70) == QColor("white")
    assert result.pixelColor(75, 40).red() == 255  # 형광펜의 기존 투명도 유지
    assert 0 < result.pixelColor(75, 40).blue() < 255


def test_shift_does_not_change_pen(canvas):
    canvas.set_tool("pen")
    start, middle, end = QPointF(20, 20), QPointF(40, 50), QPointF(90, 25)
    press(canvas, start, SHIFT)
    move(canvas, middle, SHIFT)
    release(canvas, end, SHIFT)
    assert canvas.annotations[0].points == (start, middle, end)


def test_credit_uses_existing_miso_label_and_stays_visible(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    window = MainWindow()
    window.show()
    app.processEvents()
    try:
        assert window.credit_label.text() == "made by MiSo"
        assert window.credit_label.objectName() == "appCredit"
        assert window.credit_label.isVisible()
        assert window.credit_label.x() > window.watch_label.x()
        image = QImage(50, 50, QImage.Format.Format_RGB32)
        image.fill(QColor("white"))
        assert window._load(image)
        window.statusBar().showMessage("저장 완료")
        app.processEvents()
        assert window.credit_label.isVisible()
        assert window.credit_label.x() > window.dimension_label.x()
        assert window.canvas.result().convertToFormat(image.format()) == image
        window.settings.theme = "dark"
        window._apply_theme()
        assert "#a6b3c2" in window.credit_label.styleSheet()
        window.settings.theme = "light"
        window._apply_theme()
        assert "#718092" in window.credit_label.styleSheet()
    finally:
        window.settings.theme = "system"
        window._apply_theme()
        window.close()
