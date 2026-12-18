"""설정 파일과 사용자 저장 경로를 관리합니다."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile


@dataclass
class Settings:
    watch_directory: str = ""
    save_directory: str = ""
    cleanup_imported: bool = False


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
