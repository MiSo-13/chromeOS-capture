"""캡처 가져오기, 편집, 복사 및 명시적 저장을 연결합니다."""

from pathlib import Path

from PyQt6.QtCore import QSignalBlocker, QTimer, Qt
from PyQt6.QtGui import QAction, QActionGroup, QColor, QIcon, QImage, QKeySequence, QPixmap
from PyQt6.QtWidgets import (
    QApplication, QColorDialog, QFileDialog, QLabel, QMainWindow,
    QMessageBox, QSpinBox, QStyle, QToolBar, QToolButton,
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
        self.canvas = Canvas()
        self.saved_state = self.canvas.state()
        self.canvas.tool = self.settings.last_tool
        self.canvas.color = self.settings.stroke_color
        self.canvas.stroke_width = self.settings.stroke_width
        self.canvas.font_size = self.settings.font_size
        self.canvas.fill = self.settings.fill
        self.canvas.opacity = self.settings.opacity
        self.canvas.effect_strength = self.settings.effect_strength
        self.canvas.changed.connect(self._changed)
        self.setCentralWidget(self.canvas)
        self.setWindowTitle("ChromeOS Capture")
        self.resize(1000, 680)
        self._build_toolbar()
        self.canvas.selection_changed.connect(self._sync_controls)
        self._sync_controls()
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
        self._action(toolbar, "열기", self.open_image, "Ctrl+O").setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_DialogOpenButton))
        self._action(toolbar, "붙여넣기", self.paste_image, "Ctrl+V")
        self._action(toolbar, "복사", self.copy_image, "Ctrl+C")
        self._action(toolbar, "저장", self.save_image, "Ctrl+S").setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_DialogSaveButton))
        self._action(toolbar, "다른 이름으로", self.save_as, "Ctrl+Shift+S")
        menu = self.menuBar().addMenu("설정")
        self._action(menu, "캡처 폴더", self.choose_watch_directory)
        self._action(menu, "저장 폴더", self.choose_save_directory)
        self.cleanup_action = self._action(menu, "임시 파일 정리", self.toggle_cleanup)
        self.cleanup_action.setCheckable(True)
        self.cleanup_action.setChecked(self.settings.cleanup_imported)

        self.addToolBarBreak()
        tools = QToolBar("편집", self)
        tools.setMovable(False)
        self.addToolBar(tools)
        group = QActionGroup(self)
        group.setExclusive(True)
        for name, key in (("선택", "select"), ("펜", "pen"), ("형광펜", "highlighter"),
                          ("사각형", "rectangle"), ("타원", "ellipse"), ("직선", "line"),
                          ("화살표", "arrow"), ("텍스트", "text"), ("번호", "number"),
                          ("자르기", "crop"), ("모자이크", "mosaic"), ("블러", "blur"),
                          ("검은색 가리기", "redact")):
            action = self._action(tools, name, lambda checked, k=key: self.change_tool(k))
            action.setCheckable(True)
            group.addAction(action)
            action.setChecked(key == self.canvas.tool)
        self.addToolBarBreak()
        edit = QToolBar("편집 명령", self)
        edit.setMovable(False)
        self.addToolBar(edit)
        self._action(edit, "텍스트 수정", self.canvas.edit_text)
        self._action(edit, "삭제", self.canvas.delete_selected, "Delete")
        self._action(edit, "실행 취소", self.canvas.undo, "Ctrl+Z")
        self._action(edit, "다시 실행", self.canvas.redo, "Ctrl+Y")
        self._action(edit, "화면 맞춤", self.canvas.fit_image)
        self._action(edit, "작업 취소", self.canvas.cancel_gesture, "Esc")

        self.addToolBarBreak()
        style = QToolBar("도구 속성", self)
        style.setMovable(False)
        self.addToolBar(style)
        for color in ("#ff3030", "#ff9500", "#ffdf00", "#22aa55", "#2563eb", "#ffffff", "#111111"):
            button = QToolButton()
            icon = QPixmap(18, 18)
            icon.fill(QColor(color))
            button.setIcon(QIcon(icon))
            button.setToolTip(color)
            button.clicked.connect(lambda checked, value=color: self.change_color(value))
            style.addWidget(button)
        self.color_action = self._action(style, "색상", self.choose_color)
        style.addWidget(QLabel(" 굵기 "))
        self.width_spin = QSpinBox()
        self.width_spin.setRange(1, 40)
        self.width_spin.valueChanged.connect(self.change_width)
        style.addWidget(self.width_spin)
        style.addWidget(QLabel(" 글자 "))
        self.font_spin = QSpinBox()
        self.font_spin.setRange(8, 100)
        self.font_spin.valueChanged.connect(lambda value: self.change_style("font_size", value))
        style.addWidget(self.font_spin)
        style.addWidget(QLabel(" 불투명도 "))
        self.opacity_spin = QSpinBox()
        self.opacity_spin.setRange(10, 100)
        self.opacity_spin.setSuffix("%")
        self.opacity_spin.valueChanged.connect(lambda value: self.change_style("opacity", value))
        style.addWidget(self.opacity_spin)
        self.fill_action = self._action(style, "채우기", lambda checked: self.change_style("fill", checked))
        self.fill_action.setCheckable(True)
        style.addWidget(QLabel(" 효과 강도 "))
        self.effect_spin = QSpinBox()
        self.effect_spin.setRange(8, 64)
        self.effect_spin.setToolTip("모자이크/블러 처리 단위 (픽셀)")
        self.effect_spin.valueChanged.connect(lambda value: self.change_style("effect_strength", value))
        style.addWidget(self.effect_spin)

    def change_tool(self, tool):
        self.canvas.set_tool(tool)
        self.settings.last_tool = tool
        if tool in ("mosaic", "blur"):
            self.statusBar().showMessage("민감 정보는 모자이크/블러 대신 검은색 가리기를 사용하세요.", 8000)
        elif tool == "crop":
            self.statusBar().showMessage("남길 영역을 드래그하세요. Ctrl+Z로 자르기를 취소할 수 있습니다.", 8000)

    def _sync_controls(self):
        item = self.canvas.selected_item()
        width = item.width if item else self.canvas.stroke_width
        if item and item.tool == "highlighter":
            width = max(1, round(width / 4))
        controls = (self.width_spin, self.font_spin, self.opacity_spin, self.fill_action, self.effect_spin)
        # 선택 전환은 속성 변경이나 실행 취소 이력을 만들지 않습니다.
        blockers = [QSignalBlocker(control) for control in controls]
        self.width_spin.setValue(width)
        self.font_spin.setValue(item.font_size if item else self.canvas.font_size)
        self.opacity_spin.setValue(item.opacity if item else self.canvas.opacity)
        self.fill_action.setChecked(item.fill if item else self.canvas.fill)
        self.effect_spin.setValue(item.effect_strength if item else self.canvas.effect_strength)
        del blockers
        self._show_color(item.color if item else self.canvas.color)

    def _show_color(self, color):
        pixmap = QPixmap(18, 18)
        pixmap.fill(QColor(color))
        self.color_action.setIcon(QIcon(pixmap))

    def change_color(self, color):
        self.canvas.color = color
        self.settings.stroke_color = color
        self.canvas.replace_selected(color=color)
        self._show_color(color)

    def change_width(self, value):
        self.canvas.stroke_width = value
        self.settings.stroke_width = value
        item = self.canvas.selected_item()
        width = max(12, value * 4) if item and item.tool == "highlighter" else value
        self.canvas.replace_selected(width=width)

    def change_style(self, name, value):
        setattr(self.canvas, name, value)
        setattr(self.settings, name, value)
        self.canvas.replace_selected(**{name: value})

    def _changed(self):
        self.dirty = self.canvas.state() != self.saved_state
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
        self.canvas.set_image(image)
        self.saved_state = self.canvas.state()
        self._changed()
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

    def _can_export(self):
        if self.canvas.preview is not None or self.canvas.drag_index is not None:
            self.statusBar().showMessage("편집 중인 드래그를 완료한 후 복사 또는 저장하세요.", 4000)
            return False
        return not self.canvas.source.isNull()

    def copy_image(self):
        if not self._can_export():
            return
        QApplication.clipboard().setImage(self.canvas.result())
        self.statusBar().showMessage("편집된 이미지를 클립보드에 복사했습니다.", 4000)

    def next_capture(self):
        self.poll(manual=True)

    def poll(self, manual=False):
        if self.canvas.preview is not None or self.canvas.drag_index is not None:
            return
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
        item = self.canvas.selected_item()
        color = QColorDialog.getColor(QColor(item.color if item else self.canvas.color), self, "그리기 색상")
        if color.isValid():
            self.change_color(color.name())

    def save_image(self):
        if not self._can_export():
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
        if not self._can_export():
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
        self.saved_state = self.canvas.state()
        self._changed()
        self.settings.save_directory = str(path.parent)
        self._persist()
        self.statusBar().showMessage(f"저장 완료: {path}", 5000)

    def closeEvent(self, event):
        if self._confirm_replace():
            self._persist()
            event.accept()
        else:
            event.ignore()
