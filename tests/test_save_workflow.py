import pytest

from PyQt6.QtCore import QPointF
from PyQt6.QtGui import QColor, QImage, QImageReader
from PyQt6.QtWidgets import QApplication, QFileDialog, QMessageBox, QDialog

from capture_app.editor import Annotation
from capture_app.export_options import FORMATS
from capture_app.preferences import SettingsDialog
from capture_app.settings import Settings, load_settings
from capture_app.storage import export_image, read_image
from capture_app.window import MainWindow


def image(color="white"):
    result = QImage(32, 32, QImage.Format.Format_RGB32)
    result.fill(QColor(color))
    return result


@pytest.fixture
def window(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    widget = MainWindow()
    yield widget
    monkeypatch.setattr(widget, "_confirm_replace", lambda: True)
    widget.close()
    widget.deleteLater()
    app.processEvents()


def test_settings_save_tab_remembers_format_quality_and_pattern(window):
    dialog = SettingsDialog(window.settings)
    dialog.save_format.setCurrentIndex(dialog.save_format.findData("webp"))
    dialog.jpg_quality.setValue(72)
    dialog.webp_quality.setValue(84)
    dialog.filename_pattern.setText("capture_{date}")
    assert dialog.filename_preview.text().startswith("capture_")
    assert dialog.filename_preview.text().endswith(".webp")
    dialog.accept()
    assert dialog.result() == QDialog.DialogCode.Accepted
    assert window.settings.save_format == "png"
    window.settings = dialog.result_settings
    window._persist()
    saved = load_settings()
    assert saved.save_format == "webp"
    assert saved.jpg_quality == 72
    assert saved.webp_quality == 84
    assert saved.filename_pattern == "capture_{date}"


def test_settings_warns_before_lossy_autosave_cleanup(tmp_path, window, monkeypatch):
    watch = tmp_path / "watch"
    watch.mkdir()
    output = tmp_path / "output"
    output.mkdir()
    settings = Settings(watch_directory=str(watch), save_directory=str(output),
                        cleanup_imported=True, auto_save=True)
    dialog = SettingsDialog(settings)
    dialog.save_format.setCurrentIndex(dialog.save_format.findData("jpg"))
    warnings = []
    monkeypatch.setattr(QMessageBox, "question", lambda *args: (
        warnings.append(args[2]) or QMessageBox.StandardButton.No))
    dialog.accept()
    assert warnings and "화질" in warnings[0]
    assert dialog.result_settings.save_format == "png"
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)
    dialog.accept()
    assert dialog.result_settings.save_format == "jpg"


def test_ctrl_s_and_save_as_use_format_and_its_quality(tmp_path, window, monkeypatch):
    window.settings.save_directory = str(tmp_path)
    window.settings.save_format = "jpg"
    window.settings.jpg_quality = 75
    window.settings.webp_quality = 82
    window.settings.filename_pattern = "capture"
    assert window._load(image())
    window.canvas._append(Annotation("redact", (QPointF(0, 0), QPointF(10, 10)), "#000000", 2))
    calls = []

    def export_spy(result, path, image_format, quality):
        calls.append((path, image_format, quality))
        export_image(result, path, image_format, quality)

    monkeypatch.setattr("capture_app.window.export_image", export_spy)
    assert window.save_image()
    assert not window.dirty
    assert calls[0] == (tmp_path / "capture.jpg", "jpg", 75)
    assert bytes(QImageReader.imageFormat(str(tmp_path / "capture.jpg"))) == b"jpeg"

    def choose_file(*args):
        assert all(spec.file_filter in args[3] for spec in FORMATS.values())
        assert args[4] == FORMATS["jpg"].file_filter
        return str(tmp_path / "other.png"), FORMATS["webp"].file_filter

    monkeypatch.setattr(QFileDialog, "getSaveFileName", choose_file)
    window.save_as()
    assert calls[-1] == (tmp_path / "other.webp", "webp", 82)
    assert (tmp_path / "other.webp").read_bytes()[8:12] == b"WEBP"
    assert read_image(tmp_path / "other.webp").size() == image().size()
    assert not (tmp_path / "other.png").exists()
    assert load_settings().save_format == "jpg"  # 일회성 형식 선택은 기본값을 바꾸지 않습니다.
    assert window.save_image()
    assert calls[-1][0].name == "capture_01.jpg"


def test_save_as_final_path_overwrite_cancel_keeps_edits(tmp_path, window, monkeypatch):
    assert window._load(image())
    window.canvas._append(Annotation("line", (QPointF(1, 1), QPointF(10, 10)), "#ff0000", 2))
    existing = tmp_path / "other.webp"
    existing.write_bytes(b"original")
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        lambda *args: (str(tmp_path / "other.png"), FORMATS["webp"].file_filter))
    prompts = []
    monkeypatch.setattr(QMessageBox, "question", lambda *args: (
        prompts.append(args[2]) or QMessageBox.StandardButton.No))
    window.save_as()
    assert "other.webp" in prompts[0]
    assert existing.read_bytes() == b"original"
    assert window.dirty


def test_autosave_respects_clipboard_first_and_retains_original_on_failure(tmp_path, window, monkeypatch):
    watch = tmp_path / "watch"
    output = tmp_path / "output"
    watch.mkdir()
    output.mkdir()
    window.settings.watch_directory = str(watch)
    window.settings.save_directory = str(output)
    window.settings.auto_copy = True
    window.settings.auto_save = True
    window.settings.cleanup_imported = True
    window.settings.save_format = "webp"
    window.settings.webp_quality = 77
    window.settings.filename_pattern = "auto"
    window._start_watcher()
    window.timer.stop()
    first = watch / "first.png"
    assert image("blue").save(str(first))

    def failing_export(result, path, image_format, quality):
        assert QApplication.clipboard().image().pixelColor(15, 15) == QColor("blue")
        assert path.name == "auto.webp"
        assert (image_format, quality) == ("webp", 77)
        raise OSError("encoder failure")

    monkeypatch.setattr("capture_app.window.export_image", failing_export)
    window.poll()
    window.poll()
    assert first.exists()
    assert not list(output.iterdir())

    second = watch / "second.png"
    assert image("green").save(str(second))

    def successful_export(result, path, image_format, quality):
        assert QApplication.clipboard().image().pixelColor(15, 15) == QColor("green")
        export_image(result, path, image_format, quality)

    monkeypatch.setattr("capture_app.window.export_image", successful_export)
    window.poll()
    window.poll()
    assert first.exists()
    assert not second.exists()
    [saved] = list(output.iterdir())
    assert saved.name == "auto.webp"
    assert saved.read_bytes()[8:12] == b"WEBP"
    assert read_image(saved).size() == image().size()
