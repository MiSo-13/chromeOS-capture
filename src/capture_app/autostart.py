"""설치된 앱의 Linux 사용자 서비스 자동 실행 설정."""

import os
import shutil
import sys
from pathlib import Path

from capture_app.platform import is_chromeos_linux


SERVICE = "chromeos-capture.service"
UNIT_PATH = Path("/usr/lib/systemd/user") / SERVICE
INSTALLED_EXECUTABLE = Path("/opt/chromeos-capture/chromeos-capture")


def _supported() -> bool:
    # 소스 실행이나 임시 빌드에서는 설치된 앱의 시작 설정을 바꾸지 않습니다.
    return (
        is_chromeos_linux()
        and bool(getattr(sys, "frozen", False))
        and Path(sys.executable).resolve() == INSTALLED_EXECUTABLE
        and UNIT_PATH.is_file()
        and shutil.which("systemctl") is not None
    )


def _user_unit_dir() -> Path:
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    if not config.is_absolute():
        config = Path.home() / ".config"
    return config / "systemd/user"


def _startup_link() -> Path:
    return _user_unit_dir() / "default.target.wants" / SERVICE


def autostart_status() -> bool | None:
    if not _supported():
        return None
    try:
        # 사용자 지정 서비스 또는 마스크가 있으면 덮어쓰지 않습니다.
        override = _user_unit_dir() / SERVICE
        if override.is_symlink() or override.exists():
            return None
        link = _startup_link()
        if link.is_symlink():
            return True if link.resolve() == UNIT_PATH.resolve() else None
        if link.exists():
            return None
        return False
    except (OSError, RuntimeError):
        return None


def set_autostart(enabled: bool) -> None:
    current = autostart_status()
    if current is None:
        raise OSError("자동 실행 설정을 확인할 수 없습니다. Linux 사용자 서비스를 확인하세요.")
    if current == enabled:
        return

    # systemctl enable과 같은 사용자 서비스 링크입니다.
    # 현재 서비스는 재시작하지 않고 다음 Linux 시작 때 적용합니다.
    link = _startup_link()
    if enabled:
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(UNIT_PATH)
    else:
        link.unlink()
