"""프로그램 실행 진입점."""

import sys

from capture_app.platform import configure_platform


def main() -> int:
    configure_platform()
    from PyQt6.QtWidgets import QApplication
    from capture_app.window import MainWindow

    app = QApplication(sys.argv)
    app.setApplicationName("ChromeOS Capture")
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
