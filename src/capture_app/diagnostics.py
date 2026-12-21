"""환경 진단 보고서를 생성합니다. 네트워크나 실제 이미지 내용은 조회하지 않습니다."""

from __future__ import annotations

import os
import platform
import shutil
import sys
from pathlib import Path

from capture_app import __version__
from capture_app.autostart import autostart_status
from capture_app.eventlog import logging_status, recent_events
from capture_app.platform import is_chromeos_linux
from capture_app.settings import Settings, load_settings


def present(value: bool) -> str:
    return "있음" if value else "없음"


def folder_status(value: str, *, writable: bool = False) -> str:
    if not value:
        return "미설정"
    try:
        path = Path(value)
        if not path.is_dir():
            return "접근 불가"
        mode = os.W_OK | os.X_OK if writable else os.R_OK | os.X_OK
        return "접근 가능" if os.access(path, mode) else "권한 부족"
    except OSError:
        return "접근 불가"


def input_method(name: str) -> str:
    value = os.environ.get(name, "")
    if not value:
        return "미설정"
    # 임의 환경 변수 값에는 사용자 정보가 들어갈 수 있어 그대로 표시하지 않습니다.
    if value in {"ibus", "fcitx", "fcitx5", "xim", "@im=ibus", "@im=fcitx"}:
        return value
    return "기타 설정"


def environment_report(settings: Settings | None = None, *, gui=False) -> str:
    settings = settings if settings is not None else load_settings()
    requested = os.environ.get("QT_QPA_PLATFORM", "")
    backend_hint = requested if requested in {"xcb", "wayland", "wayland-egl", "offscreen", "minimal"} else ("기타 설정" if requested else "자동 선택")
    autostart = autostart_status()
    lines = [
        "ChromeOS Capture 환경 진단",
        f"앱 버전: {__version__}",
        f"Python: {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        f"아키텍처: {platform.machine() if platform.machine() in {'x86_64', 'aarch64', 'arm64', 'i686'} else '기타'}",
        f"ChromeOS Linux 감지: {present(is_chromeos_linux())}",
        f"배포 실행 파일: {present(bool(getattr(sys, 'frozen', False)))}",
        f"X11 DISPLAY: {present(bool(os.environ.get('DISPLAY')))}",
        f"Wayland 환경 변수: {present(bool(os.environ.get('WAYLAND_DISPLAY')))}",
        f"Qt 플랫폼 설정: {backend_hint}",
        f"D-Bus 세션 환경 변수: {present(bool(os.environ.get('DBUS_SESSION_BUS_ADDRESS')))}",
        f"IBus 실행 파일: {present(bool(shutil.which('ibus')))}",
        f"QT_IM_MODULE: {input_method('QT_IM_MODULE')}",
        f"XMODIFIERS: {input_method('XMODIFIERS')}",
        f"GTK_IM_MODULE: {input_method('GTK_IM_MODULE')}",
        f"ChromeOS 공유 경로: {present(Path('/mnt/chromeos').is_dir())}",
        f"캡처 폴더: {folder_status(settings.watch_directory)}",
        f"저장 폴더: {folder_status(settings.save_directory, writable=True)}",
        f"자동 복사: {'켜짐' if settings.auto_copy else '꺼짐'}",
        f"자동 저장: {'켜짐' if settings.auto_save else '꺼짐'}",
        f"원본 삭제: {'켜짐' if settings.cleanup_imported else '꺼짐'}",
        f"자동 실행: {'확인 불가' if autostart is None else ('켜짐' if autostart else '꺼짐')}",
        f"자동 실행 시 백그라운드: {'켜짐' if settings.start_in_background else '꺼짐'}",
        f"백그라운드: {'켜짐' if settings.keep_running else '꺼짐'}",
    ]
    try:
        from PyQt6.QtCore import PYQT_VERSION_STR, QLibraryInfo, qVersion
        lines.extend([f"PyQt: {PYQT_VERSION_STR}", f"Qt: {qVersion()}"])
        plugins = Path(QLibraryInfo.path(QLibraryInfo.LibraryPath.PluginsPath))
        lines.append(f"Qt X11 플러그인 파일: {present((plugins / 'platforms/libqxcb.so').is_file())}")
        lines.append(f"Qt IBus 플러그인 파일: {present((plugins / 'platforminputcontexts/libibusplatforminputcontextplugin.so').is_file())}")
    except (ImportError, OSError):
        lines.append("Qt 모듈: 불러오기 실패")
    if gui:
        from PyQt6.QtGui import QGuiApplication
        from PyQt6.QtWidgets import QSystemTrayIcon
        backend = QGuiApplication.platformName()
        lines.append(f"Qt 플랫폼: {backend if backend in {'xcb', 'wayland', 'wayland-egl', 'offscreen', 'minimal'} else '기타'}")
        lines.append(f"시스템 트레이: {present(QSystemTrayIcon.isSystemTrayAvailable())}")
        screens = QGuiApplication.screens()
        lines.append(f"화면 수: {len(screens)}")
        for index, screen in enumerate(screens, 1):
            size = screen.size()
            lines.append(f"화면 {index}: {size.width()} × {size.height()} (논리 픽셀), DPR {screen.devicePixelRatio():.2f}")
    else:
        lines.append("Qt 플랫폼/화면/트레이: 앱에서 확인")
    lines.append("한글 입력 및 클립보드: 직접 확인 필요")
    return "\n".join(lines)


def diagnostic_report(settings: Settings, watch_state: str, clipboard_state: str) -> str:
    return "\n".join([
        environment_report(settings, gui=True),
        f"캡처 감지: {watch_state}",
        f"클립보드 샘플 검사: {clipboard_state}",
        f"이벤트 로그: {logging_status()}",
        "",
        "최근 기록 (개인 정보 제외)",
        * (recent_events() or ["기록 없음"]),
    ])
