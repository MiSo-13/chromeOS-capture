"""캡처와 저장 및 화면 설정을 한 곳에서 변경합니다."""

from dataclasses import replace
from pathlib import Path

from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
    QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QVBoxLayout, QWidget,
)

from capture_app.settings import Settings


class SettingsDialog(QDialog):
    def __init__(self, settings: Settings, parent=None):
        super().__init__(parent)
        self.original = settings
        self.result_settings = settings
        self.setWindowTitle("설정")
        self.resize(580, 300)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.watch = QLineEdit(settings.watch_directory)
        self.watch.setToolTip("ChromeOS 기본 캡처의 저장 폴더와 같은 위치")
        self.watch.setPlaceholderText("ChromeOS 캡처 저장 폴더")
        self.save = QLineEdit(settings.save_directory)
        self.save.setToolTip("Ctrl+S로 이미지를 저장할 위치")
        self.save.setPlaceholderText("첫 저장 시 선택")
        form.addRow("캡처 전용 폴더", self._folder_row(self.watch))
        watch_hint = QLabel("ChromeOS 캡처 저장 폴더와 같은 곳을 선택하세요.")
        watch_hint.setWordWrap(True)
        form.addRow("", watch_hint)
        form.addRow("기본 저장 폴더", self._folder_row(self.save))
        self.theme = QComboBox()
        for label, value in (("시스템 기본", "system"), ("라이트", "light"), ("다크", "dark")):
            self.theme.addItem(label, value)
        self.theme.setCurrentIndex(self.theme.findData(settings.theme))
        form.addRow("화면 테마", self.theme)
        self.auto_copy = QCheckBox("새 캡처를 클립보드에 복사")
        self.auto_copy.setChecked(settings.auto_copy)
        self.auto_save = QCheckBox("캡처 원본 자동 저장")
        self.auto_save.setToolTip("편집 전 이미지를 기본 저장 폴더에 PNG로 저장합니다.")
        self.auto_save.setChecked(settings.auto_save)
        self.cleanup = QCheckBox("가져온 캡처 원본 삭제")
        self.cleanup.setToolTip("캡처 전용 폴더에서 가져온 원본 파일을 삭제합니다.")
        self.cleanup.setChecked(settings.cleanup_imported)
        form.addRow("캡처 동작", self.auto_copy)
        form.addRow("", self.auto_save)
        form.addRow("", self.cleanup)
        self.keep_running = QCheckBox("창을 닫아도 캡처 감지")
        self.keep_running.setToolTip("트레이 또는 작은 실행 창의 종료 버튼, Ctrl+Q로 완전히 종료합니다.")
        self.keep_running.setChecked(settings.keep_running)
        form.addRow("실행 동작", self.keep_running)
        layout.addLayout(form)
        note = QLabel("자동 저장은 편집 전 원본만 저장합니다. 편집한 이미지는 Ctrl+S로 저장하세요.")
        note.setWordWrap(True)
        layout.addWidget(note)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _folder_row(self, field):
        field.setReadOnly(True)
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(field, 1)
        browse = QPushButton("선택")
        browse.clicked.connect(lambda: self._browse(field))
        clear = QPushButton("초기화")
        clear.clicked.connect(field.clear)
        layout.addWidget(browse)
        layout.addWidget(clear)
        return row

    def _browse(self, field):
        shared = Path("/mnt/chromeos/MyFiles")
        default = shared if field is self.watch and shared.is_dir() else Path.home()
        path = QFileDialog.getExistingDirectory(self, "폴더 선택", field.text() or str(default))
        if path:
            field.setText(str(Path(path).resolve()))

    def accept(self):
        watch, save = self.watch.text(), self.save.text()
        # 연결이 끊긴 기존 폴더를 유지하더라도 다른 환경 설정은 변경할 수 있습니다.
        if watch and watch != self.original.watch_directory and not Path(watch).is_dir():
            QMessageBox.warning(self, "설정 확인", "캡처 폴더에 접근할 수 없습니다. Linux 공유 상태를 확인하세요.")
            return
        if watch and save and Path(watch).resolve() == Path(save).resolve():
            QMessageBox.warning(self, "설정 확인", "캡처 폴더와 저장 폴더를 분리하세요.")
            return
        if self.auto_save.isChecked() and (not save or not Path(save).is_dir()):
            QMessageBox.warning(self, "설정 확인", "자동 저장에 사용할 폴더를 선택하세요.")
            return
        cleanup = self.cleanup.isChecked()
        if cleanup and not watch:
            QMessageBox.warning(self, "설정 확인", "먼저 캡처 전용 폴더를 선택하세요.")
            return
        if cleanup and not (self.auto_copy.isChecked() or self.auto_save.isChecked()):
            QMessageBox.warning(self, "설정 확인", "원본 삭제를 사용하려면 자동 복사 또는 자동 저장을 켜세요.")
            return
        if cleanup and (not self.original.cleanup_imported or watch != self.original.watch_directory):
            if QMessageBox.question(self, "원본 삭제 확인",
                    "캡처 전용 폴더에서 새로 가져온 PNG 원본을 삭제합니다. 다른 파일이 없는 전용 폴더인지 확인하세요.",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                return
        self.result_settings = replace(
            self.original, watch_directory=watch, save_directory=save,
            cleanup_imported=cleanup, theme=self.theme.currentData(),
            auto_copy=self.auto_copy.isChecked(), auto_save=self.auto_save.isChecked(),
            keep_running=self.keep_running.isChecked(),
        )
        super().accept()
