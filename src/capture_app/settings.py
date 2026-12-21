"""설정 파일과 사용자 저장 경로를 관리합니다."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile

from capture_app.export_options import (
    DEFAULT_FILENAME_PATTERN, DEFAULT_FORMAT, DEFAULT_QUALITY, FORMATS, filename_stem,
)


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

    def quality_for(self, image_format: str) -> int:
        if image_format == "jpg":
            return self.jpg_quality
        if image_format == "webp":
            return self.webp_quality
        return -1


def settings_path() -> Path:
    base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "chromeos-capture" / "settings.json"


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
        value = data.get(key)
        if type(value) is type(default):
            setattr(defaults, key, value)
    if defaults.last_tool not in {"select", "pen", "highlighter", "rectangle", "ellipse", "line", "arrow", "text", "number", "check", "crop", "mosaic", "blur", "redact"}:
        defaults.last_tool = "rectangle"
    if len(defaults.stroke_color) != 7 or not defaults.stroke_color.startswith("#") or any(c not in "0123456789abcdefABCDEF" for c in defaults.stroke_color[1:]):
        defaults.stroke_color = "#ff3030"
    defaults.stroke_width = max(1, min(40, defaults.stroke_width))
    defaults.font_size = max(8, min(100, defaults.font_size))
    defaults.opacity = max(10, min(100, defaults.opacity))
    defaults.effect_strength = max(8, min(64, defaults.effect_strength))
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
