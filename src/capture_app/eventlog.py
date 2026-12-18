"""민감한 내용을 제외한 고정 이벤트 코드만 로컬에 기록합니다."""

from __future__ import annotations

import logging
import os
import re
import stat
from logging.handlers import RotatingFileHandler
from pathlib import Path

EVENTS = frozenset({
    "app.started", "app.exited", "app.start_failed", "app.unhandled_exception",
    "capture.disconnected", "capture.watching", "capture.access_error",
    "capture.read_failed", "capture.imported", "capture.cleanup_failed",
    "capture.retry", "clipboard.copy_failed", "clipboard.copy_requested",
    "clipboard.paste_empty", "save.completed", "save.failed",
    "autosave.completed", "autosave.failed", "settings.write_failed",
    "diagnostics.sample_copied", "diagnostics.sample_matched", "diagnostics.sample_mismatch",
})
LOGGER = logging.getLogger("capture_app.events")
LOGGER.propagate = False
LOGGER.setLevel(logging.INFO)
LOGGER.addHandler(logging.NullHandler())


def log_directory() -> Path:
    root = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
    return root / "chromeos-capture" / "logs"


class QuietRotatingHandler(RotatingFileHandler):
    def handleError(self, record):
        # 로그 쓰기 실패 자체가 캡처나 저장 기능을 중단시키지 않습니다.
        pass


def configure_logging(directory: Path | None = None) -> bool:
    directory = directory if directory is not None else log_directory()
    close_logging()
    try:
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        info = directory.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            return False
        path = directory / "capture.log"
        if path.is_symlink():
            return False
        handler = QuietRotatingHandler(path, maxBytes=256 * 1024, backupCount=2,
                                       encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(message)s",
                                               datefmt="%Y-%m-%dT%H:%M:%S"))
        LOGGER.addHandler(handler)
        return True
    except OSError:
        return False


def close_logging() -> None:
    for handler in list(LOGGER.handlers):
        if not isinstance(handler, logging.NullHandler):
            LOGGER.removeHandler(handler)
            handler.close()


def event(code: str) -> None:
    # 예외 문자열, 파일 경로, 이미지, 클립보드 및 입력 텍스트를 받지 않습니다.
    if code in EVENTS:
        LOGGER.info(code)


def recent_events(directory: Path | None = None, limit: int = 30) -> list[str]:
    directory = directory if directory is not None else log_directory()
    path = directory / "capture.log"
    try:
        if path.is_symlink():
            return []
        with path.open("rb") as stream:
            stream.seek(max(0, path.stat().st_size - 32768))
            lines = stream.read(32768).decode("utf-8", errors="replace").splitlines()
    except OSError:
        return []
    # 보고서에는 이 프로그램에서 정의한 이벤트와 시각만 포함합니다.
    result = []
    for line in lines:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2} [a-z_.]+", line):
            if line.split(" ", 1)[1] in EVENTS:
                result.append(line)
    return result[-max(1, min(100, limit)):]


def logging_status() -> str:
    if any(isinstance(handler, RotatingFileHandler) for handler in LOGGER.handlers):
        return "사용 중"
    return "비활성 또는 접근 불가"
