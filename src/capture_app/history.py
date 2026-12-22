"""실행 중에만 이미지와 편집 이력을 보관합니다."""

from dataclasses import dataclass

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QImage

from capture_app.editor import CanvasDocument, DocumentState

THUMBNAIL_SIZE = QSize(100, 64)
MAX_IMAGES = 20
MAX_SOURCE_BYTES = 256 * 1024 * 1024


@dataclass(eq=False)
class HistoryEntry:
    label: str
    document: CanvasDocument
    saved_state: DocumentState
    thumbnail: QImage

    @property
    def dirty(self) -> bool:
        return self.document.state != self.saved_state

    @property
    def source_bytes(self) -> int:
        # 이동/크기 조절 이력에서 같은 사진을 공유하므로 중복해서 계산하지 않습니다.
        images = {}
        for state in (self.document.state, self.saved_state, *self.document.undo_items, *self.document.redo_items):
            for item in state.annotations:
                if item.image is not None:
                    images[item.image.cacheKey()] = item.image.sizeInBytes()
        return self.document.source.sizeInBytes() + sum(images.values())


class CaptureHistory:
    def __init__(self, max_images=MAX_IMAGES, max_source_bytes=MAX_SOURCE_BYTES):
        self.entries: list[HistoryEntry] = []
        self.max_images = max_images
        self.max_source_bytes = max_source_bytes
        self.sequence = 0

    def _remaining_for(self, source_bytes: int) -> list[HistoryEntry] | None:
        remaining = self.entries.copy()
        total = sum(entry.source_bytes for entry in remaining)
        # 오래된 미편집/저장된 이미지부터 정리합니다. 단일 대용량 이미지는 허용합니다.
        # 공간이 부족해도 미저장 편집 내용이나 기존 목록의 일부를 잃지 않게 합니다.
        while remaining and (len(remaining) >= self.max_images
                             or total + source_bytes > self.max_source_bytes):
            index = next((i for i, entry in enumerate(remaining) if not entry.dirty), None)
            if index is None:
                return None
            total -= remaining.pop(index).source_bytes
        return remaining

    def can_accept(self, source_bytes: int) -> bool:
        return self._remaining_for(source_bytes) is not None

    def can_add_overlay(self, image: QImage) -> bool:
        return sum(entry.source_bytes for entry in self.entries) + image.sizeInBytes() <= self.max_source_bytes

    def append(self, image: QImage, label: str) -> HistoryEntry | None:
        if image.isNull():
            return None
        remaining = self._remaining_for(image.sizeInBytes())
        if remaining is None:
            return None
        document = CanvasDocument.new(image)
        thumbnail = document.source.scaled(THUMBNAIL_SIZE, Qt.AspectRatioMode.KeepAspectRatio,
                                           Qt.TransformationMode.SmoothTransformation)
        self.sequence += 1
        entry = HistoryEntry(f"{label} {self.sequence}", document, document.state, thumbnail)
        self.entries[:] = [*remaining, entry]
        return entry
