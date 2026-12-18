"""캡처 가져오기, 편집, 복사 및 명시적 저장을 연결합니다."""

from pathlib import Path

from PyQt6.QtCore import QFileSystemWatcher, QSignalBlocker, QTimer, Qt
from PyQt6.QtGui import QAction, QActionGroup, QColor, QIcon, QImage, QKeySequence, QPalette, QPixmap
from PyQt6.QtWidgets import (
    QApplication, QColorDialog, QFileDialog, QLabel, QMainWindow,
    QDialog, QMenu, QMessageBox, QPushButton, QSpinBox, QStackedWidget, QSystemTrayIcon, QToolBar, QToolButton,
    QVBoxLayout, QWidget,
)

from capture_app.capture import CaptureWatcher
from capture_app.capture_import import read_next_capture
from capture_app.editor import Canvas
from capture_app.diagnostics_dialog import DiagnosticsDialog
from capture_app.eventlog import event
from capture_app.settings import load_settings, save_settings
from capture_app.storage import export_png, next_filename
from capture_app.preferences import SettingsDialog
from capture_app.theme import theme_palette, tool_icon


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = load_settings()
        self.watcher = None
        self.watch_error = ""
        self.last_watch_event = None
        self.system_integration = False
        self.exiting = False
        self.tray = None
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
        self.system_palette = QPalette(QApplication.palette())
        self.icon_actions = []
        self.image_actions = []
        self.pages = QStackedWidget()
        self.pages.addWidget(self._empty_page())
        self.pages.addWidget(self.canvas)
        self.setCentralWidget(self.pages)
        self.setWindowTitle("ChromeOS Capture")
        self.resize(1000, 680)
        self._build_toolbar()
        self.canvas.selection_changed.connect(self._sync_controls)
        self.canvas.zoom_changed.connect(self._zoom_changed)
        self.canvas.set_tool(self.settings.last_tool)
        self._apply_theme()
        self._changed()
        # 공유 파일 시스템에서 이벤트가 누락될 수 있어 저빈도 폴링을 함께 유지합니다.
        self.directory_watcher = QFileSystemWatcher(self)
        self.directory_watcher.directoryChanged.connect(self._directory_changed)
        self.timer = QTimer(self)
        self.timer.setInterval(2500)
        self.timer.timeout.connect(self.poll)
        self.settle_timer = QTimer(self)
        self.settle_timer.setSingleShot(True)
        self.settle_timer.setInterval(350)
        self.settle_timer.timeout.connect(self._settle_poll)
        self.confirm_timer = QTimer(self)
        self.confirm_timer.setSingleShot(True)
        self.confirm_timer.setInterval(500)
        self.confirm_timer.timeout.connect(self.poll)
        self._start_watcher()
        if not self.settings.watch_directory:
            self.statusBar().showMessage("자동으로 가져오려면 캡처 폴더를 설정하세요.")

    def _empty_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(10)
        layout.addStretch()
        title = QLabel("화면 캡처")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        font = title.font()
        font.setPointSize(font.pointSize() + 6)
        font.setBold(True)
        title.setFont(font)
        layout.addWidget(title)
        hint = QLabel("Ctrl + Shift + 창 표시 키로 화면을 캡처하세요.")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(hint)
        self.setup_hint = QLabel()
        self.setup_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setup_hint.setWordWrap(True)
        layout.addWidget(self.setup_hint)
        layout.addSpacing(6)
        buttons = []
        for label, callback in (("캡처 사용법", self.capture_help), ("이미지 열기", self.open_image),
                                ("붙여넣기", self.paste_image), ("환경 설정", self.open_settings)):
            button = QPushButton(label)
            button.clicked.connect(callback)
            buttons.append(button)
        # 가장 긴 버튼과 현재 시스템 글꼴을 기준으로 네 버튼의 크기를 맞춥니다.
        width = max(220, *(button.sizeHint().width() + 24 for button in buttons))
        height = max(38, *(button.sizeHint().height() + 6 for button in buttons))
        for button in buttons:
            button.setFixedSize(width, height)
            layout.addWidget(button, alignment=Qt.AlignmentFlag.AlignHCenter)
        layout.addStretch()
        return page

    def _action(self, toolbar, text, callback, shortcut=None, icon=None, image=False):
        action = QAction(text, self)
        action.triggered.connect(callback)
        if shortcut:
            action.setShortcut(QKeySequence(shortcut))
        action.setToolTip(f"{text} ({shortcut})" if shortcut else text)
        if icon:
            self.icon_actions.append((action, icon))
        if image:
            self.image_actions.append(action)
        toolbar.addAction(action)
        return action

    def _toolbar(self, name):
        toolbar = QToolBar(name, self)
        toolbar.setMovable(False)
        toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.addToolBar(toolbar)
        return toolbar

    def _build_toolbar(self):
        toolbar = self._toolbar("파일")
        self._action(toolbar, "캡처 사용법", self.capture_help, "Ctrl+N", "help")
        self._action(toolbar, "다음 캡처", self.next_capture, icon="next")
        self._action(toolbar, "열기", self.open_image, "Ctrl+O", "open")
        self._action(toolbar, "붙여넣기", self.paste_image, "Ctrl+V", "paste")
        toolbar.addSeparator()
        self._action(toolbar, "복사", self.copy_image, "Ctrl+C", "copy", True)
        self._action(toolbar, "저장", self.save_image, "Ctrl+S", "save", True)
        self._action(toolbar, "다른 이름으로 저장", self.save_as, "Ctrl+Shift+S", image=True)
        self._action(toolbar, "설정", self.open_settings, "Ctrl+,", "settings")
        menu = self.menuBar().addMenu("설정")
        self._action(menu, "환경 설정", self.open_settings)
        self._action(menu, "캡처 감지 다시 시도", self.retry_capture)
        menu.addSeparator()
        self._action(menu, "프로그램 종료", self.quit_application, "Ctrl+Q")
        help_menu = self.menuBar().addMenu("도움말")
        self._action(help_menu, "캡처 사용법", self.capture_help, "F1", "help")
        self._action(help_menu, "실행 환경 진단", self.open_diagnostics)

        self.addToolBarBreak()
        tools = self._toolbar("편집")
        group = QActionGroup(self)
        group.setExclusive(True)
        for name, key in (("선택", "select"), ("펜", "pen"), ("형광펜", "highlighter"),
                          ("사각형", "rectangle"), ("타원", "ellipse"), ("직선", "line"),
                          ("화살표", "arrow"), ("텍스트", "text"), ("번호", "number"),
                          ("자르기", "crop"), ("모자이크", "mosaic"), ("블러", "blur"),
                          ("검은색 가리기", "redact")):
            action = self._action(tools, name, lambda checked, k=key: self.change_tool(k), icon=key, image=True)
            action.setCheckable(True)
            group.addAction(action)
            action.setChecked(key == self.canvas.tool)
        tools.addSeparator()
        self.text_action = self._action(tools, "텍스트 수정", self.canvas.edit_text, image=True)
        self.delete_action = self._action(tools, "삭제", self.canvas.delete_selected, "Delete", "delete", True)
        self.undo_action = self._action(tools, "실행 취소", self.canvas.undo, "Ctrl+Z", "undo", True)
        self.redo_action = self._action(tools, "다시 실행", self.canvas.redo, "Ctrl+Y", "redo", True)
        self._action(tools, "작업 취소", self.canvas.cancel_gesture, "Esc", image=True)

        self.addToolBarBreak()
        self.style_toolbar = style = self._toolbar("도구 속성")
        self.color_widgets = []
        self.tool_label = QLabel()
        style.addWidget(self.tool_label)
        for color in ("#ff3030", "#ff9500", "#ffdf00", "#22aa55", "#2563eb", "#ffffff", "#111111"):
            button = QToolButton()
            icon = QPixmap(18, 18)
            icon.fill(QColor(color))
            button.setIcon(QIcon(icon))
            button.setToolTip(color)
            button.clicked.connect(lambda checked, value=color: self.change_color(value))
            self.color_widgets.append(style.addWidget(button))
        self.color_action = self._action(style, "사용자 지정 색상", self.choose_color)
        self.color_widgets.append(self.color_action)
        self.width_spin, self.width_widgets = self._spin(style, "굵기", 1, 40, self.change_width)
        self.font_spin, self.font_widgets = self._spin(style, "크기", 8, 100,
            lambda value: self.change_style("font_size", value))
        self.opacity_spin, self.opacity_widgets = self._spin(style, "불투명도", 10, 100,
            lambda value: self.change_style("opacity", value))
        self.opacity_spin.setSuffix("%")
        self.fill_action = self._action(style, "채우기", lambda checked: self.change_style("fill", checked))
        self.fill_action.setCheckable(True)
        self.effect_spin, self.effect_widgets = self._spin(style, "효과 강도", 8, 64,
            lambda value: self.change_style("effect_strength", value))

        zoom = self._toolbar("확대 및 축소")
        self._action(zoom, "축소", lambda: self.canvas.set_zoom(self.canvas.transform().m11() / 1.2), "Ctrl+-", "minus", True)
        self.zoom_label = QLabel("100%")
        zoom.addWidget(self.zoom_label)
        self._action(zoom, "확대", lambda: self.canvas.set_zoom(self.canvas.transform().m11() * 1.2), "Ctrl+=", "plus", True)
        self._action(zoom, "실제 크기", lambda: self.canvas.set_zoom(1), "Ctrl+1", image=True)
        self._action(zoom, "화면 맞춤", self.canvas.fit_image, "Ctrl+0", "fit", True)
        self.watch_label = QLabel()
        self.statusBar().addPermanentWidget(self.watch_label)
        self.dimension_label = QLabel()
        self.statusBar().addPermanentWidget(self.dimension_label)

    def _spin(self, toolbar, name, minimum, maximum, callback):
        label = toolbar.addWidget(QLabel(f" {name} "))
        spin = QSpinBox()
        spin.setRange(minimum, maximum)
        spin.valueChanged.connect(callback)
        return spin, (label, toolbar.addWidget(spin))

    def _apply_theme(self):
        app = QApplication.instance()
        palette = theme_palette(self.system_palette, self.settings.theme)
        app.setPalette(palette)
        dark = palette.color(QPalette.ColorRole.Window).lightness() < 128
        self.canvas.setBackgroundBrush(QColor("#303238" if dark else "#dce0e6"))
        color = palette.color(QPalette.ColorRole.WindowText)
        for action, icon in self.icon_actions:
            action.setIcon(tool_icon(icon, color))

    def _zoom_changed(self, ratio):
        self.zoom_label.setText(f"{round(ratio * 100)}%")

    def open_settings(self):
        dialog = SettingsDialog(self.settings, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        previous = self.settings.watch_directory
        self.settings = dialog.result_settings
        self._persist()
        self._apply_theme()
        if previous != self.settings.watch_directory or self.watcher is None:
            self._start_watcher()
        self._sync_tray()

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
        self._sync_visibility()

    def _sync_visibility(self):
        item = self.canvas.selected_item()
        tool = item.tool if item else self.canvas.tool
        has_image = not self.canvas.source.isNull()
        drawing = tool in {"pen", "highlighter", "rectangle", "ellipse", "line", "arrow", "text", "number"}
        names = {"select": "객체 선택", "pen": "펜", "highlighter": "형광펜", "rectangle": "사각형",
                 "ellipse": "타원", "line": "직선", "arrow": "화살표", "text": "텍스트", "number": "번호",
                 "crop": "자르기", "mosaic": "모자이크", "blur": "블러", "redact": "검은색 가리기"}
        self.tool_label.setText(names[tool] if has_image else "이미지 없음")
        for actions, visible in ((self.color_widgets, drawing), (self.width_widgets, drawing and tool not in {"text", "number"}),
                                 (self.font_widgets, tool in {"text", "number"}), (self.opacity_widgets, drawing),
                                 (self.effect_widgets, tool in {"mosaic", "blur"})):
            for action in actions:
                action.setVisible(has_image and visible)
        self.fill_action.setVisible(has_image and tool in {"rectangle", "ellipse"})
        for action in self.image_actions:
            action.setEnabled(has_image)
        self.text_action.setEnabled(item is not None and item.tool == "text")
        self.delete_action.setEnabled(item is not None)
        self.undo_action.setEnabled(bool(self.canvas.undo_items))
        self.redo_action.setEnabled(bool(self.canvas.redo_items))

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
        has_image = not self.canvas.source.isNull()
        self.pages.setCurrentWidget(self.canvas if has_image else self.pages.widget(0))
        rect = self.canvas.crop_rect
        self.dimension_label.setText(f"{rect.width()} × {rect.height()} px" if has_image else "")
        self._sync_controls()

    def _persist(self):
        try:
            save_settings(self.settings)
        except OSError as exc:
            event("settings.write_failed")
            QMessageBox.warning(self, "설정 저장 실패", str(exc))

    def enable_system_integration(self):
        self.system_integration = True
        QApplication.instance().setQuitOnLastWindowClosed(False)
        self._sync_tray()

    def _sync_tray(self):
        if not self.system_integration:
            return
        if not self.settings.keep_running or not QSystemTrayIcon.isSystemTrayAvailable():
            if self.tray is not None:
                self.tray.hide()
            return
        if self.tray is None:
            icon = self.windowIcon()
            if icon.isNull():
                icon = tool_icon("capture", QColor("#4285f4"))
            self.tray = QSystemTrayIcon(icon, self)
            self.tray.setToolTip("ChromeOS Capture")
            menu = QMenu(self)
            menu.addAction("편집기 열기", self.activate_editor)
            menu.addAction("다음 캡처", self._tray_next_capture)
            menu.addSeparator()
            menu.addAction("프로그램 종료", self.quit_application)
            self.tray.setContextMenu(menu)
            self.tray.activated.connect(self._tray_activated)
        self.tray.show()

    def _tray_activated(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.activate_editor()

    def _tray_next_capture(self):
        self.activate_editor()
        self.next_capture()

    def activate_editor(self):
        # 최소화만 해제하고 기존 최대화 상태 및 편집 내용을 유지합니다.
        if self.isMinimized():
            self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()
        modal = QApplication.activeModalWidget()
        if modal is not None:
            modal.raise_()
            modal.activateWindow()

    def quit_application(self):
        if QApplication.activeModalWidget() is not None:
            self.activate_editor()
            return
        self.activate_editor()
        self.exiting = True
        if not self.close():
            self.exiting = False

    def _stop_watcher(self):
        self.timer.stop()
        self.settle_timer.stop()
        self.confirm_timer.stop()
        paths = self.directory_watcher.directories()
        if paths:
            self.directory_watcher.removePaths(paths)

    def _start_watcher(self):
        self._stop_watcher()
        self.watcher = None
        self.watch_error = ""
        if not self.settings.watch_directory:
            self._update_watch_status()
            return
        try:
            self._connect_watcher()
        except OSError as exc:
            self.watch_error = str(exc)
        self._update_watch_status()
        self.timer.start()

    def _connect_watcher(self):
        directory = self.settings.watch_directory
        if not directory:
            return
        if self.watcher is None:
            try:
                self.watcher = CaptureWatcher(Path(directory))
            except OSError as exc:
                self.watch_error = str(exc)
                self._update_watch_status()
                return
        # 폴더 재공유 등으로 감시 등록이 해제되면 다시 연결합니다.
        if directory not in self.directory_watcher.directories() and Path(directory).is_dir():
            self.directory_watcher.addPath(directory)

    def _directory_changed(self, _path):
        self.settle_timer.start()

    def _settle_poll(self):
        # 이벤트를 모아서 처리하고 두 번째 검사에서 파일 쓰기 완료 여부를 확인합니다.
        self.poll()
        self.confirm_timer.start()

    def open_diagnostics(self):
        dialog = DiagnosticsDialog(self.settings, self.watch_label.text(), self)
        dialog.exec()

    def _update_watch_status(self):
        if not self.settings.watch_directory:
            code = "capture.disconnected"
            label = "캡처 미연결"
            hint = "자동으로 가져오려면 캡처 폴더를 설정하세요."
        elif self.watch_error:
            code = "capture.access_error"
            label = "캡처 폴더 접근 오류"
            hint = "파일 앱에서 캡처 폴더의 Linux 공유를 확인하세요."
        else:
            code = "capture.watching"
            count = self.watcher.skipped_count if self.watcher is not None else 0
            label = f"캡처 감지 · 읽기 실패 {count}개" if count else "캡처 감지 중"
            hint = ("설정 메뉴에서 캡처 감지를 다시 시도하세요."
                    if count else "캡처한 이미지가 여기에 자동으로 열립니다.")
        # 반복 폴링에서 동일한 상태를 계속 기록하지 않습니다.
        if code != self.last_watch_event:
            event(code)
            self.last_watch_event = code
        self.watch_label.setText(label)
        self.watch_label.setToolTip(self.watch_error or self.settings.watch_directory or hint)
        self.setup_hint.setText(hint)

    def retry_capture(self):
        event("capture.retry")
        if self.watcher is not None:
            self.watcher.retry_failed()
        self._update_watch_status()
        self.poll()
        if self.settings.watch_directory:
            self.confirm_timer.start()

    def capture_help(self):
        dialog = QMessageBox(self)
        dialog.setWindowTitle("캡처 사용법")
        dialog.setIcon(QMessageBox.Icon.Information)
        dialog.setTextFormat(Qt.TextFormat.PlainText)
        dialog.setText("ChromeOS에서 캡처하면 이 앱에서 편집할 수 있습니다.")
        dialog.setInformativeText(
            "처음 한 번만 설정하세요.\n"
            "1. ChromeOS 파일 앱에서 캡처 저장 폴더를 우클릭하고 Linux와 공유를 선택하세요.\n"
            "2. 이 앱의 환경 설정에서 같은 폴더를 캡처 전용 폴더로 선택하세요.\n"
            "   예: /mnt/chromeos/MyFiles/CaptureTemp\n\n"
            "캡처 단축키\n"
            "전체 화면: Ctrl + 창 표시 키\n"
            "영역 / 창: Ctrl + Shift + 창 표시 키\n\n"
            "앱을 켜 둔 상태에서 캡처하면 이미지가 자동으로 열립니다.\n"
            "폴더 설정 없이 사용하려면 Ctrl+V로 붙여넣으세요."
        )
        settings = dialog.addButton("환경 설정", QMessageBox.ButtonRole.ActionRole)
        close = dialog.addButton("닫기", QMessageBox.ButtonRole.RejectRole)
        dialog.setDefaultButton(close)
        dialog.exec()
        if dialog.clickedButton() == settings:
            self.open_settings()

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
        choice = QMessageBox.question(
            self, "편집 내용 확인", "저장하지 않은 편집 내용을 어떻게 처리할까요?",
            QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if choice == QMessageBox.StandardButton.Save:
            return self.save_image()
        return choice == QMessageBox.StandardButton.Discard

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
            event("clipboard.paste_empty")
            QMessageBox.information(self, "붙여넣기", "클립보드에 이미지가 없습니다.")

    def _can_export(self):
        if self.canvas.preview is not None or self.canvas.drag_index is not None:
            self.statusBar().showMessage("편집 중인 드래그를 완료한 후 복사 또는 저장하세요.", 4000)
            return False
        return not self.canvas.source.isNull()

    def copy_image(self) -> bool:
        if not self._can_export():
            return False
        try:
            QApplication.clipboard().setImage(self.canvas.result())
        except MemoryError as exc:
            event("clipboard.copy_failed")
            self.statusBar().showMessage(f"복사 실패: {exc}")
            return False
        event("clipboard.copy_requested")
        self.statusBar().showMessage("편집된 이미지를 클립보드에 복사했습니다.", 4000)
        return True

    def next_capture(self):
        self.poll(manual=True)

    def poll(self, manual=False):
        if self.canvas.preview is not None or self.canvas.drag_index is not None:
            return
        if QApplication.activeModalWidget() is not None:
            return
        try:
            self._connect_watcher()
        except OSError as exc:
            self.watch_error = str(exc)
            self._update_watch_status()
            return
        if self.watcher is None:
            if manual and not self.settings.watch_directory:
                self.statusBar().showMessage("먼저 캡처 폴더를 지정하세요.", 3000)
            return
        try:
            ready = self.watcher.ready()
            self.watch_error = ""
            self._update_watch_status()
            if not ready:
                if manual:
                    self.statusBar().showMessage("가져올 새 캡처가 없습니다. 읽기 실패 파일은 설정 메뉴에서 다시 시도할 수 있습니다.", 4000)
                return
            if self.dirty and not manual:
                self.statusBar().showMessage("새 캡처 대기 중: 저장하거나 다음 캡처 버튼을 선택하세요.")
                return
            imported = read_next_capture(self.watcher, ready)
            self._update_watch_status()
            if imported is None:
                return
            # 유효한 파일을 찾은 뒤 편집 내용 보호 및 파일 변경 여부를 재확인합니다.
            if manual and not self._confirm_replace():
                return
            if not imported.is_current():
                return
            path, value, image = imported.path, imported.version, imported.image
            if self._load(image):
                self.watcher.acknowledge(path, value)
                event("capture.imported")
                self._update_watch_status()
                copied = self.copy_image() if self.settings.auto_copy else False
                saved = self._auto_save_capture()
                self.activate_editor()
                if len(ready) > 1:
                    self.confirm_timer.start()
                if self.settings.cleanup_imported and saved and (copied or self.settings.auto_save):
                    try:
                        self.watcher.cleanup(path, value)
                    except OSError as exc:
                        event("capture.cleanup_failed")
                        self.statusBar().showMessage(f"원본 정리 실패: {exc}")
        except OSError as exc:
            self.watch_error = str(exc)
            self._update_watch_status()

    def _auto_save_capture(self) -> bool:
        # 자동 저장은 새 캡처에만 적용하고 실패 시 캡처 원본을 유지합니다.
        if not self.settings.auto_save:
            return True
        directory = Path(self.settings.save_directory)
        if not self.settings.save_directory or not directory.is_dir() or self._in_watch_directory(directory):
            event("autosave.failed")
            self.statusBar().showMessage("자동 저장 실패: 저장 폴더를 확인하세요. 캡처 원본은 유지됩니다.")
            return False
        try:
            path = next_filename(directory)
            export_png(self.canvas.result(), path)
        except (OSError, MemoryError) as exc:
            event("autosave.failed")
            self.statusBar().showMessage(f"자동 저장 실패: {exc}. 캡처 원본은 유지됩니다.")
            return False
        event("autosave.completed")
        self.statusBar().showMessage(f"자동 저장 완료: {path}", 5000)
        return True

    def choose_color(self):
        item = self.canvas.selected_item()
        color = QColorDialog.getColor(QColor(item.color if item else self.canvas.color), self, "그리기 색상")
        if color.isValid():
            self.change_color(color.name())

    def save_image(self) -> bool:
        if not self._can_export():
            return False
        if not self.settings.save_directory and not self.choose_save_directory():
            return False
        directory = Path(self.settings.save_directory)
        if not directory.is_dir() or self._in_watch_directory(directory):
            QMessageBox.warning(self, "저장 폴더 오류", "사용 가능한 저장 폴더를 선택하세요.")
            if not self.choose_save_directory():
                return False
            directory = Path(self.settings.save_directory)
        return self._export(next_filename(directory))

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

    def _export(self, path) -> bool:
        if self._in_watch_directory(path.parent):
            event("save.failed")
            QMessageBox.warning(self, "저장 실패", "캡처 폴더 밖에 저장해 주세요.")
            return False
        try:
            export_png(self.canvas.result(), path)
        except (OSError, MemoryError) as exc:
            event("save.failed")
            QMessageBox.warning(self, "저장 실패", str(exc))
            return False
        self.saved_state = self.canvas.state()
        self._changed()
        self.settings.save_directory = str(path.parent)
        self._persist()
        event("save.completed")
        self.statusBar().showMessage(f"저장 완료: {path}", 5000)
        return True

    def closeEvent(self, event):
        if self.system_integration and self.settings.keep_running and not self.exiting:
            self._persist()
            self.canvas.cancel_gesture()
            self._sync_tray()
            event.ignore()
            if self.tray is not None and self.tray.isVisible():
                self.hide()
            else:
                # ChromeOS가 트레이를 제공하지 않아도 Shelf에서 창을 다시 열 수 있습니다.
                self.showMinimized()
            return
        if not self._confirm_replace():
            event.ignore()
            return
        self._persist()
        self._stop_watcher()
        if self.tray is not None:
            self.tray.hide()
        event.accept()
        if self.system_integration:
            QApplication.instance().quit()
