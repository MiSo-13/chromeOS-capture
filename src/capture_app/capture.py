"""ChromeOS 공유 폴더에서 새 이미지의 쓰기 완료를 확인합니다."""

from pathlib import Path

Signature = tuple[int, int, int]


def signature(path: Path) -> Signature:
    stat = path.stat()
    return stat.st_ino, stat.st_size, stat.st_mtime_ns


class CaptureWatcher:
    def __init__(self, directory: Path):
        self.directory = directory
        self.seen = self._scan()
        self.previous: dict[Path, Signature] = {}

    def _scan(self) -> dict[Path, Signature]:
        result = {}
        for path in self.directory.iterdir():
            if path.suffix.lower() != ".png" or path.is_symlink():
                continue
            try:
                if path.is_file():
                    result[path] = signature(path)
            except OSError:
                continue
        return result

    def ready(self) -> list[tuple[Path, Signature]]:
        # 시작 전에 존재한 파일은 열지 않고 연속 두 번 동일한 파일만 전달합니다.
        current = self._scan()
        self.seen = {p: s for p, s in self.seen.items() if current.get(p) == s}
        ready = [(p, s) for p, s in current.items()
                 if s[1] > 0 and self.seen.get(p) != s and self.previous.get(p) == s]
        self.previous = current
        return sorted(ready, key=lambda entry: (entry[1][2], entry[0].name))

    def acknowledge(self, path: Path, value: Signature) -> None:
        self.seen[path] = value

    def cleanup(self, path: Path, value: Signature) -> bool:
        # 사용자가 지정한 폴더에서 가져온 동일 파일만 삭제합니다.
        if path.parent != self.directory or path.is_symlink():
            return False
        if self.seen.get(path) != value or signature(path) != value:
            return False
        path.unlink()
        return True
