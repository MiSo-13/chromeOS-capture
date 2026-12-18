"""원본 파일을 덮어쓰지 않는 이미지 저장을 지원합니다."""

from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import QIODevice, QSaveFile
from PyQt6.QtGui import QImage


def next_filename(directory: Path, now: datetime | None = None) -> Path:
    stem = (now or datetime.now()).strftime("Screenshot_%Y%m%d_%H%M%S")
    path = directory / f"{stem}.png"
    number = 1
    while path.exists() or path.is_symlink():
        path = directory / f"{stem}_{number:02d}.png"
        number += 1
    return path


def export_png(image: QImage, path: Path) -> None:
    output = QSaveFile(str(path))
    if not output.open(QIODevice.OpenModeFlag.WriteOnly):
        raise OSError(output.errorString())
    if not image.save(output, "PNG"):
        output.cancelWriting()
        raise OSError("PNG 이미지 인코딩에 실패했습니다.")
    if not output.commit():
        raise OSError(output.errorString())
