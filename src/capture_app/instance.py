"""Linux 사용자별 단일 실행과 기존 편집기 활성화를 관리합니다."""

from __future__ import annotations

import fcntl
import os
import stat
import time
from pathlib import Path

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtNetwork import QLocalServer, QLocalSocket


def runtime_directory() -> Path:
    base = Path(os.environ.get("XDG_RUNTIME_DIR") or "/tmp")
    directory = base / f"chromeos-capture-{os.getuid()}"
    # Unix 소켓 경로 길이 제한을 넘지 않도록 짧은 경로를 사용합니다.
    if not directory.is_absolute() or len(os.fsencode(directory / "app.sock")) > 100:
        directory = Path("/tmp") / f"chromeos-capture-{os.getuid()}"
    return directory


class SingleInstance(QObject):
    activated = pyqtSignal()

    def __init__(self, directory: Path | None = None):
        super().__init__()
        self.directory = directory or runtime_directory()
        self.socket_path = str(self.directory / "app.sock")
        self.lock_fd: int | None = None
        self.server = QLocalServer(self)
        self.server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self.server.newConnection.connect(self._accept)

    def start(self) -> bool:
        if self.lock_fd is not None:
            return True
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        info = self.directory.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise OSError("단일 실행 디렉터리의 소유권 또는 접근 권한이 올바르지 않습니다.")
        fd = os.open(self.directory / "instance.lock",
                     os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(fd)
            return False
        except OSError:
            os.close(fd)
            raise
        self.lock_fd = fd
        try:
            # 잠금을 가진 프로세스만 비정상 종료 후 남은 소켓을 정리합니다.
            QLocalServer.removeServer(self.socket_path)
            if not self.server.listen(self.socket_path):
                raise OSError(self.server.errorString())
        except Exception:
            self.close()
            raise
        return True

    def notify_existing(self, timeout: float = 2.0) -> bool:
        deadline = time.monotonic() + timeout
        # 첫 프로세스가 잠금을 획득하고 소켓을 여는 짧은 구간을 허용합니다.
        while time.monotonic() < deadline:
            socket = QLocalSocket()
            socket.connectToServer(self.socket_path)
            if (socket.state() == QLocalSocket.LocalSocketState.ConnectedState
                    or socket.waitForConnected(100)):
                socket.abort()
                return True
            socket.abort()
            time.sleep(0.05)
        return False

    def _accept(self):
        while self.server.hasPendingConnections():
            socket = self.server.nextPendingConnection()
            if socket is not None:
                socket.abort()
                socket.deleteLater()
                self.activated.emit()

    def close(self):
        if self.lock_fd is None:
            return
        self.server.close()
        QLocalServer.removeServer(self.socket_path)
        # 파일 자체는 제거하지 않아 다른 프로세스가 다른 inode를 잠그는 경쟁을 방지합니다.
        os.close(self.lock_fd)
        self.lock_fd = None
