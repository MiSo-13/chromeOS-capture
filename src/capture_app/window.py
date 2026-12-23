"""캡처 가져오기, 편집, 복사 및 명시적 저장을 연결합니다."""

from pathlib import Path

from PyQt6.QtCore import QEvent, QFileSystemWatcher, QPointF, QSignalBlocker, QTimer, QSize, Qt
from PyQt6.QtGui import QAction, QActionGroup, QColor, QIcon, QImage, QKeySequence, QPalette, QPixmap
from PyQt6.QtWidgets import (
    QApplication, QColorDialog, QFileDialog, QLabel, QMainWindow,
    QDialog, QHBoxLayout, QListView, QListWidget, QListWidgetItem, QMenu, QMessageBox,
    QPushButton, QSpinBox, QStackedWidget, QSystemTrayIcon, QToolBar, QToolButton,
    QVBoxLayout, QWidget,
)

from capture_app.background import BackgroundIndicator
from capture_app.platform import is_chromeos_linux
from capture_app.capture import CaptureWatcher
from capture_app.capture_import import read_next_capture
from capture_app.editor import Canvas, CanvasDocument
from capture_app.history import CaptureHistory, THUMBNAIL_SIZE
from capture_app.rendering import render_image
from capture_app.diagnostics_dialog import DiagnosticsDialog
from capture_app.eventlog import event
from capture_app.settings import load_settings, save_settings
from capture_app.export_options import FORMATS, format_from_path, format_path
from capture_app.storage import export_image, next_filename, read_image
from capture_app.preferences import SettingsDialog
from capture_app.resize_dialog import ResizeDialog
from capture_app.theme import theme_palette, tool_icon


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = load_settings()
        self.watcher = None
        self.blocked_capture = None
        self.watch_error = ""
        self.last_watch_event = None
        self.system_integration = False
        self.allow_background = True
        self.exiting = False
        self.tray = None
        self.background_indicator = None
        self.backgrounded = False
        self.background_start = False
        self.external_shutdown = False
        self.dirty = False
        self.history = CaptureHistory()
        self.current_entry = None
        self.switching_document = False
        self.canvas = Canvas()
        self.setAcceptDrops(True)
        self._drop_viewport = self.canvas.viewport()
        self._drop_viewport.setAcceptDrops(True)
        self._drop_viewport.installEventFilter(self)
        self.saved_state = self.canvas.state()
        self.canvas.tool = self.settings.last_tool
        self._apply_tool_style(self.settings.last_tool)
        self.canvas.changed.connect(self._changed)
        self.canvas.operation_failed.connect(lambda message: self.statusBar().showMessage(message, 6000))
        self.system_palette = QPalette(QApplication.palette())
        self.icon_actions = []
        self.image_actions = []
        self.pages = QStackedWidget()
        self.pages.addWidget(self._empty_page())
        self.pages.addWidget(self.canvas)
        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.pages, 1)
        layout.addWidget(self._history_bar())
        self.setCentralWidget(central)
        self.setWindowTitle("ChromeOS Capture")
        self.resize(1000, 680)
        self._build_toolbar()
        self.canvas.selection_changed.connect(self._sync_controls)
        self.canvas.zoom_changed.connect(self._zoom_changed)
        self.canvas.element_menu_requested.connect(self._show_element_menu)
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
        hint = QLabel("Ctrl+Shift+창 표시 키로 캡처하세요.")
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

    def _history_bar(self):
        self.history_bar = QWidget()
        layout = QVBoxLayout(self.history_bar)
        layout.setContentsMargins(8, 4, 8, 4)
        layout.setSpacing(4)
        header = QHBoxLayout()
        self.history_label = QLabel("이미지 목록")
        header.addWidget(self.history_label)
        header.addStretch()
        close_button = QPushButton("이미지 닫기")
        close_button.setShortcut(QKeySequence("Ctrl+W"))
        close_button.setToolTip("이미지 닫기 (Ctrl+W)")
        close_button.clicked.connect(self.close_current_image)
        header.addWidget(close_button)
        layout.addLayout(header)
        self.history_list = QListWidget()
        self.history_list.setViewMode(QListView.ViewMode.IconMode)
        self.history_list.setFlow(QListView.Flow.LeftToRight)
        self.history_list.setWrapping(False)
        self.history_list.setMovement(QListView.Movement.Static)
        self.history_list.setIconSize(THUMBNAIL_SIZE)
        item_height = THUMBNAIL_SIZE.height() + self.history_list.fontMetrics().height() + 12
        self.history_list.setGridSize(QSize(120, item_height))
        self.history_list.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.history_list.setFixedHeight(item_height + 24)
        self.history_list.currentRowChanged.connect(self._history_selected)
        layout.addWidget(self.history_list)
        self.history_bar.hide()
        return self.history_bar

    def _history_item(self, row, entry):
        item = self.history_list.item(row)
        item.setText(entry.label + (" *" if entry.dirty else ""))
        item.setToolTip("저장하지 않은 이미지" if entry.dirty else entry.label)
        item.setIcon(QIcon(QPixmap.fromImage(entry.thumbnail)) if not entry.thumbnail.isNull() else QIcon())

    def _refresh_history(self):
        with QSignalBlocker(self.history_list):
            self.history_list.clear()
            for row, entry in enumerate(self.history.entries):
                self.history_list.addItem(QListWidgetItem())
                self._history_item(row, entry)
            self._sync_history_selection()
        self.history_label.setText(f"이미지 목록 ({len(self.history.entries)})")
        self.history_bar.setVisible(bool(self.history.entries))

    def _sync_history_selection(self):
        row = self.history.entries.index(self.current_entry) if self.current_entry in self.history.entries else -1
        with QSignalBlocker(self.history_list):
            self.history_list.setCurrentRow(row)
        if row >= 0 and self.history_list.item(row) is not None:
            self.history_list.scrollToItem(self.history_list.item(row))

    def _history_selected(self, row):
        if 0 <= row < len(self.history.entries):
            self._show_entry(self.history.entries[row])

    def _stash_current(self):
        if self.current_entry in self.history.entries:
            self.current_entry.document = self.canvas.snapshot()

    def _show_entry(self, entry) -> bool:
        if entry is self.current_entry:
            return True
        self._stash_current()
        previous_entry, previous_saved = self.current_entry, self.saved_state
        self.current_entry = entry
        document = entry.document if entry else CanvasDocument.new(QImage())
        self.saved_state = entry.saved_state if entry else document.state
        self.switching_document = True
        try:
            restored = self.canvas.restore_document(document)
        finally:
            self.switching_document = False
        if not restored:
            self.current_entry, self.saved_state = previous_entry, previous_saved
        self._sync_history_selection()
        return restored

    def close_current_image(self):
        if self.current_entry is None:
            return
        self.canvas.cancel_gesture()
        if not self._confirm_replace():
            return
        closing = self.current_entry
        row = self.history.entries.index(closing)
        remaining = [entry for entry in self.history.entries if entry is not closing]
        if self._show_entry(remaining[min(row, len(remaining) - 1)] if remaining else None):
            self.history.entries.remove(closing)
            self._refresh_history()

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
        self.paste_action = self._action(toolbar, "붙여넣기", self.paste_image, "Ctrl+V", "paste")
        paste_new_action = self._action(toolbar, "새 이미지로 붙여넣기", self.paste_new_image,
                                        "Ctrl+Shift+V", "paste_new")
        toolbar.addSeparator()
        self._action(toolbar, "복사", self.copy_image, "Ctrl+C", "copy", True)
        self._action(toolbar, "저장", self.save_image, "Ctrl+S", "save", True)
        self._action(toolbar, "다른 이름으로 저장", self.save_as, "Ctrl+Shift+S", image=True)
        toolbar.addSeparator()
        image_menu = self.menuBar().addMenu("이미지")
        edit_menu = self.menuBar().addMenu("편집")
        image_menu.addAction(self.paste_action)
        image_menu.addAction(paste_new_action)
        image_menu.addSeparator()
        for label, operation in (("왼쪽 회전", "rotate_left"), ("오른쪽 회전", "rotate_right"),
                                 ("좌우 반전", "flip_horizontal"), ("상하 반전", "flip_vertical")):
            action = self._action(toolbar, label, lambda checked, op=operation: self.canvas.transform_image(op),
                                  icon=operation, image=True)
            image_menu.addAction(action)
        resize_action = self._action(toolbar, "크기 조절", self.resize_image, icon="resize", image=True)
        image_menu.addAction(resize_action)
        toolbar.addSeparator()
        self._action(toolbar, "환경 설정", self.open_settings, "Ctrl+,", "settings")
        menu = self.menuBar().addMenu("설정")
        self._action(menu, "환경 설정", self.open_settings)
        self._action(menu, "캡처 감지 다시 시도", self.retry_capture)
        menu.addSeparator()
        self._action(menu, "종료", self.quit_application, "Ctrl+Q")
        help_menu = self.menuBar().addMenu("도움말")
        self._action(help_menu, "캡처 사용법", self.capture_help, "F1", "help")
        self._action(help_menu, "실행 환경 진단", self.open_diagnostics)

        self.addToolBarBreak()
        tools = self._toolbar("편집")
        group = QActionGroup(self)
        group.setExclusive(True)
        self.tool_actions = {}
        for name, key in (("선택", "select"), ("펜", "pen"), ("형광펜", "highlighter"),
                          ("사각형", "rectangle"), ("타원", "ellipse"), ("직선", "line"),
                          ("화살표", "arrow"), ("텍스트", "text"), ("번호", "number"), ("체크", "check"),
                          ("자르기", "crop"), ("모자이크", "mosaic"), ("블러", "blur"),
                          ("검은색 가리기", "redact")):
            action = self._action(tools, name, lambda checked, k=key: self.change_tool(k), icon=key, image=True)
            if key == "highlighter":
                action.setToolTip("형광펜 (Shift: 직선)")
            elif key == "check":
                action.setToolTip("체크 표시 (클릭)")
            action.setCheckable(True)
            group.addAction(action)
            self.tool_actions[key] = action
            action.setChecked(key == self.canvas.tool)
        tools.addSeparator()
        self.text_action = self._action(tools, "텍스트 수정", self.canvas.edit_text, image=True)
        self.delete_action = self._action(tools, "삭제", self.canvas.delete_selected, "Delete", "delete", True)
        self.undo_action = self._action(tools, "실행 취소", self.canvas.undo, "Ctrl+Z", "undo", True)
        self.redo_action = self._action(tools, "다시 실행", self.canvas.redo, "Ctrl+Y", "redo", True)
        self._action(tools, "작업 취소", self.canvas.cancel_gesture, "Esc", image=True)

        self.duplicate_action = self._action(edit_menu, "복제", self.canvas.duplicate_selected, "Ctrl+D")
        edit_menu.addSeparator()
        self.order_actions = {}
        for label, operation in (("맨 앞으로 가져오기", "front"), ("앞으로 가져오기", "forward"),
                                 ("뒤로 보내기", "backward"), ("맨 뒤로 보내기", "back")):
            self.order_actions[operation] = self._action(
                edit_menu, label, lambda checked, op=operation: self.canvas.reorder_selected(op))
        edit_menu.addSeparator()
        edit_menu.addAction(self.text_action)
        edit_menu.addAction(self.delete_action)
        self.element_menu = QMenu(self)
        for action in edit_menu.actions():
            if action.isSeparator():
                self.element_menu.addSeparator()
            else:
                self.element_menu.addAction(action)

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
        self.color_action = self._action(style, "색상 선택", self.choose_color)
        self.color_widgets.append(self.color_action)
        self.width_spin, self.width_widgets = self._spin(style, "굵기", 1, 40, self.change_width)
        self.font_spin, self.font_widgets = self._spin(style, "글자 크기", 8, 100,
            lambda value: self.change_style("font_size", value))
        self.opacity_spin, self.opacity_widgets = self._spin(style, "불투명도", 10, 100,
            lambda value: self.change_style("opacity", value))
        self.opacity_spin.setSuffix("%")
        self.fill_action = self._action(style, "채우기", lambda checked: self.change_style("fill", checked))
        self.fill_action.setCheckable(True)
        self.effect_spin, self.effect_widgets = self._spin(style, "효과 강도", 8, 64,
            lambda value: self.change_style("effect_strength", value))

        zoom = self._toolbar("확대/축소")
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
        self.credit_label = QLabel("made by MiSo")
        self.credit_label.setObjectName("appCredit")
        self.statusBar().addPermanentWidget(self.credit_label)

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
        credit_color = "#a6b3c2" if dark else "#718092"
        self.credit_label.setStyleSheet(f"color: {credit_color}; font-size: 11px; padding: 2px 4px;")
        color = palette.color(QPalette.ColorRole.WindowText)
        for action, icon in self.icon_actions:
            action.setIcon(tool_icon(icon, color))

    def _zoom_changed(self, ratio):
        self.zoom_label.setText(f"{round(ratio * 100)}%")

    def open_settings(self):
        dialog = SettingsDialog(self.settings, self)
        if not self.allow_background:
            dialog.keep_running.setEnabled(False)
            dialog.keep_running.setToolTip("이번 실행에서는 백그라운드 실행이 꺼져 있습니다.")
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        previous = self.settings.watch_directory
        self.settings = dialog.result_settings
        self._persist()
        self._apply_theme()
        if previous != self.settings.watch_directory or self.watcher is None:
            self._start_watcher()
        self._sync_tray()

    def _apply_tool_style(self, tool):
        style = self.settings.style_for(tool)
        self.canvas.color = style.stroke_color
        self.canvas.stroke_width = style.stroke_width
        self.canvas.font_size = style.font_size
        self.canvas.fill = style.fill
        self.canvas.opacity = style.opacity
        self.canvas.effect_strength = style.effect_strength

    def _remember_tool(self, tool):
        self.tool_actions[tool].setChecked(True)
        if self.settings.last_tool != tool:
            self.settings.last_tool = tool
            self._persist()

    def change_tool(self, tool):
        self._apply_tool_style(tool)
        self.canvas.set_tool(tool)
        self._remember_tool(tool)
        if tool in ("mosaic", "blur"):
            self.statusBar().showMessage("민감한 정보는 검은색 가리기를 사용하세요.", 8000)
        elif tool == "highlighter":
            self.statusBar().showMessage("Shift를 누른 채 드래그하면 직선으로 그립니다.", 5000)
        elif tool == "crop":
            self.statusBar().showMessage("남길 영역을 드래그하세요. (취소: Ctrl+Z)", 8000)

    def _show_element_menu(self, index, position):
        if self.canvas.tool != "select":
            self.change_tool("select")
        self.canvas.select(index)
        self.canvas.setFocus()
        self.element_menu.exec(position)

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
        drawing = tool in {"pen", "highlighter", "rectangle", "ellipse", "line", "arrow", "text", "number", "check"}
        names = {"select": "선택", "pen": "펜", "highlighter": "형광펜", "rectangle": "사각형",
                 "ellipse": "타원", "line": "직선", "arrow": "화살표", "text": "텍스트", "number": "번호",
                 "check": "체크", "image": "사진",
                 "crop": "자르기", "mosaic": "모자이크", "blur": "블러", "redact": "검은색 가리기"}
        self.tool_label.setText(names[tool] if has_image else "이미지 없음")
        self.font_widgets[0].defaultWidget().setText(" 크기 " if tool == "check" else " 글자 크기 ")
        for actions, visible in ((self.color_widgets, drawing), (self.width_widgets, drawing and tool not in {"text", "number", "check"}),
                                 (self.font_widgets, tool in {"text", "number", "check"}),
                                 (self.opacity_widgets, drawing or tool == "image"),
                                 (self.effect_widgets, tool in {"mosaic", "blur"})):
            for action in actions:
                action.setVisible(has_image and visible)
        self.fill_action.setVisible(has_image and tool in {"rectangle", "ellipse"})
        for action in self.image_actions:
            action.setEnabled(has_image)
        self.text_action.setEnabled(item is not None and item.tool == "text")
        self.delete_action.setEnabled(item is not None)
        self.duplicate_action.setEnabled(item is not None)
        for operation, action in self.order_actions.items():
            action.setEnabled(self.canvas.can_reorder_selected(operation))
        self.undo_action.setEnabled(bool(self.canvas.undo_items))
        self.redo_action.setEnabled(bool(self.canvas.redo_items))
        self.paste_action.setToolTip("사진 붙여넣기 (Ctrl+V)" if has_image else "붙여넣기 (Ctrl+V)")

    def _show_color(self, color):
        pixmap = QPixmap(18, 18)
        pixmap.fill(QColor(color))
        self.color_action.setIcon(QIcon(pixmap))

    def change_color(self, color):
        self._change_tool_style("stroke_color", color, "color", color)

    def change_width(self, value):
        item = self.canvas.selected_item()
        width = max(12, value * 4) if item and item.tool == "highlighter" else value
        self._change_tool_style("stroke_width", value, "width", width)

    def change_style(self, name, value):
        self._change_tool_style(name, value, name, value)

    def _change_tool_style(self, name, value, property_name, property_value):
        item = self.canvas.selected_item()
        tool = item.tool if item else self.canvas.tool
        changed = self.settings.set_tool_style(tool, **{name: value})
        if tool == self.canvas.tool:
            self._apply_tool_style(tool)
        if item is not None:
            self.canvas.replace_selected(**{property_name: property_value})
        self._sync_controls()
        if changed:
            self._persist()

    def _changed(self):
        self.dirty = self.canvas.state() != self.saved_state
        entry = self.current_entry
        if entry is not None and not self.switching_document:
            pixels_changed = entry.document.state != self.canvas.state()
            entry.document = self.canvas.snapshot()
            entry.saved_state = self.saved_state
            if pixels_changed:
                try:
                    entry.thumbnail = self.canvas.thumbnail(THUMBNAIL_SIZE)
                except MemoryError:
                    # 가리기 효과를 적용하지 않은 이전 썸네일을 표시하지 않습니다.
                    entry.thumbnail = QImage()
            row = self.history.entries.index(entry)
            self._history_item(row, entry)
        title = "ChromeOS Capture" + (f" - {entry.label}" if entry else "")
        self.setWindowTitle(title + (" *" if self.dirty else ""))
        has_image = not self.canvas.source.isNull()
        self.pages.setCurrentWidget(self.canvas if has_image else self.pages.widget(0))
        rect = self.canvas.crop_rect
        self.dimension_label.setText(f"{rect.width()} × {rect.height()} px" if has_image else "")
        if not has_image:
            self.zoom_label.setText("100%")
        self._sync_controls()

    def _persist(self):
        try:
            save_settings(self.settings)
        except OSError as exc:
            event("settings.write_failed")
            QMessageBox.warning(self, "설정 저장 실패", str(exc))

    def enable_system_integration(self, allow_background=True):
        self.system_integration = True
        self.allow_background = allow_background
        QApplication.instance().setQuitOnLastWindowClosed(False)
        self._sync_tray()

    def start_background(self):
        if not self.system_integration or not self.allow_background:
            self.show()
            return
        self.background_start = True
        self.backgrounded = True
        self._sync_tray()

    def _background_controls_enabled(self):
        return self.allow_background and (self.settings.keep_running or self.background_start)

    def _background_enabled(self):
        return self.allow_background and self.settings.keep_running

    def _app_icon(self):
        icon = self.windowIcon()
        return icon if not icon.isNull() else tool_icon("capture", QColor("#4285f4"))

    def _sync_tray(self):
        if not self.system_integration:
            return
        if not self._background_controls_enabled() or not QSystemTrayIcon.isSystemTrayAvailable():
            if self.tray is not None:
                self.tray.hide()
        else:
            if self.tray is None:
                self.tray = QSystemTrayIcon(self._app_icon(), self)
                menu = QMenu(self)
                menu.addAction("열기", self.activate_editor)
                menu.addAction("다음 캡처", self._tray_next_capture)
                menu.addSeparator()
                menu.addAction("종료", self.quit_application)
                self.tray.setContextMenu(menu)
                self.tray.activated.connect(self._tray_activated)
            self.tray.setToolTip(f"ChromeOS Capture · {self.watch_label.text()}")
            self.tray.show()
        self._sync_background_indicator()

    def _needs_indicator(self):
        # ChromeOS에서 Linux 트레이 아이콘이 실제 Shelf에 표시된다는 보장이 없습니다.
        return is_chromeos_linux() or self.tray is None or not self.tray.isVisible()

    def _sync_background_indicator(self):
        visible = (self.system_integration and self._background_controls_enabled()
                   and self.backgrounded and not self.exiting and self._needs_indicator())
        if not visible:
            if self.background_indicator is not None:
                self.background_indicator.hide()
            return
        if self.background_indicator is None:
            self.background_indicator = BackgroundIndicator(self._app_icon())
            self.background_indicator.open_requested.connect(self.activate_editor)
            self.background_indicator.quit_requested.connect(self.quit_application)
        self.background_indicator.set_status(self.watch_label.text())
        self.background_indicator.show_at_edge(self.screen())

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange and getattr(self, "system_integration", False):
            self.backgrounded = self.isMinimized()
            self._sync_background_indicator()

    def _hide_background_controls(self):
        if self.tray is not None:
            self.tray.hide()
        if self.background_indicator is not None:
            self.background_indicator.hide()

    def shutdown_from_signal(self, signum):
        # IDE Stop/Ctrl+C는 외부 종료 요청이므로 저장 확인 모달을 띄우지 않습니다.
        self.exiting = True
        self.external_shutdown = True
        self._stop_watcher()
        self._hide_background_controls()
        try:
            save_settings(self.settings)
        except OSError:
            event("settings.write_failed")
        self.hide()
        QApplication.instance().exit(128 + signum)

    def _tray_activated(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.activate_editor()

    def _tray_next_capture(self):
        self.activate_editor()
        self.next_capture()

    def activate_editor(self):
        if self.external_shutdown:
            return
        self.backgrounded = False
        self.background_start = False
        self._sync_tray()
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
        self.blocked_capture = None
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
            label = "캡처 폴더 미설정"
            hint = "환경 설정에서 캡처 전용 폴더를 연결하세요."
        elif self.watch_error:
            code = "capture.access_error"
            label = "캡처 폴더 접근 불가"
            hint = "파일 앱에서 폴더의 Linux 공유를 확인하세요."
        else:
            code = "capture.watching"
            count = self.watcher.skipped_count if self.watcher is not None else 0
            label = f"캡처 감지 · 읽기 실패 {count}개" if count else "캡처 감지 중"
            hint = ("설정 메뉴에서 캡처 감지를 다시 시도하세요."
                    if count else "캡처하면 자동으로 열립니다.")
        # 반복 폴링에서 동일한 상태를 계속 기록하지 않습니다.
        if code != self.last_watch_event:
            event(code)
            self.last_watch_event = code
        self.watch_label.setText(label)
        self.watch_label.setToolTip(self.watch_error or self.settings.watch_directory or hint)
        self.setup_hint.setText(hint)
        if self.tray is not None:
            self.tray.setToolTip(f"ChromeOS Capture · {label}")
        if self.background_indicator is not None:
            self.background_indicator.set_status(label)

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
        dialog.setText("처음 한 번만 캡처 폴더를 연결하세요.")
        dialog.setInformativeText(
            "1. 파일 앱에서 전용 폴더 생성 → 우클릭 → Linux와 공유\n"
            "2. ChromeOS 캡처 설정에서 해당 폴더를 저장 위치로 지정하세요.\n"
            "3. 환경 설정 → 캡처 전용 폴더에서 같은 폴더를 선택하세요.\n\n"
            "캡처 단축키\n"
            "전체 화면: Ctrl+창 표시\n"
            "영역/창: Ctrl+Shift+창 표시\n\n"
            "앱이 켜져 있으면 캡처가 자동으로 열립니다.\n"
            "사진 붙여넣기: Ctrl+V\n"
            "새 이미지로 붙여넣기: Ctrl+Shift+V"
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
            QMessageBox.warning(self, "저장 폴더 확인", "캡처 폴더와 다른 폴더를 선택하세요.")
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
            self, "저장 확인", f"{self.current_entry.label}의 변경 내용을 저장할까요?",
            QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if choice == QMessageBox.StandardButton.Save:
            return self.save_image()
        return choice == QMessageBox.StandardButton.Discard

    def _history_full(self):
        self.statusBar().showMessage("이미지 목록이 가득 찼습니다. 이미지를 저장하거나 닫으세요.", 6000)

    def _load(self, image, label="이미지", select=True):
        if image.isNull():
            return False
        self._stash_current()
        entry = self.history.append(image, label)
        if entry is None:
            self._history_full()
            return False
        if select or self.current_entry not in self.history.entries:
            self._show_entry(entry)
        self._refresh_history()
        self.statusBar().showMessage(f"이미지 추가: {entry.label}", 3000)
        return True

    def open_image(self):
        filename, _ = QFileDialog.getOpenFileName(self, "이미지 열기", "", "이미지 (*.png *.jpg *.jpeg *.webp *.bmp)")
        if filename:
            image = read_image(Path(filename))
            if image.isNull():
                QMessageBox.warning(self, "열기 실패", "이미지를 읽을 수 없습니다.")
            else:
                self._load(image)

    @staticmethod
    def _dropped_image_paths(mime_data):
        paths = []
        for url in mime_data.urls():
            if not url.isLocalFile() or not url.toLocalFile():
                continue
            path = Path(url.toLocalFile())
            if format_from_path(path) is not None or path.suffix.lower() == ".bmp":
                paths.append(path)
        return paths

    def _accept_image_drag(self, event):
        if self._dropped_image_paths(event.mimeData()) and event.possibleActions() & Qt.DropAction.CopyAction:
            # 파일을 이동하거나 삭제하지 않고 읽기만 합니다.
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
        else:
            event.ignore()

    def dragEnterEvent(self, event):
        self._accept_image_drag(event)

    def dragMoveEvent(self, event):
        self._accept_image_drag(event)

    def dropEvent(self, event):
        self._drop_images(event, self)

    def eventFilter(self, watched, event):
        # QGraphicsView의 기본 드롭 처리 대신 편집 화면에 사진을 삽입합니다.
        if watched is getattr(self, "_drop_viewport", None):
            if event.type() in (QEvent.Type.DragEnter, QEvent.Type.DragMove):
                self._accept_image_drag(event)
                return True
            if event.type() == QEvent.Type.Drop:
                self._drop_images(event, watched)
                return True
        return super().eventFilter(watched, event)

    def _drop_images(self, event, target):
        paths = self._dropped_image_paths(event.mimeData())
        if not paths or not event.possibleActions() & Qt.DropAction.CopyAction:
            event.ignore()
            return
        overlay = not self.canvas.source.isNull()
        if overlay and not self._can_export():
            event.ignore()
            return
        position = None
        if overlay:
            viewport = self.canvas.viewport()
            local = viewport.mapFromGlobal(target.mapToGlobal(event.position().toPoint()))
            if viewport.rect().contains(local):
                position = self.canvas.mapToScene(local)
        added = failed = unreadable = 0
        for path in paths:
            try:
                image = read_image(path) if path.is_file() else QImage()
            except (OSError, ValueError, MemoryError):
                image = QImage()
            if image.isNull():
                unreadable += 1
                continue
            if overlay:
                point = position + QPointF(12 * added, 12 * added) if position is not None else None
                success = self._insert_image(image, position=point)
            else:
                success = self._load(image)
            if success:
                added += 1
            else:
                failed += 1
        if added:
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
        else:
            event.ignore()
        if unreadable or (added and failed):
            self.statusBar().showMessage(
                f"이미지 {added}개 추가, {failed + unreadable}개 실패. 파일 및 Linux 공유 경로를 확인하세요.", 6000)

    def _clipboard_image(self) -> QImage:
        image = QApplication.clipboard().image()
        if image.isNull():
            event("clipboard.paste_empty")
            QMessageBox.information(self, "붙여넣기", "클립보드에 이미지가 없습니다.")
        return image

    def paste_image(self):
        if self.canvas.source.isNull():
            self.paste_new_image()
            return
        if not self._can_export():
            return
        image = self._clipboard_image()
        if image.isNull():
            return
        self._insert_image(image)

    def _insert_image(self, image, *, position=None) -> bool:
        if not self.history.can_add_overlay(image):
            self.statusBar().showMessage("사진을 넣을 공간이 부족합니다. 다른 이미지를 닫거나 작은 사진을 복사하세요.", 6000)
            return False
        if self.canvas.add_image(image, opacity=self.settings.style_for("image").opacity, position=position):
            self._apply_tool_style("select")
            self._remember_tool("select")
            self.canvas.setFocus()
            self.statusBar().showMessage("사진 추가: 드래그로 이동, 모서리로 크기 조절", 5000)
            return True
        return False

    def paste_new_image(self):
        if not self.canvas.source.isNull() and not self._can_export():
            return
        image = self._clipboard_image()
        if not image.isNull():
            self._load(image, "붙여넣기")

    def _can_export(self):
        if self.canvas.preview is not None or self.canvas.drag_index is not None:
            self.statusBar().showMessage("편집을 마친 뒤 복사하거나 저장하세요.", 4000)
            return False
        return not self.canvas.source.isNull()

    def copy_image(self) -> bool:
        if not self._can_export():
            return False
        try:
            return self._copy_result(self.canvas.result())
        except MemoryError as exc:
            event("clipboard.copy_failed")
            self.statusBar().showMessage(f"복사 실패: {exc}")
            return False

    def _copy_result(self, image) -> bool:
        QApplication.clipboard().setImage(image)
        event("clipboard.copy_requested")
        self.statusBar().showMessage("클립보드에 복사했습니다.", 4000)
        return True

    def next_capture(self):
        if self.current_entry in self.history.entries:
            row = self.history.entries.index(self.current_entry)
            if row + 1 < len(self.history.entries):
                self._show_entry(self.history.entries[row + 1])
                return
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
                self.statusBar().showMessage("캡처 전용 폴더를 먼저 설정하세요.", 3000)
            return
        try:
            ready = self.watcher.ready()
            self.watch_error = ""
            self._update_watch_status()
            if not ready:
                if manual:
                    self.statusBar().showMessage("새 캡처가 없습니다. 읽기 실패는 설정에서 다시 시도하세요.", 4000)
                return
            if self.blocked_capture is not None:
                blocked_path, blocked_version, source_bytes = self.blocked_capture
                if (blocked_path, blocked_version) in ready and not self.history.can_accept(source_bytes):
                    self._history_full()
                    return
                self.blocked_capture = None
            imported = read_next_capture(self.watcher, ready)
            self._update_watch_status()
            if imported is None:
                return
            # 가져오기 직전 파일이 변경되지 않았는지 확인합니다.
            if not imported.is_current():
                return
            path, value, image = imported.path, imported.version, imported.image
            select = manual or not self.dirty
            # 목록이 찬 동안 같은 PNG를 계속 디코딩하지 않습니다.
            if not self.history.can_accept(image.sizeInBytes()):
                self.blocked_capture = path, value, image.sizeInBytes()
                self._history_full()
                return
            if self._load(image, "캡처", select=select):
                self.watcher.acknowledge(path, value)
                event("capture.imported")
                self._update_watch_status()
                copied, saved = self._process_new_capture(image, select)
                if select:
                    self.activate_editor()
                elif saved and (copied or not self.settings.auto_copy):
                    self.statusBar().showMessage("새 캡처를 이미지 목록에 추가했습니다.", 5000)
                if len(ready) > 1:
                    self.confirm_timer.start()
                if self.settings.cleanup_imported and saved and (copied or self.settings.auto_save):
                    try:
                        self.watcher.cleanup(path, value)
                    except OSError as exc:
                        event("capture.cleanup_failed")
                        self.statusBar().showMessage(f"원본 삭제 실패: {exc}")
        except OSError as exc:
            self.watch_error = str(exc)
            self._update_watch_status()

    def _process_new_capture(self, image, selected):
        # 작업 중인 이미지 대신 방금 가져온 이미지에만 자동 복사/저장을 적용합니다.
        if not self.settings.auto_copy and not self.settings.auto_save:
            return False, True
        try:
            result = self.canvas.result() if selected else render_image(image, [])
        except MemoryError as exc:
            if self.settings.auto_copy:
                event("clipboard.copy_failed")
            if self.settings.auto_save:
                event("autosave.failed")
            self.statusBar().showMessage(f"자동 복사/저장 실패: {exc} (원본 유지)")
            return False, False
        copied = False
        if self.settings.auto_copy:
            try:
                copied = self._copy_result(result)
            except MemoryError as exc:
                event("clipboard.copy_failed")
                self.statusBar().showMessage(f"복사 실패: {exc}")
        return copied, self._auto_save_capture(result)

    def _auto_save_capture(self, image) -> bool:
        # 자동 저장은 새 캡처에만 적용하고 실패 시 캡처 원본을 유지합니다.
        if not self.settings.auto_save:
            return True
        directory = Path(self.settings.save_directory)
        if not self.settings.save_directory or not directory.is_dir() or self._in_watch_directory(directory):
            event("autosave.failed")
            self.statusBar().showMessage("자동 저장 실패: 저장 폴더를 확인하세요. (원본 유지)")
            return False
        try:
            path = self._next_save_path(directory)
            image_format = self.settings.save_format
            export_image(image, path, image_format, self.settings.quality_for(image_format))
        except (OSError, MemoryError, ValueError) as exc:
            event("autosave.failed")
            self.statusBar().showMessage(f"자동 저장 실패: {exc} (원본 유지)")
            return False
        event("autosave.completed")
        self.statusBar().showMessage(f"자동 저장 완료: {path}", 5000)
        return True

    def resize_image(self):
        if not self._can_export():
            return
        dialog = ResizeDialog(self.canvas.crop_rect.size(), self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.canvas.transform_image("resize", dialog.target_size())

    def choose_color(self):
        item = self.canvas.selected_item()
        color = QColorDialog.getColor(QColor(item.color if item else self.canvas.color), self, "그리기 색상")
        if color.isValid():
            self.change_color(color.name())

    def _next_save_path(self, directory):
        return next_filename(directory, image_format=self.settings.save_format,
                             pattern=self.settings.filename_pattern)

    def save_image(self) -> bool:
        if not self._can_export():
            return False
        if not self.settings.save_directory and not self.choose_save_directory():
            return False
        directory = Path(self.settings.save_directory)
        if not directory.is_dir() or self._in_watch_directory(directory):
            QMessageBox.warning(self, "저장 폴더 오류", "저장 폴더를 다시 선택하세요.")
            if not self.choose_save_directory():
                return False
            directory = Path(self.settings.save_directory)
        try:
            path = self._next_save_path(directory)
        except (OSError, ValueError) as exc:
            event("save.failed")
            QMessageBox.warning(self, "저장 실패", str(exc))
            return False
        return self._export(path)

    def save_as(self):
        if not self._can_export():
            return
        directory = Path(self.settings.save_directory or Path.home())
        if not directory.is_dir():
            directory = Path.home()
        try:
            suggested = self._next_save_path(directory).with_suffix("")
        except (OSError, ValueError) as exc:
            event("save.failed")
            QMessageBox.warning(self, "저장 실패", str(exc))
            return
        filters = {spec.file_filter: key for key, spec in FORMATS.items()}
        filename, selected = QFileDialog.getSaveFileName(
            self, "다른 이름으로 저장", str(suggested), ";;".join(filters),
            FORMATS[self.settings.save_format].file_filter,
            QFileDialog.Option.DontConfirmOverwrite,
        )
        if not filename:
            return
        path = Path(filename)
        image_format = filters.get(selected) or format_from_path(path) or self.settings.save_format
        path = format_path(path, image_format)
        # 필터에서 형식을 변경하면 확장자가 달라질 수 있으므로 최종 경로를 확인합니다.
        if path.exists() or path.is_symlink():
            if QMessageBox.question(self, "덮어쓰기", f"{path.name} 파일을 덮어쓸까요?",
                                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                    QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                return
        self._export(path)

    def _export(self, path) -> bool:
        if self._in_watch_directory(path.parent):
            event("save.failed")
            QMessageBox.warning(self, "저장 실패", "캡처 폴더와 다른 폴더에 저장하세요.")
            return False
        try:
            image_format = format_from_path(path)
            if image_format is None:
                raise ValueError("지원하지 않는 저장 형식입니다.")
            export_image(self.canvas.result(), path, image_format, self.settings.quality_for(image_format))
        except (OSError, MemoryError, ValueError) as exc:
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
        if self.external_shutdown:
            event.accept()
            return
        if self.system_integration and self._background_enabled() and not self.exiting:
            self._persist()
            self.canvas.cancel_gesture()
            self.backgrounded = True
            self._sync_tray()
            event.ignore()
            if self._needs_indicator():
                # Shelf에서도 다시 열 수 있도록 편집기 창은 최소화합니다.
                self.showMinimized()
            else:
                self.hide()
            self._sync_background_indicator()
            return
        self.canvas.cancel_gesture()
        for entry in self.history.entries:
            if entry.dirty:
                if not self._show_entry(entry) or not self._confirm_replace():
                    event.ignore()
                    return
        self._persist()
        self._stop_watcher()
        self._hide_background_controls()
        event.accept()
        if self.system_integration:
            QApplication.instance().quit()
