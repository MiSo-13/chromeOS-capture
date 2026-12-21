"""캡처와 저장 및 화면 설정을 한 곳에서 변경합니다."""

from dataclasses import replace
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
    QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QSpinBox, QTabWidget, QVBoxLayout, QWidget,
)

from capture_app.export_options import DEFAULT_FILENAME_PATTERN, FORMATS, filename_stem
from capture_app.settings import Settings


class SettingsDialog(QDialog):
    def __init__(self, settings: Settings, parent=None):
        super().__init__(parent)
        self.original = settings
        self.result_settings = settings
        self.setWindowTitle("설정")
        self.resize(600, 390)
        layout = QVBoxLayout(self)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)
        general = QWidget()
        general_layout = QVBoxLayout(general)
        form = QFormLayout()
        self.watch = QLineEdit(settings.watch_directory)
        self.watch.setToolTip("ChromeOS 기본 캡처의 저장 폴더와 같은 위치")
        self.watch.setPlaceholderText("ChromeOS 캡처 저장 폴더")
        form.addRow("캡처 전용 폴더", self._folder_row(self.watch))
        watch_hint = QLabel("ChromeOS 캡처 저장 폴더와 같은 곳을 선택하세요.")
        watch_hint.setWordWrap(True)
        form.addRow("", watch_hint)
        self.theme = QComboBox()
        for label, value in (("시스템 기본", "system"), ("라이트", "light"), ("다크", "dark")):
            self.theme.addItem(label, value)
        self.theme.setCurrentIndex(self.theme.findData(settings.theme))
        form.addRow("화면 테마", self.theme)
        self.auto_copy = QCheckBox("새 캡처를 클립보드에 복사")
        self.auto_copy.setChecked(settings.auto_copy)
        self.cleanup = QCheckBox("가져온 캡처 원본 삭제")
        self.cleanup.setToolTip("캡처 전용 폴더에서 가져온 원본 파일을 삭제합니다.")
        self.cleanup.setChecked(settings.cleanup_imported)
        form.addRow("캡처 동작", self.auto_copy)
        form.addRow("", self.cleanup)
        self.keep_running = QCheckBox("창을 닫아도 캡처 감지")
        self.keep_running.setToolTip("트레이 또는 작은 실행 창의 종료 버튼, Ctrl+Q로 완전히 종료합니다.")
        self.keep_running.setChecked(settings.keep_running)
        form.addRow("실행 동작", self.keep_running)
        general_layout.addLayout(form)
        general_layout.addStretch()
        self.tabs.addTab(general, "일반")

        save_page = QWidget()
        save_layout = QVBoxLayout(save_page)
        save_form = QFormLayout()
        self.save = QLineEdit(settings.save_directory)
        self.save.setToolTip("Ctrl+S 및 자동 저장 위치")
        self.save.setPlaceholderText("첫 저장 시 선택")
        save_form.addRow("기본 저장 폴더", self._folder_row(self.save))
        self.save_format = QComboBox()
        for key, spec in FORMATS.items():
            self.save_format.addItem(spec.label, key)
        self.save_format.setCurrentIndex(max(0, self.save_format.findData(settings.save_format)))
        self.save_format.setToolTip("Ctrl+S와 자동 저장에 사용할 형식")
        save_form.addRow("기본 저장 형식", self.save_format)
        self.jpg_quality = self._quality_spin(settings.jpg_quality)
        self.webp_quality = self._quality_spin(settings.webp_quality)
        self.jpg_quality.setToolTip("JPG 저장 품질 · 투명 영역은 흰색으로 저장됩니다.")
        self.webp_quality.setToolTip("WebP 저장 품질")
        save_form.addRow("JPG 품질", self.jpg_quality)
        save_form.addRow("WebP 품질", self.webp_quality)

        self.filename_pattern = QLineEdit(settings.filename_pattern)
        self.filename_pattern.setPlaceholderText(DEFAULT_FILENAME_PATTERN)
        self.filename_pattern.setToolTip(
            "사용 가능: {date}, {time}, {year}, {month}, {day}, {hour}, {minute}, {second}"
        )
        reset = QPushButton("초기화")
        reset.clicked.connect(lambda: self.filename_pattern.setText(DEFAULT_FILENAME_PATTERN))
        pattern_row = QWidget()
        pattern_layout = QHBoxLayout(pattern_row)
        pattern_layout.setContentsMargins(0, 0, 0, 0)
        pattern_layout.addWidget(self.filename_pattern, 1)
        pattern_layout.addWidget(reset)
        save_form.addRow("자동 파일명", pattern_row)
        hint = QLabel("{date}: 날짜(YYYYMMDD), {time}: 시간(HHMMSS)\n확장자는 자동으로 붙습니다.")
        hint.setTextFormat(Qt.TextFormat.PlainText)
        hint.setWordWrap(True)
        save_form.addRow("", hint)
        self.filename_preview = QLabel()
        self.filename_preview.setTextFormat(Qt.TextFormat.PlainText)
        self.filename_preview.setWordWrap(True)
        save_form.addRow("예시", self.filename_preview)
        self.auto_save = QCheckBox("새 캡처 자동 저장")
        self.auto_save.setToolTip("편집 전 이미지를 기본 저장 형식으로 저장합니다.")
        self.auto_save.setChecked(settings.auto_save)
        save_form.addRow("", self.auto_save)
        save_layout.addLayout(save_form)
        self.cleanup_warning = QLabel("JPG/WebP 자동 저장 후 원본 PNG가 삭제됩니다.")
        self.cleanup_warning.setWordWrap(True)
        save_layout.addWidget(self.cleanup_warning)
        save_layout.addStretch()
        self.tabs.addTab(save_page, "저장")
        self.filename_pattern.textChanged.connect(self._update_export_preview)
        self.save_format.currentIndexChanged.connect(self._update_export_preview)
        self.cleanup.toggled.connect(self._update_export_preview)
        self.auto_save.toggled.connect(self._update_export_preview)
        self._update_export_preview()

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("확인")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("취소")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    @staticmethod
    def _quality_spin(value):
        spin = QSpinBox()
        spin.setRange(1, 100)
        spin.setValue(value)
        spin.setSuffix("%")
        return spin

    def _update_export_preview(self):
        image_format = self.save_format.currentData()
        try:
            example = filename_stem(self.filename_pattern.text()) + FORMATS[image_format].extension
        except ValueError as exc:
            example = str(exc)
        self.filename_preview.setText(example)
        self.cleanup_warning.setVisible(self.cleanup.isChecked() and self.auto_save.isChecked()
                                        and image_format != "png")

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
        image_format = self.save_format.currentData()
        pattern = self.filename_pattern.text()
        try:
            filename_stem(pattern)
        except ValueError as exc:
            self.tabs.setCurrentIndex(1)
            self.filename_pattern.setFocus()
            QMessageBox.warning(self, "파일명 확인", str(exc))
            return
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
        lossy_cleanup = cleanup and self.auto_save.isChecked() and image_format != "png"
        new_lossy_cleanup = lossy_cleanup and (not self.original.auto_save or image_format != self.original.save_format)
        if cleanup and (not self.original.cleanup_imported or watch != self.original.watch_directory or new_lossy_cleanup):
            message = "캡처 전용 폴더에서 새로 가져온 PNG 원본을 삭제합니다."
            if lossy_cleanup:
                message += "\nJPG/WebP는 저장 시 화질이 달라질 수 있습니다."
            message += "\n다른 파일이 없는 전용 폴더인지 확인하세요."
            if QMessageBox.question(self, "원본 삭제 확인", message,
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                return
        self.result_settings = replace(
            self.original, watch_directory=watch, save_directory=save,
            cleanup_imported=cleanup, theme=self.theme.currentData(),
            auto_copy=self.auto_copy.isChecked(), auto_save=self.auto_save.isChecked(),
            keep_running=self.keep_running.isChecked(), save_format=image_format,
            jpg_quality=self.jpg_quality.value(), webp_quality=self.webp_quality.value(),
            filename_pattern=pattern,
        )
        super().accept()
