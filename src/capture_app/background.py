"""트레이가 보이지 않는 환경에서 사용하는 백그라운드 조작 창."""

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget


class BackgroundIndicator(QWidget):
    open_requested = pyqtSignal()
    quit_requested = pyqtSignal()

    def __init__(self, icon):
        # 부모 없는 작은 창으로 만들어 편집기를 최소화해도 함께 숨겨지지 않게 합니다.
        super().__init__(flags=Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("ChromeOS Capture")
        self.setWindowIcon(icon)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)
        status_row = QHBoxLayout()
        icon_label = QLabel()
        icon_label.setPixmap(icon.pixmap(20, 20))
        status_row.addWidget(icon_label)
        self.status_label = QLabel("백그라운드 실행 중")
        self.status_label.setWordWrap(True)
        self.status_label.setMinimumWidth(128)
        self.status_label.setMaximumWidth(208)
        status_row.addWidget(self.status_label, 1)
        layout.addLayout(status_row)
        buttons = QHBoxLayout()
        self.open_button = QPushButton("열기")
        self.quit_button = QPushButton("종료")
        self.open_button.clicked.connect(self.open_requested)
        self.quit_button.clicked.connect(self.quit_requested)
        buttons.addWidget(self.open_button)
        buttons.addWidget(self.quit_button)
        layout.addLayout(buttons)

    def set_status(self, status):
        self.status_label.setText(f"실행 중 · {status}")

    def show_at_edge(self, screen):
        if self.isVisible():
            return
        self.adjustSize()
        if screen is not None:
            area = screen.availableGeometry()
            self.move(max(area.left(), area.right() - self.width() - 24),
                      max(area.top(), area.bottom() - self.height() - 48))
        self.show()

    def closeEvent(self, event):
        event.ignore()
        self.quit_requested.emit()
