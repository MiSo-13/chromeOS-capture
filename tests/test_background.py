import os
import select
import signal
import subprocess
import sys

import pytest

from PyQt6.QtWidgets import QApplication, QSystemTrayIcon

from capture_app.window import MainWindow


def test_background_indicator_opens_and_quits(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    previous = app.quitOnLastWindowClosed()
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setattr(QSystemTrayIcon, "isSystemTrayAvailable", lambda: False)
    window = MainWindow()
    try:
        window.settings.keep_running = True
        window.enable_system_integration()
        window.show()
        assert not window.close()
        app.processEvents()
        indicator = window.background_indicator
        assert window.isMinimized()
        assert indicator.isVisible()
        indicator.open_button.click()
        app.processEvents()
        assert not window.isMinimized()
        assert not indicator.isVisible()
        window.showMinimized()
        app.processEvents()
        assert indicator.isVisible()
        indicator.quit_button.click()
        app.processEvents()
        assert not window.isVisible()
        assert not indicator.isVisible()
        assert not window.timer.isActive()
    finally:
        window.system_integration = False
        window.close()
        if window.background_indicator is not None:
            window.background_indicator.deleteLater()
        app.setQuitOnLastWindowClosed(previous)


def test_no_background_override_does_not_change_settings(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    previous = app.quitOnLastWindowClosed()
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    window = MainWindow()
    try:
        window.settings.keep_running = True
        window.enable_system_integration(allow_background=False)
        window.show()
        assert window.close()
        assert not window.isVisible()
        assert window.background_indicator is None
        assert window.settings.keep_running
    finally:
        window.system_integration = False
        window.close()
        app.setQuitOnLastWindowClosed(previous)


@pytest.mark.parametrize("sig", [signal.SIGINT, signal.SIGTERM])
def test_external_stop_while_background_and_dirty(tmp_path, sig):
    # 실제 프로세스에 종료 신호를 전송합니다. 캡처 폴더 없이도 종료되어야 합니다.
    code = """
from PyQt6.QtCore import QPointF
from PyQt6.QtGui import QColor, QImage
from PyQt6.QtWidgets import QApplication
from capture_app.editor import Annotation
from capture_app.shutdown import SignalShutdown
from capture_app.window import MainWindow
app = QApplication([])
window = MainWindow()
window.settings.keep_running = True
window.enable_system_integration()
image = QImage(20, 20, QImage.Format.Format_RGB32)
image.fill(QColor('white'))
window._load(image)
window.canvas._append(Annotation('line', (QPointF(1, 1), QPointF(10, 10)), '#ff0000', 2))
window.show()
window.close()
assert window.dirty and not window.timer.isActive()
with SignalShutdown(window.shutdown_from_signal):
    print('READY', flush=True)
    code = app.exec()
assert not window.timer.isActive()
assert not window.background_indicator or not window.background_indicator.isVisible()
raise SystemExit(code)
"""
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", XDG_CONFIG_HOME=str(tmp_path / "config"))
    child = subprocess.Popen([sys.executable, "-c", code], env=env,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert select.select([child.stdout], [], [], 10)[0], "프로세스 시작 시간 초과"
        assert child.stdout.readline().strip() == "READY"
        child.send_signal(sig)
        _, err = child.communicate(timeout=10)
        assert child.returncode == 128 + sig
        assert "Traceback" not in err
        assert "KeyboardInterrupt" not in err
    finally:
        if child.poll() is None:
            child.kill()
            child.communicate()
