"""Qt 초기화 전에 ChromeOS Linux 환경을 설정합니다."""

import os
from pathlib import Path


def is_chromeos_linux() -> bool:
    return bool(
        os.environ.get("SOMMELIER_VERSION")
        or os.environ.get("CROS_USER_ID_HASH")
        or Path("/mnt/chromeos").exists()
        or Path("/opt/google/cros-containers").exists()
    )


def configure_platform() -> None:
    if is_chromeos_linux() and os.environ.get("DISPLAY"):
        # 기존 프로젝트와 동일하게 X11 및 IBus를 우선 사용합니다.
        os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
        os.environ.setdefault("QT_IM_MODULE", "ibus")
        os.environ.setdefault("XMODIFIERS", "@im=ibus")
        os.environ.setdefault("GTK_IM_MODULE", "ibus")
