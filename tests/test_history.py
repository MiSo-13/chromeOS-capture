from dataclasses import replace

import pytest

from PyQt6.QtCore import QPointF, QRectF
from PyQt6.QtGui import QColor, QImage
from PyQt6.QtWidgets import QApplication, QMessageBox

from capture_app.editor import Annotation
from capture_app.history import CaptureHistory
from capture_app.window import MainWindow


def image(color="white", width=100, height=80):
    result = QImage(width, height, QImage.Format.Format_RGB32)
    result.fill(QColor(color))
    return result


def annotate(canvas):
    canvas._append(Annotation("redact", (QPointF(0, 0), QPointF(50, 40)), "#000000", 2))


@pytest.fixture
def window(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    widget = MainWindow()
    widget.show()
    app.processEvents()
    yield widget
    monkeypatch.setattr(widget, "_confirm_replace", lambda: True)
    widget.close()
    widget.deleteLater()
    app.processEvents()


def test_switch_restores_edits_crop_redo_zoom_and_saved_state(window, tmp_path):
    assert window._load(image())
    first = window.current_entry
    annotate(window.canvas)
    assert first.thumbnail.pixelColor(10, 10) == QColor("black")
    window.canvas.crop_to(QRectF(0, 0, 50, 40))
    assert window._export(tmp_path / "first.png")
    window.canvas.undo()
    assert window.dirty
    window.canvas.set_zoom(2.0)
    assert window._load(image("blue"))
    assert not window.dirty
    assert not window.canvas.undo_items
    assert window.canvas.result().pixelColor(0, 0) == QColor("blue")

    window.history_list.setCurrentRow(0)
    assert window.current_entry is first
    assert window.dirty
    assert window.canvas.result().size() == image().size()
    assert window.canvas.result().pixelColor(10, 10) == QColor("black")
    assert window.canvas.transform().m11() == pytest.approx(2.0)
    assert window.redo_action.isEnabled()
    window.canvas.redo()
    assert window.canvas.result().width() == 50
    assert not window.dirty
    assert not first.dirty
    window.canvas.undo()
    window.next_capture()
    assert window.canvas.result().pixelColor(0, 0) == QColor("blue")
    assert not window.canvas.undo_items


def test_auto_capture_keeps_dirty_image_and_exports_new_capture(window, tmp_path):
    watch = tmp_path / "watch"
    output = tmp_path / "output"
    watch.mkdir()
    output.mkdir()
    window.settings.watch_directory = str(watch)
    window.settings.save_directory = str(output)
    window.settings.auto_save = True
    window.settings.auto_copy = True
    window.settings.cleanup_imported = True
    window._start_watcher()
    window.timer.stop()
    assert window._load(image())
    first = window.current_entry
    annotate(window.canvas)

    path = watch / "new.png"
    assert image("blue").save(str(path))
    window.poll()
    window.poll()
    assert window.current_entry is first
    assert window.dirty
    assert window.canvas.result().pixelColor(10, 10) == QColor("black")
    assert len(window.history.entries) == 2
    assert QApplication.clipboard().image().pixelColor(10, 10) == QColor("blue")
    [saved] = list(output.glob("*.png"))
    assert QImage(str(saved)).pixelColor(10, 10) == QColor("blue")
    assert not path.exists()
    window.poll()
    assert len(window.history.entries) == 2
    window.next_capture()
    assert not window.dirty
    assert window.canvas.result().pixelColor(10, 10) == QColor("blue")


def test_history_capacity_evicts_only_clean_and_is_atomic(window):
    window.history = CaptureHistory(max_images=2, max_source_bytes=100_000)
    assert window._load(image())
    first = window.current_entry
    annotate(window.canvas)
    assert window._load(image("blue"))
    second = window.current_entry
    # 오래된 미저장 편집 대신 저장된/미편집 이미지를 제거합니다.
    assert window._load(image("green"))
    third = window.current_entry
    assert window.history.entries == [first, third]
    assert second not in window.history.entries
    annotate(window.canvas)
    assert not window._load(image("yellow"))
    assert window.history.entries == [first, third]
    assert window.history_list.count() == 2
    assert window.current_entry is third
    assert window.dirty


def test_history_byte_limit_does_not_partially_evict():
    source = image(width=10, height=10)
    history = CaptureHistory(max_images=20, max_source_bytes=source.sizeInBytes() * 2)
    clean = history.append(source, "이미지")
    dirty = history.append(source, "이미지")
    dirty.document.state = replace(dirty.document.state, annotations=[Annotation("number", (QPointF(),), "#000000", 2, "1")])
    large = image(width=20, height=10)
    assert history.append(large, "캡처") is None
    assert history.entries == [clean, dirty]
    # 한도를 초과하는 이미지 한 장은 다른 미저장 편집이 없는 경우에만 허용합니다.
    history.entries.remove(dirty)
    huge = image(width=30, height=10)
    assert history.append(huge, "캡처")
    assert len(history.entries) == 1
    assert history.entries[0].source_bytes > history.max_source_bytes


def test_full_list_leaves_capture_unacknowledged_until_space(window, tmp_path):
    watch = tmp_path / "watch"
    watch.mkdir()
    window.history = CaptureHistory(max_images=1)
    window.settings.watch_directory = str(watch)
    window.settings.auto_copy = True
    window.settings.cleanup_imported = True
    window._start_watcher()
    window.timer.stop()
    assert window._load(image())
    annotate(window.canvas)
    original = watch / "new.png"
    assert image("blue").save(str(original))
    window.poll()
    window.poll()
    assert original.exists()
    assert original not in window.watcher.seen
    assert window.blocked_capture is not None
    assert len(window.history.entries) == 1
    # 저장 후 기존 이미지가 자동 정리될 수 있으므로 가져오기를 재개합니다.
    assert window._export(tmp_path / "saved.png")
    window.poll()
    assert window.blocked_capture is None
    assert not original.exists()
    assert len(window.history.entries) == 1
    assert window.canvas.result().pixelColor(0, 0) == QColor("blue")


def test_close_and_exit_check_all_dirty_images(window, monkeypatch):
    assert window._load(image())
    first = window.current_entry
    annotate(window.canvas)
    assert window._load(image("blue"))
    second = window.current_entry
    annotate(window.canvas)

    choices = iter([QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Discard,
                    QMessageBox.StandardButton.Cancel])
    monkeypatch.setattr(QMessageBox, "question", lambda *args, **kwargs: next(choices))
    window.close_current_image()
    assert window.current_entry is second
    # 종료 중 앞의 이미지를 폐기하기로 해도 뒤 이미지에서 취소하면 모두 보존합니다.
    assert not window.close()
    assert len(window.history.entries) == 2
    assert first.dirty and second.dirty
    assert window.current_entry is second

    monkeypatch.setattr(QMessageBox, "question", lambda *args, **kwargs: QMessageBox.StandardButton.Discard)
    window.close_current_image()
    assert window.current_entry is first
    window.close_current_image()
    assert not window.history.entries
    assert window.canvas.source.isNull()
    assert window.pages.currentIndex() == 0
    assert window.history_bar.isHidden()
