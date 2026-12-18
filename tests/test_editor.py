from datetime import datetime

from PyQt6.QtCore import QPointF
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
