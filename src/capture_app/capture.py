"""ChromeOS 공유 폴더에서 새 이미지의 쓰기 완료를 확인합니다."""

import os
from pathlib import Path
from stat import S_ISREG

Signature = tuple[int, int, int]
PNG_HEADER = b"\x89PNG\r\n\x1a\n"
PNG_END = b"\x00\x00\x00\x00IEND\xaeB\x60\x82"
MAX_READ_FAILURES = 3


def signature(path: Path) -> Signature:
    stat = path.stat()
    return stat.st_ino, stat.st_size, stat.st_mtime_ns


def complete_png(path: Path) -> bool:
    """쓰기 중인 PNG의 헤더와 마지막 IEND 청크를 검사합니다."""
    with path.open("rb") as stream:
        if stream.read(len(PNG_HEADER)) != PNG_HEADER:
            return False
        if stream.seek(0, os.SEEK_END) < len(PNG_HEADER) + len(PNG_END):
            return False
        stream.seek(-len(PNG_END), os.SEEK_END)
        return stream.read() == PNG_END


class CaptureWatcher:
    def __init__(self, directory: Path):
        self.directory = directory
        self.seen = self._scan()
        self.previous: dict[Path, Signature] = {}
        self.failures: dict[Path, tuple[Signature, int]] = {}

    def _scan(self) -> dict[Path, Signature]:
        result = {}
        # scandir의 메타데이터를 재사용하여 PNG마다 중복 stat 호출을 피합니다.
        with os.scandir(self.directory) as entries:
            for entry in entries:
                if not entry.name.lower().endswith(".png"):
                    continue
                try:
                    info = entry.stat(follow_symlinks=False)
                    if S_ISREG(info.st_mode):
                        result[Path(entry.path)] = info.st_ino, info.st_size, info.st_mtime_ns
                except OSError:
                    continue
        return result

    def ready(self) -> list[tuple[Path, Signature]]:
        # 시작 전에 존재한 파일은 열지 않고 연속 두 번 동일한 파일만 전달합니다.
        current = self._scan()
        self.seen = {p: s for p, s in self.seen.items() if current.get(p) == s}
        # 변경되거나 사라진 파일의 실패 기록은 해제해 다시 가져올 수 있게 합니다.
        self.failures = {p: failure for p, failure in self.failures.items()
                         if current.get(p) == failure[0]}
        ready = [(p, s) for p, s in current.items()
                 if s[1] > 0 and self.seen.get(p) != s and self.previous.get(p) == s
                 and self.failures.get(p, (s, 0))[1] < MAX_READ_FAILURES]
        self.previous = current
        return sorted(ready, key=lambda entry: (entry[1][2], entry[0].name))

    @property
    def skipped_count(self) -> int:
        return sum(count >= MAX_READ_FAILURES for _, count in self.failures.values())

    def record_failure(self, path: Path, value: Signature) -> None:
        previous, count = self.failures.get(path, (value, 0))
        self.failures[path] = value, (count + 1 if previous == value else 1)

    def retry_failed(self) -> None:
        self.failures.clear()

    def acknowledge(self, path: Path, value: Signature) -> None:
        self.seen[path] = value
        self.failures.pop(path, None)

    def cleanup(self, path: Path, value: Signature) -> bool:
        # 사용자가 지정한 폴더에서 가져온 동일 파일만 삭제합니다.
        if path.parent != self.directory or path.is_symlink():
            return False
        if self.seen.get(path) != value or signature(path) != value:
            return False
        path.unlink()
        return True
