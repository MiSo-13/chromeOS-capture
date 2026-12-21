"""저장 형식과 자동 파일명 규칙."""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import re


@dataclass(frozen=True)
class ExportFormat:
    label: str
    codec: bytes
    extensions: tuple[str, ...]

    @property
    def extension(self) -> str:
        return self.extensions[0]

    @property
    def file_filter(self) -> str:
        return f"{self.label} ({' '.join('*' + ext for ext in self.extensions)})"


FORMATS = {
    "png": ExportFormat("PNG", b"png", (".png",)),
    "jpg": ExportFormat("JPG", b"jpeg", (".jpg", ".jpeg")),
    "webp": ExportFormat("WebP", b"webp", (".webp",)),
}
DEFAULT_FORMAT = "png"
DEFAULT_QUALITY = 90
DEFAULT_FILENAME_PATTERN = "Screenshot_{date}_{time}"
_FILENAME_TOKENS = {
    "date": "%Y%m%d", "time": "%H%M%S",
    "year": "%Y", "month": "%m", "day": "%d",
    "hour": "%H", "minute": "%M", "second": "%S",
}
_RESERVED_NAMES = {"CON", "PRN", "AUX", "NUL"} | {
    f"{prefix}{number}" for prefix in ("COM", "LPT") for number in range(1, 10)
}


def filename_stem(pattern: str, now: datetime | None = None) -> str:
    """알려진 날짜·시간 변수만 치환하고 단일 파일명으로 제한합니다."""
    now = now or datetime.now()

    def substitute(match):
        token = match.group(1)
        if token not in _FILENAME_TOKENS:
            raise ValueError("지원하지 않는 파일명 변수입니다.")
        return now.strftime(_FILENAME_TOKENS[token])

    stem = re.sub(r"\{([^{}]*)\}", substitute, pattern)
    if (not stem or stem != stem.strip() or stem.endswith(".")
            or any(char in '<>:"/\\|?*{}' or ord(char) < 32 or ord(char) == 127 for char in stem)
            or stem.split(".", 1)[0].upper() in _RESERVED_NAMES):
        raise ValueError("파일명에 사용할 수 없는 문자가 있거나 이름이 비어 있습니다.")
    if any(stem.lower().endswith(ext) for spec in FORMATS.values() for ext in spec.extensions):
        raise ValueError("파일 확장자는 자동으로 붙습니다. 이름에서 확장자를 빼 주세요.")
    try:
        if len(stem.encode("utf-8")) > 200:
            raise ValueError("파일명이 너무 깁니다.")
    except UnicodeError as exc:
        raise ValueError("파일명에 사용할 수 없는 문자가 있습니다.") from exc
    return stem


def format_from_path(path: Path) -> str | None:
    suffix = path.suffix.lower()
    return next((key for key, spec in FORMATS.items() if suffix in spec.extensions), None)


def format_path(path: Path, image_format: str) -> Path:
    """선택한 저장 형식과 확장자를 맞춥니다. 다른 일반 점 문자는 보존합니다."""
    if image_format not in FORMATS:
        raise ValueError("지원하지 않는 저장 형식입니다.")
    spec = FORMATS[image_format]
    if path.suffix.lower() in spec.extensions:
        return path
    if format_from_path(path) is not None:
        return path.with_suffix(spec.extension)
    return path.with_name(path.name + spec.extension)
