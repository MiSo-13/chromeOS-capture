"""설치된 앱의 Linux 사용자 서비스 자동 실행 설정."""

import os
import shutil
import subprocess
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


def _systemctl(*args: str) -> subprocess.CompletedProcess:
    executable = shutil.which("systemctl")
    if executable is None:
        raise OSError("systemctl을 찾을 수 없습니다.")
    env = os.environ.copy()
    # PyInstaller의 라이브러리 경로가 시스템 명령에 영향을 주지 않게 합니다.
    if getattr(sys, "frozen", False):
        original = env.pop("LD_LIBRARY_PATH_ORIG", None)
        if original is None:
            env.pop("LD_LIBRARY_PATH", None)
        else:
            env["LD_LIBRARY_PATH"] = original
    env["LC_ALL"] = "C"
    return subprocess.run(
        [executable, "--user", *args], env=env, capture_output=True,
        text=True, timeout=5, check=False,
    )


def autostart_status() -> bool | None:
    if not _supported():
        return None
    try:
        result = _systemctl("is-enabled", SERVICE)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.stdout.strip() == "enabled":
        return True
    if result.stdout.strip() == "disabled":
        return False
    return None


def set_autostart(enabled: bool) -> None:
    if not _supported():
        raise OSError("설치된 ChromeOS Linux 앱에서만 자동 실행을 설정할 수 있습니다.")
    try:
        # 현재 프로세스는 그대로 두고 다음 Linux 시작에만 적용합니다.
        result = _systemctl("enable" if enabled else "disable", "--no-reload", SERVICE)
    except subprocess.TimeoutExpired as exc:
        raise OSError("자동 실행 설정 시간이 초과되었습니다.") from exc
    if result.returncode or autostart_status() is not enabled:
        raise OSError("자동 실행 설정을 변경하지 못했습니다. Linux 사용자 서비스를 확인하세요.")
