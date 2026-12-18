from datetime import datetime

from PyQt6.QtCore import QPointF, QRectF
from PyQt6.QtGui import QColor, QImage
from PyQt6.QtWidgets import QApplication

from capture_app.editor import Annotation, Canvas, render_image
from capture_app.storage import export_png, next_filename


def test_render_preserves_original_and_dimensions():
    source = QImage(100, 80, QImage.Format.Format_ARGB32)
    source.fill(QColor("white"))
    annotation = Annotation("rectangle", (QPointF(10, 10), QPointF(40, 40)), "#ff0000", 4)
    result = render_image(source, [annotation])
    assert result.size() == source.size()
    assert source.pixelColor(10, 20) == QColor("white")
    assert result.pixelColor(10, 20) == QColor("red")


def test_undo_redo():
    app = QApplication.instance() or QApplication([])
    canvas = Canvas()
    source = QImage(50, 50, QImage.Format.Format_RGB32)
    source.fill(QColor("white"))
    canvas.set_image(source)
    canvas._append(Annotation("line", (QPointF(5, 5), QPointF(20, 20)), "#ff0000", 3))
    assert len(canvas.annotations) == 1
    canvas.undo()
    assert not canvas.annotations
    canvas.redo()
    assert len(canvas.annotations) == 1
    canvas.close()
    assert app is not None


def test_export_and_unique_filename(tmp_path):
    now = datetime(2026, 12, 18, 10, 0, 0)
    first = next_filename(tmp_path, now)
    source = QImage(10, 10, QImage.Format.Format_RGB32)
    source.fill(QColor("white"))
    export_png(source, first)
    assert not QImage(str(first)).isNull()
    assert next_filename(tmp_path, now).name == "Screenshot_20261218_100000_01.png"


def test_object_edit_history_and_clean_export():
    from capture_app.editor import move_annotation, resize_annotation

    app = QApplication.instance() or QApplication([])
    canvas = Canvas()
    source = QImage(100, 100, QImage.Format.Format_RGB32)
    source.fill(QColor("white"))
    canvas.set_image(source)
    original = Annotation("rectangle", (QPointF(10, 10), QPointF(30, 30)), "#ff0000", 2)
    canvas._append(original)
    canvas.select(0)
    moved = move_annotation(original, QPointF(10, 5))
    canvas.replace_selected(points=moved.points, fill=True, color="#00ff00")
    resized = resize_annotation(canvas.selected_item(), QPointF(60, 60))
    canvas.replace_selected(points=resized.points)
    assert canvas.result().pixelColor(40, 40) == QColor("#00ff00")
    canvas.undo()
    assert canvas.annotations[0].points == moved.points
    canvas.redo()
    assert canvas.annotations[0].points[-1] == QPointF(60, 60)
    canvas.select(0)
    canvas.delete_selected()
    assert not canvas.annotations
    canvas.undo()
    assert canvas.annotations[0] == resized
    canvas.close()
    assert app is not None


def test_crop_effects_and_numbering_history():
    app = QApplication.instance() or QApplication([])
    canvas = Canvas()
    source = QImage(80, 60, QImage.Format.Format_RGB32)
    source.fill(QColor("white"))
    for x in range(10, 50, 2):
        for y in range(10, 40):
            source.setPixelColor(x, y, QColor("red"))
    canvas.set_image(source)
    points = (QPointF(10, 10), QPointF(50, 40))
    for tool in ("mosaic", "blur"):
        result = render_image(source, [Annotation(tool, points, "#ff0000", 2)])
        assert result.pixelColor(10, 20) != source.pixelColor(10, 20)
        assert result.pixelColor(5, 5) == QColor("white")
    canvas._append(Annotation("redact", points, "#ff0000", 2, opacity=10))
    assert canvas.result().pixelColor(10, 20) == QColor("black")
    assert canvas.result().pixelColor(49, 39) == QColor("black")
    assert source.pixelColor(10, 20) == QColor("red")

    canvas.set_tool("number")
    canvas.add_number(QPointF(55, 15))
    canvas.add_number(QPointF(65, 40))
    assert [item.text for item in canvas.annotations[1:]] == ["1", "2"]
    canvas.crop_to(QRectF(10, 10, 40, 30))
    assert canvas.result().width() == 40
    assert canvas.result().height() == 30
    assert canvas.result().pixelColor(0, 0) == QColor("black")
    canvas.undo()
    assert canvas.result().size() == source.size()
    canvas.redo()
    assert canvas.result().width() == 40
    canvas.close()
    assert app is not None


def test_auto_save_preserves_capture_on_failure(tmp_path, monkeypatch):
    from capture_app.window import MainWindow

    app = QApplication.instance() or QApplication([])
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    watch = tmp_path / "watch"
    watch.mkdir()
    output = tmp_path / "output"
    window = MainWindow()
    window.timer.stop()
    try:
        window.settings.watch_directory = str(watch)
        window.settings.save_directory = str(output)
        window.settings.auto_copy = False
        window.settings.auto_save = True
        window.settings.cleanup_imported = True
        window._start_watcher()
        image = QImage(20, 20, QImage.Format.Format_RGB32)
        image.fill(QColor("white"))
        first = watch / "first.png"
        assert image.save(str(first))
        window.poll()
        window.poll()
        assert first.exists()
        assert not output.exists()

        output.mkdir()
        second = watch / "second.png"
        assert image.save(str(second))
        window.poll()
        window.poll()
        assert first.exists()
        assert not second.exists()
        [saved] = list(output.glob("*.png"))
        assert QImage(str(saved)).size() == image.size()
    finally:
        window.close()
    assert app is not None


def test_composite_cache_and_shared_result():
    app = QApplication.instance() or QApplication([])
    canvas = Canvas()
    source = QImage(100, 80, QImage.Format.Format_RGB32)
    source.fill(QColor("white"))
    canvas.set_image(source)
    source.fill(QColor("blue"))
    assert canvas.source.pixelColor(0, 0) == QColor("white")
    canvas._append(Annotation("redact", (QPointF(10, 10), QPointF(50, 50)), "#ff0000", 2))
    cached = canvas.composite()
    result = canvas.result()
    assert result.cacheKey() == cached.cacheKey()
    result.fill(QColor("green"))
    assert canvas.result().pixelColor(20, 20) == QColor("black")
    canvas.crop_to(QRectF(10, 10, 30, 30))
    assert canvas.composite() is cached
    assert canvas.result().size().width() == 30
    canvas.undo()
    assert canvas.composite() is cached
    canvas.undo()
    assert not canvas.has_effects
    assert canvas.composite() is not cached
    assert canvas.result().pixelColor(20, 20) == QColor("white")
    canvas.close()
    assert app is not None


def test_empty_page_buttons_have_uniform_size(tmp_path, monkeypatch):
    from PyQt6.QtWidgets import QPushButton
    from capture_app.window import MainWindow

    app = QApplication.instance() or QApplication([])
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    window = MainWindow()
    try:
        buttons = window.pages.widget(0).findChildren(QPushButton)
        assert len(buttons) == 4
        assert len({(button.width(), button.height()) for button in buttons}) == 1
        assert buttons[0].text() == "캡처 사용법"
    finally:
        window.close()
    assert app is not None
