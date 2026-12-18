from PyQt6.QtCore import QCoreApplication

from capture_app.instance import SingleInstance


def test_single_instance_activation_and_lock_recovery(tmp_path):
    app = QCoreApplication.instance() or QCoreApplication([])
    directory = tmp_path / "runtime"
    primary = SingleInstance(directory)
    secondary = SingleInstance(directory)
    activations = []
    primary.activated.connect(lambda: activations.append(True))
    try:
        assert primary.start()
        assert not secondary.start()
        assert secondary.notify_existing()
        for _ in range(5):
            app.processEvents()
        assert activations == [True]
        primary.close()
        assert secondary.start()
    finally:
        primary.close()
        secondary.close()
