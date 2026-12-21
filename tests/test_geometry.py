from PyQt6.QtCore import QPointF, QRectF, QSize
from PyQt6.QtGui import QColor, QImage
from PyQt6.QtWidgets import QApplication, QDialogButtonBox

from capture_app.editor import Annotation, Canvas
from capture_app.rendering import annotation_bounds, move_annotation, resize_annotation
from capture_app.resize_dialog import ResizeDialog
from capture_app.window import MainWindow


def test_rotate_and_flip_pixels_and_history():
    app = QApplication.instance() or QApplication([])
    source = QImage(3, 2, QImage.Format.Format_ARGB32)
    for y in range(2):
        for x in range(3):
            source.setPixelColor(x, y, QColor(30 + x * 50, 40 + y * 80, 10, 255))
    source.setPixelColor(0, 0, QColor(0, 0, 0, 0))
    canvas = Canvas()
    canvas.set_image(source)
    assert canvas.transform_image("rotate_right")
    assert canvas.result().size() == QSize(2, 3)
    for y in range(2):
        for x in range(3):
            assert canvas.result().pixelColor(1 - y, x) == source.pixelColor(x, y)
    assert canvas.transform_image("flip_horizontal")
    for y in range(2):
        for x in range(3):
            assert canvas.result().pixelColor(y, x) == source.pixelColor(x, y)
    assert canvas.transform_image("flip_vertical")
    for y in range(2):
        for x in range(3):
            assert canvas.result().pixelColor(y, 2 - x) == source.pixelColor(x, y)
    canvas.undo()
    canvas.undo()
    canvas.undo()
    assert canvas.result().size() == source.size()
    assert canvas.result().pixelColor(2, 1) == source.pixelColor(2, 1)
    canvas.redo()
    assert canvas.result().size() == QSize(2, 3)
    assert canvas.transform_image("rotate_left")
    assert canvas.result().size() == source.size()
    assert canvas.result().pixelColor(2, 1) == source.pixelColor(2, 1)
    assert canvas.snapshot().source.cacheKey() == source.cacheKey()
    canvas.close()
    assert app is not None


def test_transform_cropped_image_preserves_editable_annotations():
    app = QApplication.instance() or QApplication([])
    source = QImage(100, 80, QImage.Format.Format_RGB32)
    source.fill(QColor("green"))
    canvas = Canvas()
    canvas.set_image(source)
    canvas._append(Annotation("redact", (QPointF(20, 20), QPointF(40, 40)), "#000000", 2))
    canvas._append(Annotation("text", (QPointF(45, 25),), "#ffffff", 2, "TEST"))
    canvas.crop_to(QRectF(10, 10, 60, 50))
    assert canvas.transform_image("rotate_right")
    assert canvas.result().size() == QSize(50, 60)
    assert canvas.result().pixelColor(30, 15) == QColor("black")
    assert canvas.result().pixelColor(5, 5) == QColor("green")
    assert canvas.transform_image("resize", QSize(100, 120))
    assert canvas.result().size() == QSize(100, 120)
    assert canvas.result().pixelColor(60, 30) == QColor("black")
    assert len(canvas.annotations) == 2
    redact = canvas.annotations[0]
    before = annotation_bounds(redact)
    moved = move_annotation(redact, QPointF(10, 5))
    assert annotation_bounds(moved).topLeft() == before.topLeft() + QPointF(10, 5)
    resized = resize_annotation(moved, annotation_bounds(moved).bottomRight() + QPointF(20, 10))
    assert annotation_bounds(resized).size().width() == before.width() + 20
    canvas.select(1)
    canvas.replace_selected(text="EDITED")
    assert canvas.annotations[1].text == "EDITED"
    canvas.undo()  # 텍스트 수정
    canvas.undo()  # 크기 조절
    canvas.undo()  # 회전
    assert canvas.result().size() == QSize(60, 50)
    assert canvas.annotations[1].text == "TEST"
    canvas.undo()  # 자르기
    assert canvas.result().size() == source.size()
    canvas.close()
    assert app is not None


def test_resize_does_not_restore_pixels_outside_crop_and_rejects_oversized():
    app = QApplication.instance() or QApplication([])
    source = QImage(8, 8, QImage.Format.Format_RGB32)
    source.fill(QColor("red"))
    for y in range(2, 6):
        for x in range(2, 6):
            source.setPixelColor(x, y, QColor("blue"))
    canvas = Canvas()
    canvas.set_image(source)
    canvas.crop_to(QRectF(2, 2, 4, 4))
    assert canvas.transform_image("resize", QSize(40, 40))
    result = canvas.result()
    assert all(result.pixelColor(x, y) == QColor("blue") for x in (0, 39) for y in (0, 39))
    state = canvas.state()
    count = len(canvas.undo_items)
    assert not canvas.transform_image("resize", QSize(16_384, 16_384))
    assert canvas.state() == state
    assert len(canvas.undo_items) == count
    canvas.close()
    assert app is not None


def test_history_switch_and_save_keeps_geometry(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    window = MainWindow()
    source = QImage(100, 60, QImage.Format.Format_RGB32)
    source.fill(QColor("white"))
    try:
        assert window._load(source)
        first = window.current_entry
        assert window.canvas.transform_image("rotate_right")
        assert window.canvas.transform_image("resize", QSize(30, 50))
        assert window._export(tmp_path / "resized.png")
        assert not window.dirty
        window.canvas.undo()
        assert window.dirty
        assert window._load(source)
        window.history_list.setCurrentRow(0)
        assert window.current_entry is first
        assert window.canvas.result().size() == QSize(60, 100)
        assert window.dirty
        window.canvas.redo()
        assert window.canvas.result().size() == QSize(30, 50)
        assert not window.dirty
        assert QImage(str(tmp_path / "resized.png")).size() == QSize(30, 50)
        assert first.source_bytes == source.sizeInBytes()
    finally:
        monkeypatch.setattr(window, "_confirm_replace", lambda: True)
        window.close()
    assert app is not None


def test_resize_dialog_ratio_and_limit():
    app = QApplication.instance() or QApplication([])
    dialog = ResizeDialog(QSize(100, 50))
    dialog.width_input.setValue(200)
    assert dialog.target_size() == QSize(200, 100)
    dialog.height_input.setValue(25)
    assert dialog.target_size() == QSize(50, 25)
    dialog.keep_ratio.setChecked(False)
    dialog.width_input.setValue(16_384)
    dialog.height_input.setValue(16_384)
    assert not dialog.buttons.button(QDialogButtonBox.StandardButton.Ok).isEnabled()
    dialog.width_input.setValue(100)
    assert dialog.buttons.button(QDialogButtonBox.StandardButton.Ok).isEnabled()
    dialog.close()
    assert app is not None
