"""캡처 가져오기, 편집, 복사 및 명시적 저장을 연결합니다."""

from pathlib import Path

from PyQt6.QtCore import QTimer
from PyQt6.QtGui import QAction, QActionGroup, QColor, QImage, QKeySequence
from PyQt6.QtWidgets import (
    QApplication, QColorDialog, QFileDialog, QLabel, QMainWindow,
    QMessageBox, QSpinBox, QToolBar,
)

from capture_app.capture import CaptureWatcher, signature
from capture_app.editor import Canvas
from capture_app.settings import load_settings, save_settings
from capture_app.storage import export_png, next_filename


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = load_settings()
        self.watcher = None
        self.dirty = False
        self.saved_annotations = []
        self.canvas = Canvas()
        self.canvas.changed.connect(self._changed)
        self.setCentralWidget(self.canvas)
        self.setWindowTitle("ChromeOS Capture")
        self.resize(1000, 680)
        self._build_toolbar()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(500)
        self._start_watcher()
        self.statusBar().showMessage("ChromeOS 캡처: Ctrl + Shift + 창 표시 키 / 이미지 붙여넣기: Ctrl+V")

    def _action(self, toolbar, text, callback, shortcut=None):
        action = QAction(text, self)
        action.triggered.connect(callback)
        if shortcut:
            action.setShortcut(QKeySequence(shortcut))
        toolbar.addAction(action)
        return action

    def _build_toolbar(self):
        toolbar = QToolBar("파일", self)
        toolbar.setMovable(False)
        self.addToolBar(toolbar)
        self._action(toolbar, "캡처 안내", self.capture_help, "Ctrl+N")
        self._action(toolbar, "다음 캡처", self.next_capture)
        self._action(toolbar, "열기", self.open_image, "Ctrl+O")
        self._action(toolbar, "붙여넣기", self.paste_image, "Ctrl+V")
        self._action(toolbar, "복사", self.copy_image, "Ctrl+C")
        self._action(toolbar, "저장", self.save_image, "Ctrl+S")
        self._action(toolbar, "다른 이름으로", self.save_as, "Ctrl+Shift+S")
        self._action(toolbar, "캡처 폴더", self.choose_watch_directory)
        self._action(toolbar, "저장 폴더", self.choose_save_directory)
        self.cleanup_action = self._action(toolbar, "임시 파일 정리", self.toggle_cleanup)
        self.cleanup_action.setCheckable(True)
        self.cleanup_action.setChecked(self.settings.cleanup_imported)

        self.addToolBarBreak()
        tools = QToolBar("편집", self)
        tools.setMovable(False)
        self.addToolBar(tools)
        group = QActionGroup(self)
        group.setExclusive(True)
        for name, key in (("펜", "pen"), ("형광펜", "highlighter"), ("사각형", "rectangle"),
                          ("타원", "ellipse"), ("직선", "line"), ("화살표", "arrow"), ("텍스트", "text")):
            action = self._action(tools, name, lambda checked, k=key: setattr(self.canvas, "tool", k))
            action.setCheckable(True)
            group.addAction(action)
            action.setChecked(key == self.canvas.tool)
        self._action(tools, "색상", self.choose_color)
        tools.addWidget(QLabel(" 굵기 "))
        width = QSpinBox()
        width.setRange(1, 40)
        width.setValue(self.canvas.stroke_width)
        width.valueChanged.connect(lambda v: setattr(self.canvas, "stroke_width", v))
        tools.addWidget(width)
        tools.addWidget(QLabel(" 글자 "))
        font = QSpinBox()
        font.setRange(8, 100)
        font.setValue(self.canvas.font_size)
        font.valueChanged.connect(lambda v: setattr(self.canvas, "font_size", v))
        tools.addWidget(font)
        self._action(tools, "실행 취소", self.canvas.undo, "Ctrl+Z")
        self._action(tools, "다시 실행", self.canvas.redo, "Ctrl+Y")
        self._action(tools, "화면 맞춤", self.canvas.fit_image)

    def _changed(self):
        self.dirty = self.canvas.annotations != self.saved_annotations
        self.setWindowTitle("ChromeOS Capture" + (" *" if self.dirty else ""))

    def _persist(self):
        try:
            save_settings(self.settings)
        except OSError as exc:
            QMessageBox.warning(self, "설정 저장 실패", str(exc))

    def _start_watcher(self):
        self.watcher = None
        if not self.settings.watch_directory:
            return
        try:
            self.watcher = CaptureWatcher(Path(self.settings.watch_directory))
        except OSError as exc:
            self.statusBar().showMessage(f"캡처 폴더 접근 실패: {exc}")

    def capture_help(self):
        QMessageBox.information(self, "새 캡처",
            "ChromeOS에서 Ctrl+Shift+창 표시 키를 누른 후 영역을 선택하세요.\n"
            "캡처 폴더를 연결하면 새 PNG를 자동으로 가져옵니다.\n"
            "연결하지 않은 경우 Ctrl+V로 이미지 붙여넣기를 이용하세요.")

    def choose_watch_directory(self):
        directory = QFileDialog.getExistingDirectory(self, "캡처 전용 공유 폴더",
                                                     self.settings.watch_directory or str(Path.home()))
        if not directory:
            return
        path = Path(directory).resolve()
        if self.settings.save_directory and path == Path(self.settings.save_directory).resolve():
            QMessageBox.warning(self, "폴더 분리 필요", "캡처 폴더와 저장 폴더는 분리해 주세요.")
            return
        self.settings.watch_directory = str(path)
        # 폴더를 바꾸면 기존 삭제 권한을 승계하지 않습니다.
        self.settings.cleanup_imported = False
        self.cleanup_action.setChecked(False)
        self._persist()
        self._start_watcher()

    def toggle_cleanup(self, checked):
        if checked:
            if not self.settings.watch_directory or QMessageBox.question(
                self, "임시 파일 정리",
                "캡처 전용 폴더의 새 PNG를 가져온 후 원본 파일을 삭제합니다.\n"
                "이 폴더에는 캡처 이미지 외 파일을 저장하지 마세요. 활성화할까요?"
            ) != QMessageBox.StandardButton.Yes:
                self.cleanup_action.setChecked(False)
                return
        self.settings.cleanup_imported = checked
        self._persist()

    def choose_save_directory(self):
        directory = QFileDialog.getExistingDirectory(self, "기본 저장 폴더",
                                                     self.settings.save_directory or str(Path.home()))
        if not directory:
            return False
        if self._in_watch_directory(Path(directory)):
            QMessageBox.warning(self, "폴더 분리 필요", "캡처 폴더 밖의 경로를 선택하세요.")
            return False
        self.settings.save_directory = directory
        self._persist()
        return True

    def _in_watch_directory(self, path):
        if not self.settings.watch_directory:
            return False
        return path.resolve() == Path(self.settings.watch_directory).resolve()

    def _confirm_replace(self):
        if not self.dirty:
            return True
        return QMessageBox.question(self, "편집 내용 확인", "저장하지 않은 편집 내용을 버릴까요?") == QMessageBox.StandardButton.Yes

    def _load(self, image):
        if image.isNull():
            return False
        self.saved_annotations = []
        self.canvas.set_image(image)
        self.statusBar().showMessage(f"{image.width()} × {image.height()} px")
        return True

    def open_image(self):
        if not self._confirm_replace():
            return
        filename, _ = QFileDialog.getOpenFileName(self, "이미지 열기", "", "이미지 (*.png *.jpg *.jpeg *.webp *.bmp)")
        if filename and not self._load(QImage(filename)):
            QMessageBox.warning(self, "열기 실패", "이미지를 읽을 수 없습니다.")

    def paste_image(self):
        if self._confirm_replace() and not self._load(QApplication.clipboard().image()):
            QMessageBox.information(self, "붙여넣기", "클립보드에 이미지가 없습니다.")

    def copy_image(self):
        if self.canvas.source.isNull():
            return
        QApplication.clipboard().setImage(self.canvas.result())
        self.statusBar().showMessage("편집된 이미지를 클립보드에 복사했습니다.", 4000)

    def next_capture(self):
        self.poll(manual=True)

    def poll(self, manual=False):
        if self.watcher is None or QApplication.activeModalWidget() is not None:
            if manual and self.watcher is None:
                self.statusBar().showMessage("먼저 캡처 폴더를 지정하세요.", 3000)
            return
        try:
            ready = self.watcher.ready()
            if not ready:
                if manual:
                    self.statusBar().showMessage("가져올 새 캡처가 없습니다.", 3000)
                return
            if self.dirty and not manual:
                self.statusBar().showMessage("새 캡처 대기 중: 저장하거나 다음 캡처 버튼을 선택하세요.")
                return
            if manual and not self._confirm_replace():
                return
            path, value = ready[0]
            image = QImage(str(path))
            if image.isNull() or signature(path) != value:
                return
            if self._load(image):
                self.watcher.acknowledge(path, value)
                self.copy_image()
                self.showNormal()
                self.raise_()
                self.activateWindow()
                if self.settings.cleanup_imported:
                    try:
                        self.watcher.cleanup(path, value)
                    except OSError as exc:
                        self.statusBar().showMessage(f"원본 정리 실패: {exc}")
        except OSError as exc:
            self.statusBar().showMessage(f"캡처 폴더 감지 실패: {exc}")

    def choose_color(self):
        color = QColorDialog.getColor(QColor(self.canvas.color), self, "그리기 색상")
        if color.isValid():
            self.canvas.color = color.name()

    def save_image(self):
        if self.canvas.source.isNull():
            return
        if not self.settings.save_directory and not self.choose_save_directory():
            return
        directory = Path(self.settings.save_directory)
        if not directory.is_dir() or self._in_watch_directory(directory):
            QMessageBox.warning(self, "저장 폴더 오류", "사용 가능한 저장 폴더를 선택하세요.")
            if not self.choose_save_directory():
                return
            directory = Path(self.settings.save_directory)
        self._export(next_filename(directory))

    def save_as(self):
        if self.canvas.source.isNull():
            return
        directory = Path(self.settings.save_directory or Path.home())
        filename, _ = QFileDialog.getSaveFileName(self, "다른 이름으로 저장",
                                                 str(next_filename(directory)), "PNG (*.png)")
        if filename:
            path = Path(filename)
            if path.suffix.lower() != ".png":
                path = path.with_suffix(path.suffix + ".png")
                if path.exists() and QMessageBox.question(self, "덮어쓰기", f"{path.name} 파일을 덮어쓸까요?") != QMessageBox.StandardButton.Yes:
                    return
            self._export(path)

    def _export(self, path):
        if self._in_watch_directory(path.parent):
            QMessageBox.warning(self, "저장 실패", "캡처 폴더 밖에 저장해 주세요.")
            return
        try:
            export_png(self.canvas.result(), path)
        except OSError as exc:
            QMessageBox.warning(self, "저장 실패", str(exc))
            return
        self.saved_annotations = self.canvas.annotations.copy()
        self._changed()
        self.settings.save_directory = str(path.parent)
        self._persist()
        self.statusBar().showMessage(f"저장 완료: {path}", 5000)

    def closeEvent(self, event):
        if self._confirm_replace():
            event.accept()
        else:
            event.ignore()
