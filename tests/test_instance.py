from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from capture_app.instance import SingleInstance


def test_single_instance_activation_and_lock_recovery(tmp_path):
    app = QApplication.instance() or QApplication([])
    directory = tmp_path / "runtime"
    primary = SingleInstance(directory)
    secondary = SingleInstance(directory)
    activations = []
    primary.activated.connect(lambda: activations.append(True))
    try:
        assert primary.start()
        assert not secondary.start()
        assert secondary.notify_existing()
        for _ in range(10):
            app.processEvents()
            if activations:
                break
            QTest.qWait(10)
        assert activations == [True]
        primary.close()
        assert secondary.start()
    finally:
        primary.close()
        secondary.close()
