import pytest

from PyQt6.QtCore import QMimeData, QPointF, QRectF, Qt, QUrl
from PyQt6.QtGui import QColor, QContextMenuEvent, QDragEnterEvent, QDragMoveEvent, QDropEvent, QImage
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from capture_app.editor import Canvas
from capture_app.rendering import Annotation, annotation_bounds
from capture_app.window import MainWindow


def image(color="white", width=160, height=120):
    result = QImage(width, height, QImage.Format.Format_RGB32)
    result.fill(QColor(color))
    return result


def rectangle(color):
    return Annotation("rectangle", (QPointF(20, 20), QPointF(70, 70)), color, 2, fill=True)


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
        widget.external_shutdown = True
        widget.close()
        widget.deleteLater()
        app.processEvents()


def test_reorder_changes_composite_and_is_undoable():
    app = QApplication.instance() or QApplication([])
    canvas = Canvas()
    canvas.set_image(image())
    try:
        red, green, blue = [rectangle(color) for color in ("#ff0000", "#00ff00", "#0000ff")]
        for item in (red, green, blue):
            canvas._append(item)
        canvas.select(0)
        assert canvas.result().pixelColor(45, 45) == QColor("blue")
        assert not canvas.can_reorder_selected("back")
        assert canvas.reorder_selected("forward")
        assert canvas.annotations == [green, red, blue]
        assert canvas.selected_item() is red
        assert canvas.reorder_selected("front")
        assert canvas.annotations == [green, blue, red]
        assert canvas.result().pixelColor(45, 45) == QColor("red")
        history_count = len(canvas.undo_items)
        assert not canvas.reorder_selected("forward")
        assert len(canvas.undo_items) == history_count
        assert canvas.reorder_selected("backward")
        assert canvas.annotations == [green, red, blue]
        assert canvas.reorder_selected("back")
        assert canvas.annotations == [red, green, blue]
        assert canvas.selected_item() is red
        canvas.undo()
        assert canvas.annotations == [green, red, blue]
        canvas.redo()
        assert canvas.annotations == [red, green, blue]
        assert canvas.result().pixelColor(45, 45) == QColor("blue")
    finally:
        canvas.close()
    assert app is not None


def test_duplicate_photo_shares_pixels_and_arrow_keys_move_at_any_zoom(window):
    window._load(image())
    QApplication.clipboard().setImage(image("red", 50, 30))
    window.paste_image()
    canvas = window.canvas
    original = canvas.selected_item()
    assert original.tool == "image"
    original_bounds = annotation_bounds(original)
    source_bytes = window.current_entry.source_bytes
    QTest.keyClick(canvas, Qt.Key.Key_D, Qt.KeyboardModifier.ControlModifier)
    assert len(canvas.annotations) == 2
    duplicate = canvas.selected_item()
    assert duplicate.image is original.image
    assert window.current_entry.source_bytes == source_bytes
    assert annotation_bounds(duplicate).topLeft() == original_bounds.topLeft() + QPointF(10, 10)

    canvas.set_zoom(2)
    QTest.keyClick(canvas, Qt.Key.Key_Right)
    QTest.keyClick(canvas, Qt.Key.Key_Up, Qt.KeyboardModifier.ShiftModifier)
    moved = canvas.selected_item()
    assert annotation_bounds(moved).topLeft() == original_bounds.topLeft() + QPointF(11, 0)
    assert canvas.annotations[0] == original
    canvas.undo()
    assert annotation_bounds(canvas.annotations[1]).topLeft() == original_bounds.topLeft() + QPointF(11, 10)
    canvas.redo()
    assert canvas.annotations[1] == moved
    canvas.undo()
    canvas.undo()
    canvas.undo()
    assert canvas.annotations == [original]
    assert not window.duplicate_action.isEnabled()


def test_move_is_clamped_and_duplication_keeps_both_elements():
    app = QApplication.instance() or QApplication([])
    canvas = Canvas()
    canvas.set_image(image(width=100, height=80))
    try:
        item = Annotation("rectangle", (QPointF(80, 60), QPointF(99, 79)), "#ff3030", 2)
        canvas._append(item)
        canvas.select(0)
        assert canvas.move_selected(QPointF(100, 100))
        bounds = annotation_bounds(canvas.selected_item())
        assert bounds.left() == 99 and bounds.top() == 79
        assert not canvas.move_selected(QPointF(10, 10))
        assert canvas.duplicate_selected()
        bounds = annotation_bounds(canvas.selected_item())
        assert bounds.topLeft() == QPointF(89, 69)
        assert len(canvas.annotations) == 2
    finally:
        canvas.close()
    assert app is not None


def test_context_menu_selects_clicked_topmost_element(window, monkeypatch):
    window._load(image())
    canvas = window.canvas
    canvas._append(rectangle("#ff0000"))
    canvas._append(rectangle("#0000ff"))
    window.change_tool("pen")
    called = []
    monkeypatch.setattr(window.element_menu, "exec", lambda pos: called.append(pos))
    local = canvas.mapFromScene(QPointF(45, 45))
    global_pos = canvas.viewport().mapToGlobal(local)
    context = QContextMenuEvent(QContextMenuEvent.Reason.Mouse, local, global_pos)
    QApplication.sendEvent(canvas.viewport(), context)
    assert called == [global_pos]
    assert canvas.selected_index == 1
    assert canvas.tool == "select"
    assert window.tool_actions["select"].isChecked()
    assert window.duplicate_action.isEnabled()
    assert not window.order_actions["front"].isEnabled()
    assert window.order_actions["back"].isEnabled()
    window.order_actions["back"].trigger()
    assert canvas.selected_index == 0
    assert canvas.result().pixelColor(45, 45) == QColor("red")
    assert window.order_actions["front"].isEnabled()
    assert not window.order_actions["back"].isEnabled()


def send_drop(target, mime, point, actions=Qt.DropAction.CopyAction | Qt.DropAction.MoveAction):
    enter = QDragEnterEvent(point, actions, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(target, enter)
    if not enter.isAccepted():
        return enter, None
    move = QDragMoveEvent(point, actions, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(target, move)
    assert move.isAccepted()
    drop = QDropEvent(QPointF(point), actions, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(target, drop)
    return enter, drop


def file_mime(*paths):
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(path)) for path in paths])
    return mime


def test_drop_opens_new_document_then_inserts_photo_at_cursor(window, tmp_path):
    base = tmp_path / "base.png"
    photo = tmp_path / "photo.png"
    assert image().save(str(base))
    assert image("red", 40, 30).save(str(photo))
    base_bytes, photo_bytes = base.read_bytes(), photo.read_bytes()
    enter, drop = send_drop(window, file_mime(base), window.rect().center())
    assert enter.isAccepted()
    assert drop is not None and drop.isAccepted()
    assert drop.dropAction() == Qt.DropAction.CopyAction
    assert len(window.history.entries) == 1
    assert not window.canvas.annotations

    window.canvas.set_zoom(1)
    QApplication.processEvents()
    target_center = QPointF(50, 40)
    point = window.canvas.mapFromScene(target_center)
    enter, drop = send_drop(window.canvas.viewport(), file_mime(photo), point)
    assert drop is not None and drop.isAccepted()
    assert drop.dropAction() == Qt.DropAction.CopyAction
    assert len(window.history.entries) == 1
    assert window.canvas.selected_item().tool == "image"
    assert annotation_bounds(window.canvas.selected_item()) == QRectF(30, 25, 40, 30)
    assert window.canvas.result().pixelColor(50, 40) == QColor("red")
    assert window.canvas.result().pixelColor(5, 5) == QColor("white")
    assert base.read_bytes() == base_bytes and photo.read_bytes() == photo_bytes
    window.canvas.undo()
    assert not window.canvas.annotations
    window.canvas.redo()
    assert window.canvas.result().pixelColor(50, 40) == QColor("red")


def test_drop_rejects_nonfiles_and_move_only_and_handles_corrupt_image(window, tmp_path):
    window._load(image())
    bad = tmp_path / "corrupt.png"
    bad.write_bytes(b"not an image")
    remote = QMimeData()
    remote.setUrls([QUrl("https://example.com/photo.png")])
    target = window.canvas.viewport()
    point = target.rect().center()
    enter, drop = send_drop(target, remote, point)
    assert not enter.isAccepted() and drop is None
    enter, drop = send_drop(target, file_mime(bad), point, Qt.DropAction.MoveAction)
    assert not enter.isAccepted() and drop is None
    enter, drop = send_drop(target, file_mime(bad), point)
    assert enter.isAccepted() and drop is not None and not drop.isAccepted()
    assert "실패" in window.statusBar().currentMessage()
    assert not window.canvas.annotations
    assert bad.read_bytes() == b"not an image"


def test_effect_order_uses_same_composite_for_copy_and_save(window, tmp_path):
    window._load(image())
    assert window.canvas.add_image(image("red", 60, 40))
    canvas = window.canvas
    canvas._append(Annotation("redact", (QPointF(65, 45), QPointF(95, 75)), "#000000", 1))
    assert canvas.result().pixelColor(80, 60) == QColor("black")
    canvas.select(0)
    assert canvas.reorder_selected("front")
    assert canvas.result().pixelColor(80, 60) == QColor("red")
    canvas.undo()
    assert canvas.result().pixelColor(80, 60) == QColor("black")
    assert window.copy_image()
    assert QApplication.clipboard().image().pixelColor(80, 60) == QColor("black")
    output = tmp_path / "composite.png"
    assert window._export(output)
    assert QImage(str(output)).pixelColor(80, 60) == QColor("black")


def test_multiple_files_open_separately_or_insert_as_elements(window, tmp_path):
    first = tmp_path / "first.PNG"
    second = tmp_path / "second.bmp"
    assert image("white").save(str(first))
    assert image("blue", 30, 20).save(str(second))
    mime = file_mime(first, second)
    _, drop = send_drop(window, mime, window.rect().center())
    assert drop is not None and drop.isAccepted()
    assert len(window.history.entries) == 2
    assert not window.canvas.annotations

    assert window._show_entry(window.history.entries[0])
    canvas = window.canvas
    canvas.set_zoom(1)
    QApplication.processEvents()
    point = canvas.mapFromScene(QPointF(50, 40))
    _, drop = send_drop(canvas.viewport(), mime, point)
    assert drop is not None and drop.isAccepted()
    assert len(window.history.entries) == 2
    assert [item.tool for item in canvas.annotations] == ["image", "image"]
    assert canvas.selected_index == 1
    assert annotation_bounds(canvas.selected_item()).center() == QPointF(62, 52)
