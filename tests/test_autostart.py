import subprocess
from pathlib import Path
import shutil

import pytest

from PyQt6.QtWidgets import QApplication, QDialog, QMessageBox, QSystemTrayIcon

from capture_app import autostart
from capture_app.main import main
from capture_app.preferences import SettingsDialog
from capture_app.settings import Settings, load_settings, save_settings
from capture_app.window import MainWindow


def test_autostart_service_changes_only_future_start(monkeypatch):
    state = False
    calls = []

    def systemctl(*args):
        nonlocal state
        calls.append(args)
        if args[0] == "is-enabled":
            return subprocess.CompletedProcess(args, 0 if state else 1,
                                               "enabled\n" if state else "disabled\n", "")
        state = args[0] == "enable"
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(autostart, "_supported", lambda: True)
    monkeypatch.setattr(autostart, "_systemctl", systemctl)
    assert autostart.autostart_status() is False
    autostart.set_autostart(True)
    assert autostart.autostart_status() is True
    autostart.set_autostart(False)
    assert autostart.autostart_status() is False
    assert ("enable", "--no-reload", autostart.SERVICE) in calls
    assert ("disable", "--no-reload", autostart.SERVICE) in calls
    assert all("--now" not in call for call in calls)


def test_user_unit_registration_without_starting_process(monkeypatch, tmp_path):
    if shutil.which("systemctl") is None:
        pytest.skip("systemctl이 없습니다.")
    config = tmp_path / "config"
    units = config / "systemd/user"
    units.mkdir(parents=True)
    unit = units / autostart.SERVICE
    shutil.copyfile(Path(__file__).resolve().parents[1] / "packaging" / autostart.SERVICE, unit)
    runtime = tmp_path / "runtime"
    runtime.mkdir(mode=0o700)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(config))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(runtime))
    monkeypatch.delenv("DBUS_SESSION_BUS_ADDRESS", raising=False)
    monkeypatch.setattr(autostart, "_supported", lambda: True)
    target = units / "default.target.wants" / autostart.SERVICE
    assert autostart.autostart_status() is False
    autostart.set_autostart(True)
    assert target.is_symlink()
    assert target.resolve() == unit
    autostart.set_autostart(False)
    assert not target.is_symlink()
    assert autostart.autostart_status() is False


def test_source_run_cannot_change_installed_service(monkeypatch):
    monkeypatch.delattr(autostart.sys, "frozen", raising=False)
    monkeypatch.setattr(autostart, "is_chromeos_linux", lambda: True)
    assert autostart.autostart_status() is None
    with pytest.raises(OSError):
        autostart.set_autostart(True)


def test_systemctl_error_reported(monkeypatch):
    monkeypatch.setattr(autostart, "_supported", lambda: True)
    monkeypatch.setattr(autostart, "_systemctl", lambda *args: subprocess.CompletedProcess(args, 1, "", "failed"))
    with pytest.raises(OSError):
        autostart.set_autostart(True)


def test_frozen_systemctl_uses_original_system_library_path(monkeypatch):
    monkeypatch.setattr(autostart.sys, "frozen", True, raising=False)
    monkeypatch.setenv("LD_LIBRARY_PATH", "/opt/chromeos-capture/_internal")
    monkeypatch.setenv("LD_LIBRARY_PATH_ORIG", "/usr/local/lib")
    monkeypatch.setattr(autostart.shutil, "which", lambda _name: "/usr/bin/systemctl")

    def run(args, **kwargs):
        assert args == ["/usr/bin/systemctl", "--user", "is-enabled", autostart.SERVICE]
        assert kwargs["env"]["LD_LIBRARY_PATH"] == "/usr/local/lib"
        assert "LD_LIBRARY_PATH_ORIG" not in kwargs["env"]
        return subprocess.CompletedProcess(args, 0, "enabled\n", "")

    monkeypatch.setattr(autostart.subprocess, "run", run)
    assert autostart._systemctl("is-enabled", autostart.SERVICE).returncode == 0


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
