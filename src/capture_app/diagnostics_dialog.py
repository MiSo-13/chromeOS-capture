"""실기기 환경 및 클립보드 샘플을 직접 확인하는 진단 창."""

from PyQt6.QtGui import QColor, QImage, QPainter
from PyQt6.QtWidgets import (
    QApplication, QDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
    QPlainTextEdit, QPushButton, QVBoxLayout,
)

from capture_app.diagnostics import diagnostic_report
from capture_app.eventlog import event


def sample_image() -> QImage:
    # 사용자 캡처가 아닌 고정된 색상 패턴만 사용합니다.
    image = QImage(160, 96, QImage.Format.Format_RGB32)
    image.fill(QColor("#ffffff"))
    painter = QPainter(image)
    try:
        for index, color in enumerate(("#e53935", "#43a047", "#1e88e5")):
            painter.fillRect(index * 48 + 8, 8, 40, 80, QColor(color))
    finally:
        painter.end()
    return image


def matches_sample(image: QImage) -> bool:
    expected = sample_image()
    if image.size() != expected.size():
        return False
    # 이미지 포맷이나 메타데이터가 바뀌어도 실제 픽셀만 비교합니다.
    return image.convertToFormat(QImage.Format.Format_RGB32) == expected


class DiagnosticsDialog(QDialog):
    def __init__(self, settings, watch_state, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.watch_state = watch_state
        self.clipboard_state = "미검사"
        self.setWindowTitle("실행 환경 진단")
        self.resize(700, 620)
        layout = QVBoxLayout(self)
        note = QLabel("진단 보고서는 로컬에서 생성하며 개인 경로, 캡처 내용, 한글 입력 내용은 포함하지 않습니다.")
        note.setWordWrap(True)
        layout.addWidget(note)
        self.report = QPlainTextEdit()
        self.report.setReadOnly(True)
        layout.addWidget(self.report, 1)
        guidance = QLabel("클립보드 검증: 샘플 복사 후 ChromeOS 앱에 붙여넣고, 그 샘플을 다시 복사한 뒤 샘플 확인을 누르세요. 앱 내부 검사 통과만으로 ChromeOS 연동을 보장하지 않습니다.")
        guidance.setWordWrap(True)
        layout.addWidget(guidance)
        self.input_test = QLineEdit()
        self.input_test.setPlaceholderText("한글 조합 직접 확인 (기록되지 않음)")
        layout.addWidget(self.input_test)
        buttons = QHBoxLayout()
        for title, callback in (("새로고침", self.refresh), ("샘플 복사", self.copy_sample),
                                ("샘플 확인", self.verify_sample), ("보고서 복사", self.copy_report),
                                ("닫기", self.reject)):
            button = QPushButton(title)
            button.clicked.connect(callback)
            buttons.addWidget(button)
        layout.addLayout(buttons)
        self.refresh()

    def refresh(self):
        self.report.setPlainText(diagnostic_report(self.settings, self.watch_state,
                                                  self.clipboard_state))

    def confirm_clipboard(self) -> bool:
        return QMessageBox.question(
            self, "클립보드 변경", "현재 클립보드 내용을 덮어씁니다. 계속할까요?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        ) == QMessageBox.StandardButton.Yes

    def copy_sample(self):
        if not self.confirm_clipboard():
            return
        QApplication.clipboard().setImage(sample_image())
        self.clipboard_state = "샘플 복사 요청 완료 (확인 필요)"
        event("diagnostics.sample_copied")
        self.refresh()

    def verify_sample(self):
        # 사용자가 직접 확인을 눌렀을 때만 클립보드 이미지를 읽습니다.
        try:
            matched = matches_sample(QApplication.clipboard().image())
        except MemoryError:
            matched = False
        self.clipboard_state = "샘플 픽셀 일치" if matched else "샘플 불일치 또는 이미지 없음"
        event("diagnostics.sample_matched" if matched else "diagnostics.sample_mismatch")
        self.refresh()

    def copy_report(self):
        if self.confirm_clipboard():
            QApplication.clipboard().setText(self.report.toPlainText())
