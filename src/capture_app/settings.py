"""설정 파일과 사용자 저장 경로를 관리합니다."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from tempfile import NamedTemporaryFile

from capture_app.export_options import (
    DEFAULT_FILENAME_PATTERN, DEFAULT_FORMAT, DEFAULT_QUALITY, FORMATS, filename_stem,
)

STYLE_TOOLS = frozenset({"pen", "highlighter", "rectangle", "ellipse", "line", "arrow",
                         "text", "number", "check", "mosaic", "blur", "image"})
EDIT_TOOLS = (STYLE_TOOLS - {"image"}) | {"select", "crop", "redact"}


@dataclass(frozen=True)
class ToolStyle:
    stroke_color: str = "#ff3030"
    stroke_width: int = 3
    font_size: int = 18
    fill: bool = False
    opacity: int = 100
    effect_strength: int = 20


@dataclass
class Settings:
    watch_directory: str = ""
    save_directory: str = ""
    cleanup_imported: bool = False
    last_tool: str = "rectangle"
    stroke_color: str = "#ff3030"
    stroke_width: int = 3
    font_size: int = 18
    fill: bool = False
    opacity: int = 100
    effect_strength: int = 20
    theme: str = "system"
    auto_copy: bool = True
    auto_save: bool = False
    keep_running: bool = False
    start_in_background: bool = True
    save_format: str = DEFAULT_FORMAT
    jpg_quality: int = DEFAULT_QUALITY
    webp_quality: int = DEFAULT_QUALITY
    filename_pattern: str = DEFAULT_FILENAME_PATTERN
    tool_styles: dict[str, ToolStyle] = field(default_factory=dict)

    def style_for(self, tool: str) -> ToolStyle:
        if tool in self.tool_styles:
            return self.tool_styles[tool]
        if tool == "image":
            return ToolStyle()
        # 이전 버전의 공통 설정은 개별 설정이 없는 도구의 초기값으로 사용합니다.
        return ToolStyle(self.stroke_color, self.stroke_width, self.font_size,
                         self.fill, self.opacity, self.effect_strength)

    def set_tool_style(self, tool: str, **changes) -> bool:
        if tool not in STYLE_TOOLS:
            return False
        previous = self.style_for(tool)
        style = replace(previous, **changes)
        if style == previous:
            return False
        self.tool_styles = {**self.tool_styles, tool: style}
        return True

    def quality_for(self, image_format: str) -> int:
        if image_format == "jpg":
            return self.jpg_quality
        if image_format == "webp":
            return self.webp_quality
        return -1


def settings_path() -> Path:
    base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "chromeos-capture" / "settings.json"


def _read_style(data: dict, default: ToolStyle) -> ToolStyle:
    values = asdict(default)
    for key, value in values.items():
        if type(data.get(key)) is type(value):
            values[key] = data[key]
    color = values["stroke_color"]
    if len(color) != 7 or not color.startswith("#") or any(c not in "0123456789abcdefABCDEF" for c in color[1:]):
        values["stroke_color"] = default.stroke_color
    for key, minimum, maximum in (("stroke_width", 1, 40), ("font_size", 8, 100),
                                  ("opacity", 10, 100), ("effect_strength", 8, 64)):
        values[key] = max(minimum, min(maximum, values[key]))
    return ToolStyle(**values)


def load_settings(path: Path | None = None) -> Settings:
    path = path or settings_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeError):
        return Settings()
    if not isinstance(data, dict):
        return Settings()
    defaults = Settings()
    for key, default in asdict(defaults).items():
        if key == "tool_styles":
            continue
        value = data.get(key)
        if type(value) is type(default):
            setattr(defaults, key, value)
    if defaults.last_tool not in EDIT_TOOLS:
        defaults.last_tool = "rectangle"
    for key, value in asdict(_read_style(data, ToolStyle())).items():
        setattr(defaults, key, value)
    raw_styles = data.get("tool_styles")
    if isinstance(raw_styles, dict):
        for tool, values in raw_styles.items():
            if tool in STYLE_TOOLS and isinstance(values, dict):
                defaults.tool_styles[tool] = _read_style(values, defaults.style_for(tool))
    if defaults.theme not in {"system", "light", "dark"}:
        defaults.theme = "system"
    if defaults.save_format not in FORMATS:
        defaults.save_format = DEFAULT_FORMAT
    defaults.jpg_quality = max(1, min(100, defaults.jpg_quality))
    defaults.webp_quality = max(1, min(100, defaults.webp_quality))
    try:
        filename_stem(defaults.filename_pattern)
    except ValueError:
        defaults.filename_pattern = DEFAULT_FILENAME_PATTERN
    return defaults


def save_settings(settings: Settings, path: Path | None = None) -> None:
    path = path or settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        # 설정 저장 도중 중단되어도 기존 파일을 보존합니다.
        with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent,
                                delete=False) as stream:
            temp = Path(stream.name)
            json.dump(asdict(settings), stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        os.replace(temp, path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
