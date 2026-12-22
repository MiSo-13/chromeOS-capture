import json
from dataclasses import replace

import pytest
from PyQt6.QtCore import QPointF
from PyQt6.QtGui import QColor, QImage
from PyQt6.QtWidgets import QApplication

from capture_app.settings import Settings, ToolStyle, load_settings, save_settings, settings_path
from capture_app.window import MainWindow


def image(color="white"):
    result = QImage(120, 90, QImage.Format.Format_RGB32)
    result.fill(QColor(color))
    return result


def test_legacy_settings_and_independent_profiles(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({
        "last_tool": "highlighter", "stroke_color": "#22aa55", "stroke_width": 7,
        "font_size": 25, "opacity": 65, "fill": True, "effect_strength": 30,
        "watch_directory": "/mnt/chromeos/capture", "save_format": "jpg",
    }))
    settings = load_settings(path)
    migrated = ToolStyle("#22aa55", 7, 25, True, 65, 30)
    assert settings.style_for("pen") == settings.style_for("highlighter") == migrated
    assert settings.style_for("image").opacity == 100
    assert settings.set_tool_style("pen", stroke_color="#ff3030", stroke_width=4)
    assert not settings.set_tool_style("pen", stroke_width=4)
    assert not settings.set_tool_style("select", stroke_width=1)
    assert settings.style_for("highlighter") == migrated
    assert settings.style_for("pen").stroke_width == 4
    assert settings.style_for("rectangle") == migrated

    save_settings(settings, path)
    restored = load_settings(path)
    assert restored == settings
    assert restored.watch_directory == "/mnt/chromeos/capture"
    assert restored.save_format == "jpg"

    # 환경 설정 창의 dataclasses.replace 동작에서도 프로필을 잃지 않습니다.
    changed = replace(restored, theme="dark")
    assert changed.style_for("pen") == restored.style_for("pen")
    changed.set_tool_style("pen", stroke_width=1)
    assert restored.style_for("pen").stroke_width == 4


def test_invalid_tool_settings_are_handled(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({
        "last_tool": "image", "stroke_color": "#123456", "font_size": 30,
        "tool_styles": {
            "pen": {"stroke_color": "red", "stroke_width": 0, "font_size": 500,
                    "fill": "true", "opacity": -20, "effect_strength": 100},
            "text": {"font_size": True, "opacity": "40"},
            "check": None, "unknown": {"font_size": 48},
            "image": {"opacity": 130},
        },
    }))
    settings = load_settings(path)
    assert settings.last_tool == "rectangle"
    assert settings.style_for("pen") == ToolStyle("#123456", 1, 100, False, 10, 64)
    assert settings.style_for("text").font_size == 30
    assert settings.style_for("text").opacity == 100
    assert settings.style_for("image").opacity == 100
    assert set(settings.tool_styles) == {"pen", "text", "image"}
    path.write_text('{"tool_styles": "invalid"}')
    assert load_settings(path) == Settings()


@pytest.fixture
def window(monkeypatch, tmp_path):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    widget = MainWindow()
    widget.show()
    app.processEvents()
    try:
        yield widget
    finally:
        widget.external_shutdown = True
        widget.close()
        widget.deleteLater()
        app.processEvents()


def test_tool_switches_write_settings_without_closing(window):
    window._load(image())
    window.change_tool("pen")
    window.change_color("#2563eb")
    window.width_spin.setValue(8)
    window.opacity_spin.setValue(90)
    window.change_tool("highlighter")
    window.change_color("#ffdf00")
    window.width_spin.setValue(5)
    window.opacity_spin.setValue(55)
    window.change_tool("rectangle")
    window.change_color("#22aa55")
    window.fill_action.trigger()
    window.change_tool("check")
    window.font_spin.setValue(40)
    window.change_tool("number")
    window.font_spin.setValue(28)
    window.change_tool("text")
    window.font_spin.setValue(20)
    window.change_tool("mosaic")
    window.effect_spin.setValue(45)
    window.change_tool("blur")
    window.effect_spin.setValue(12)

    # 닫거나 저장하지 않은 상태에서도 파일에 도구별 값을 저장합니다.
    saved = load_settings(settings_path())
    assert saved.last_tool == "blur"
    assert saved.style_for("pen") == ToolStyle("#2563eb", 8, 18, False, 90, 20)
    assert saved.style_for("highlighter") == ToolStyle("#ffdf00", 5, 18, False, 55, 20)
    assert saved.style_for("rectangle").fill
    assert saved.style_for("check").font_size == 40
    assert saved.style_for("number").font_size == 28
    assert saved.style_for("text").font_size == 20
    assert saved.style_for("mosaic").effect_strength == 45
    assert saved.style_for("blur").effect_strength == 12
    assert not window.canvas.undo_items

    window.change_tool("pen")
    assert window.width_spin.value() == 8
    assert window.opacity_spin.value() == 90
    assert window.canvas.color == "#2563eb"
    window.change_tool("highlighter")
    assert window.width_spin.value() == 5
    assert window.canvas._annotation([QPointF()]).width == 20

    reopened = MainWindow()
    try:
        assert reopened.canvas.tool == "highlighter"
        assert reopened.canvas.color == "#ffdf00"
        assert reopened.canvas.stroke_width == 5
        assert reopened.canvas.opacity == 55
        assert reopened.tool_actions["highlighter"].isChecked()
        reopened.change_tool("check")
        assert reopened.font_spin.value() == 40
    finally:
        reopened.external_shutdown = True
        reopened.close()


def test_selected_style_updates_only_its_tool_and_undo_keeps_defaults(window):
    window._load(image())
    window.change_tool("pen")
    window.change_color("#2563eb")
    window.width_spin.setValue(4)
    window.canvas._append(window.canvas._annotation([QPointF(10, 10), QPointF(20, 20)]))
    window.change_tool("highlighter")
    window.width_spin.setValue(6)
    window.canvas._append(window.canvas._annotation([QPointF(20, 20), QPointF(50, 40)]))
    window.change_tool("select")
    history_before = len(window.canvas.undo_items)
    window.canvas.select(1)
    assert window.width_spin.value() == 6
    assert len(window.canvas.undo_items) == history_before
    window.width_spin.setValue(10)
    window.change_color("#ffdf00")
    assert window.canvas.selected_item().width == 40
    assert window.canvas.selected_item().color == "#ffdf00"
    saved = load_settings(settings_path())
    assert saved.last_tool == "select"
    assert saved.style_for("pen").stroke_width == 4
    assert saved.style_for("highlighter").stroke_width == 10
    assert saved.style_for("highlighter").stroke_color == "#ffdf00"
    window.canvas.undo()
    window.canvas.undo()
    assert window.canvas.annotations[1].width == 24
    # 객체의 실행 취소와 다음에 그릴 도구 설정은 독립적입니다.
    assert load_settings(settings_path()) == saved
    window.change_tool("highlighter")
    assert window.width_spin.value() == 10


def test_pasted_photo_remembers_opacity_without_changing_drawing_tools(window):
    window._load(image())
    window.change_tool("pen")
    window.opacity_spin.setValue(65)
    QApplication.clipboard().setImage(image("red"))
    window.paste_image()
    assert window.canvas.selected_item().opacity == 100
    window.opacity_spin.setValue(45)
    assert window.canvas.selected_item().opacity == 45
    assert load_settings(settings_path()).style_for("image").opacity == 45

    window.paste_image()
    assert window.canvas.selected_item().opacity == 45
    assert len(window.canvas.annotations) == 2
    assert load_settings(settings_path()).style_for("pen").opacity == 65
    window.canvas.undo()
    assert len(window.canvas.annotations) == 1
    assert window.canvas.annotations[0].opacity == 45
