from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import QAction, QColor, QImage, QTransform
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from capture_app.editor import Canvas
from capture_app.rendering import Annotation, annotation_bounds, render_image, transform_annotation
from capture_app.settings import Settings, load_settings, save_settings
from capture_app.storage import export_png
from capture_app.window import MainWindow


def white_image():
    image = QImage(160, 120, QImage.Format.Format_RGB32)
    image.fill(QColor("white"))
    return image


def test_check_mark_clicks_and_history():
    app = QApplication.instance() or QApplication([])
    canvas = Canvas()
    canvas.resize(300, 250)
    canvas.show()
    canvas.set_image(white_image())
    canvas.set_zoom(1)
    canvas.set_tool("check")
    canvas.color = "#22aa55"
    canvas.font_size = 32
    app.processEvents()
    try:
        points = [QPointF(45, 40), QPointF(110, 80)]
        for point in points:
            QTest.mouseClick(canvas.viewport(), Qt.MouseButton.LeftButton,
                             pos=canvas.mapFromScene(point))
        assert len(canvas.annotations) == 2
        assert [item.points for item in canvas.annotations] == [(point,) for point in points]
        assert all(item.tool == "check" and item.color == "#22aa55" and item.font_size == 32
                   for item in canvas.annotations)
        assert canvas.preview is None
        assert canvas.result() != canvas.source

        canvas.undo()
        assert len(canvas.annotations) == 1
        canvas.redo()
        assert len(canvas.annotations) == 2

        # 더블 클릭 이벤트도 체크 하나를 추가합니다.
        QTest.mouseDClick(canvas.viewport(), Qt.MouseButton.LeftButton,
                          pos=canvas.mapFromScene(QPointF(75, 60)))
        assert len(canvas.annotations) == 3
        canvas.undo()
        assert len(canvas.annotations) == 2

        canvas.set_tool("select")
        QTest.mouseClick(canvas.viewport(), Qt.MouseButton.LeftButton,
                         pos=canvas.mapFromScene(points[0]))
        assert canvas.selected_index == 0
        QTest.mousePress(canvas.viewport(), Qt.MouseButton.LeftButton,
                         pos=canvas.mapFromScene(points[0]))
        target = points[0] + QPointF(12, 10)
        QTest.mouseMove(canvas.viewport(), canvas.mapFromScene(target))
        QTest.mouseRelease(canvas.viewport(), Qt.MouseButton.LeftButton,
                           pos=canvas.mapFromScene(target))
        assert canvas.selected_item().points == (target,)
        canvas.replace_selected(color="#2563eb", font_size=48)
        assert canvas.selected_item().font_size == 48
        canvas.delete_selected()
        assert len(canvas.annotations) == 1
        canvas.undo()
        assert canvas.annotations[0].color == "#2563eb"
    finally:
        canvas.close()


def test_check_mark_render_bounds_transform_and_export(tmp_path):
    source = white_image()
    mark = Annotation("check", (QPointF(60, 60),), "#ff0000", 3, font_size=40, opacity=50)
    result = render_image(source, [mark])
    pixel = result.pixelColor(55, 71)
    assert pixel.red() == 255 and 100 < pixel.green() < 160
    assert result.pixelColor(15, 15) == QColor("white")
    assert source.pixelColor(55, 71) == QColor("white")
    bounds = annotation_bounds(mark)
    assert bounds.center() == QPointF(60, 60)
    assert bounds.width() == 40
    assert bounds.contains(QPointF(55, 71))

    moved = transform_annotation(mark, QTransform.fromTranslate(30, 10))
    assert annotation_bounds(moved).center() == QPointF(90, 70)
    transformed = render_image(source, [moved])
    assert transformed.pixelColor(85, 81) == pixel
    assert transformed.pixelColor(55, 71) == QColor("white")

    path = tmp_path / "check.png"
    export_png(transformed, path)
    assert QImage(str(path)).pixelColor(85, 81) == pixel


def test_check_tool_toolbar_and_saved_setting(monkeypatch, tmp_path):
    app = QApplication.instance() or QApplication([])
    config = tmp_path / "config"
    monkeypatch.setenv("XDG_CONFIG_HOME", str(config))
    path = config / "chromeos-capture/settings.json"
    save_settings(Settings(last_tool="check", font_size=28), path)
    assert load_settings(path).last_tool == "check"
    window = MainWindow()
    try:
        assert window.canvas.tool == "check"
        assert window._load(white_image())
        action = next(action for action in window.findChildren(QAction) if action.text() == "체크")
        assert action.isChecked()
        assert action.isEnabled()
        assert not action.icon().isNull()
        assert window.tool_label.text() == "체크"
        assert window.font_widgets[0].defaultWidget().text().strip() == "크기"
        assert all(action.isVisible() for action in window.font_widgets)
        assert not any(action.isVisible() for action in window.width_widgets)
        assert all(action.isVisible() for action in window.color_widgets)
        assert all(action.isVisible() for action in window.opacity_widgets)
        window.font_spin.setValue(36)
        assert window.canvas.font_size == 36
        assert window.settings.style_for("check").font_size == 36
        window.change_tool("number")
        assert window.font_widgets[0].defaultWidget().text().strip() == "글자 크기"
    finally:
        window.close()
        app.processEvents()
