"""캡처 파일 디코딩 및 읽기 실패 처리를 UI에서 분리합니다."""

from dataclasses import dataclass
from pathlib import Path

from PyQt6.QtGui import QImage, QImageReader

from capture_app.capture import CaptureWatcher, Signature, complete_png, signature
from capture_app.eventlog import event


@dataclass(frozen=True)
class ImportedCapture:
    path: Path
    version: Signature
    image: QImage

    def is_current(self) -> bool:
        try:
            return not self.path.is_symlink() and signature(self.path) == self.version
        except OSError:
            return False


def read_next_capture(watcher: CaptureWatcher,
                      ready: list[tuple[Path, Signature]]) -> ImportedCapture | None:
    """읽기 실패 파일은 기록하고 다음 정상 파일을 찾습니다."""
    for path, value in ready:
        image = QImage()
        try:
            if not path.is_symlink() and complete_png(path):
                reader = QImageReader(str(path), b"png")
                image = reader.read()
            if signature(path) != value:
                continue
        except OSError:
            image = QImage()
        if image.isNull():
            watcher.record_failure(path, value)
            event("capture.read_failed")
            continue
        return ImportedCapture(path, value, image)
    return None
