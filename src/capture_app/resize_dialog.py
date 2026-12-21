"""이미지의 최종 가로·세로 크기를 입력합니다."""

from PyQt6.QtCore import QSignalBlocker, QSize
from PyQt6.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QSpinBox, QVBoxLayout,
)

from capture_app.geometry import MAX_RESIZE_DIMENSION, MAX_RESIZE_PIXELS


class ResizeDialog(QDialog):
    def __init__(self, source_size: QSize, parent=None):
        super().__init__(parent)
        self.setWindowTitle("크기 조절")
        self.ratio = source_size.width() / source_size.height()
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"현재 크기: {source_size.width()} × {source_size.height()} px"))
        form = QFormLayout()
        self.width_input = self._spin(source_size.width())
        self.height_input = self._spin(source_size.height())
        form.addRow("가로", self.width_input)
        form.addRow("세로", self.height_input)
        layout.addLayout(form)
        self.keep_ratio = QCheckBox("비율 유지")
        self.keep_ratio.setChecked(True)
        layout.addWidget(self.keep_ratio)
        self.error = QLabel()
        self.error.setWordWrap(True)
        layout.addWidget(self.error)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setText("적용")
        self.buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("취소")
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        self.width_input.valueChanged.connect(self._width_changed)
        self.height_input.valueChanged.connect(self._height_changed)
        self.keep_ratio.toggled.connect(lambda checked: self._width_changed(self.width_input.value()) if checked else None)
        self._width_changed(self.width_input.value())

    @staticmethod
    def _spin(value):
        spin = QSpinBox()
        spin.setRange(1, MAX_RESIZE_DIMENSION)
        spin.setValue(value)
        spin.setSuffix(" px")
        spin.setKeyboardTracking(False)
        return spin

    def _width_changed(self, width):
        if self.keep_ratio.isChecked():
            with QSignalBlocker(self.width_input), QSignalBlocker(self.height_input):
                width = min(width, max(1, round(MAX_RESIZE_DIMENSION * self.ratio)))
                self.width_input.setValue(width)
                self.height_input.setValue(max(1, round(width / self.ratio)))
        self._validate()

    def _height_changed(self, height):
        if self.keep_ratio.isChecked():
            with QSignalBlocker(self.width_input), QSignalBlocker(self.height_input):
                height = min(height, max(1, round(MAX_RESIZE_DIMENSION / self.ratio)))
                self.height_input.setValue(height)
                self.width_input.setValue(max(1, round(height * self.ratio)))
        self._validate()

    def _validate(self):
        valid = self.width_input.value() * self.height_input.value() <= MAX_RESIZE_PIXELS
        self.error.setText("" if valid else "이미지 크기가 너무 큽니다.")
        self.error.setVisible(not valid)
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(valid)

    def target_size(self) -> QSize:
        return QSize(self.width_input.value(), self.height_input.value())
