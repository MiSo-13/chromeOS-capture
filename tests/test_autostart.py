from pathlib import Path
import shutil

import pytest

from PyQt6.QtWidgets import QApplication, QDialog, QMessageBox, QSystemTrayIcon

from capture_app import autostart
from capture_app.main import main
from capture_app.preferences import SettingsDialog
from capture_app.settings import Settings, load_settings, save_settings
from capture_app.window import MainWindow


@pytest.fixture
def user_service(monkeypatch, tmp_path):
    config = tmp_path / "config"
    unit = tmp_path / "usr/lib/systemd/user" / autostart.SERVICE
    unit.parent.mkdir(parents=True)
    shutil.copyfile(Path(__file__).resolve().parents[1] / "packaging" / autostart.SERVICE, unit)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(config))
    monkeypatch.setattr(autostart, "UNIT_PATH", unit)
    monkeypatch.setattr(autostart, "_supported", lambda: True)
    return unit, config / "systemd/user/default.target.wants" / autostart.SERVICE


def test_autostart_registration_only_creates_user_service_link(user_service):
    unit, target = user_service
    assert autostart.autostart_status() is False
    autostart.set_autostart(True)
    assert target.is_symlink()
    assert target.resolve() == unit
    assert autostart.autostart_status() is True
    autostart.set_autostart(True)
    autostart.set_autostart(False)
    assert not target.is_symlink()
    assert autostart.autostart_status() is False
    assert unit.is_file()


def test_autostart_preserves_user_override_and_conflicting_link(user_service, tmp_path):
    _, target = user_service
    target.parent.mkdir(parents=True)
    custom = tmp_path / "custom.service"
    custom.write_text("custom")
    target.symlink_to(custom)
    assert autostart.autostart_status() is None
    with pytest.raises(OSError):
        autostart.set_autostart(False)
    assert target.resolve() == custom

    target.unlink()
    override = target.parent.parent / autostart.SERVICE
    override.symlink_to("/dev/null")
    assert autostart.autostart_status() is None
    with pytest.raises(OSError):
        autostart.set_autostart(True)
    assert override.is_symlink()
    assert not target.exists()


def test_source_run_cannot_change_installed_service(monkeypatch):
    monkeypatch.delattr(autostart.sys, "frozen", raising=False)
    monkeypatch.setattr(autostart, "is_chromeos_linux", lambda: True)
    assert autostart.autostart_status() is None
    with pytest.raises(OSError):
        autostart.set_autostart(True)


def test_preferences_opt_in_cancel_confirm_and_failure(monkeypatch, tmp_path):
    app = QApplication.instance() or QApplication([])
    calls = []
    monkeypatch.setattr("capture_app.preferences.autostart_status", lambda: False)
    monkeypatch.setattr("capture_app.preferences.set_autostart", calls.append)
    dialog = SettingsDialog(Settings())
    assert not dialog.auto_start.isChecked()
    assert not dialog.start_in_background.isEnabled()
    dialog.auto_start.setChecked(True)
    assert dialog.start_in_background.isEnabled()
    dialog.start_in_background.setChecked(False)
    dialog.reject()
    assert not calls

    dialog = SettingsDialog(Settings())
    dialog.auto_start.setChecked(True)
    dialog.start_in_background.setChecked(False)
    dialog.accept()
    assert calls == [True]
    assert dialog.result() == QDialog.DialogCode.Accepted
    assert not dialog.result_settings.start_in_background
    path = tmp_path / "settings.json"
    save_settings(dialog.result_settings, path)
    assert not load_settings(path).start_in_background

    def fail(_enabled):
        raise OSError("test failure")

    monkeypatch.setattr("capture_app.preferences.set_autostart", fail)
    monkeypatch.setattr(QMessageBox, "warning", lambda *_args: None)
    dialog = SettingsDialog(Settings())
    dialog.auto_start.setChecked(True)
    dialog.accept()
    assert dialog.result() != QDialog.DialogCode.Accepted
    assert dialog.autostart_enabled is False
    assert app is not None


def test_background_start_independent_of_close_setting(monkeypatch, tmp_path):
    app = QApplication.instance() or QApplication([])
    previous = app.quitOnLastWindowClosed()
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setattr(QSystemTrayIcon, "isSystemTrayAvailable", lambda: False)
    window = MainWindow()
    try:
        assert not window.settings.keep_running
        window.enable_system_integration()
        window.start_background()
        assert not window.isVisible()
        assert window.background_indicator.isVisible()
        window.background_indicator.open_button.click()
        app.processEvents()
        assert window.isVisible()
        assert not window.background_indicator.isVisible()
        assert not window.settings.keep_running
        assert window.close()
        assert not window.timer.isActive()
    finally:
        window.system_integration = False
        window.close()
        if window.background_indicator:
            window.background_indicator.deleteLater()
        app.setQuitOnLastWindowClosed(previous)


def test_background_start_can_quit_without_opening_editor(monkeypatch, tmp_path):
    app = QApplication.instance() or QApplication([])
    previous = app.quitOnLastWindowClosed()
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setattr(QSystemTrayIcon, "isSystemTrayAvailable", lambda: False)
    window = MainWindow()
    try:
        window.enable_system_integration()
        window.start_background()
        assert window.background_indicator.isVisible()
        window.background_indicator.quit_button.click()
        app.processEvents()
        assert not window.isVisible()
        assert not window.background_indicator.isVisible()
        assert not window.timer.isActive()
    finally:
        window.system_integration = False
        window.close()
        if window.background_indicator:
            window.background_indicator.deleteLater()
        app.setQuitOnLastWindowClosed(previous)


def test_autostart_without_graphical_environment(monkeypatch, capsys):
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    assert main(["--autostart"]) == 1
    assert "화면 환경" in capsys.readouterr().err
