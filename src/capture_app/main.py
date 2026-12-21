"""프로그램 실행 진입점과 배포 파일 자체 검사."""

import argparse
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from capture_app import __version__
from capture_app.platform import configure_platform


def smoke_test(app) -> int:
    """별도 사용자 설정에 영향을 주지 않고 창과 렌더링을 검사합니다."""
    from PyQt6.QtGui import QColor, QImage
    from capture_app.export_options import FORMATS
    from capture_app.storage import export_image, read_image
    from capture_app.window import MainWindow

    previous_config = os.environ.get("XDG_CONFIG_HOME")
    try:
        with TemporaryDirectory(prefix="capture-smoke-") as config:
            os.environ["XDG_CONFIG_HOME"] = config
            window = MainWindow()
            try:
                image = QImage(32, 24, QImage.Format.Format_RGB32)
                image.fill(QColor("white"))
                # 일반 이미지 가져오기 경로를 사용해 저장 기준 상태도 함께 초기화합니다.
                if not window._load(image) or window.dirty:
                    raise RuntimeError("테스트 이미지 초기 상태가 올바르지 않습니다.")
                window.show()
                app.processEvents()
                if window.canvas.result().size() != image.size():
                    raise RuntimeError("이미지 렌더링 크기가 일치하지 않습니다.")
                if window.dirty:
                    raise RuntimeError("테스트 이미지가 변경된 상태입니다.")
                # 배포 파일에서 세 형식의 실제 저장 및 읽기를 검사합니다.
                for key, spec in FORMATS.items():
                    path = Path(config) / f"format-test{spec.extension}"
                    export_image(window.canvas.result(), path, key)
                    if read_image(path).size() != image.size():
                        raise RuntimeError(f"{spec.label} 저장 및 읽기 검사 실패")
                if not window.close():
                    raise RuntimeError("테스트 창을 닫지 못했습니다.")
                print("실행 검사 통과", flush=True)
            finally:
                # 검사 실패 시에도 확인 대화상자를 호출하지 않고 정리합니다.
                window.timer.stop()
                window.hide()
                window.deleteLater()
    finally:
        if previous_config is None:
            os.environ.pop("XDG_CONFIG_HOME", None)
        else:
            os.environ["XDG_CONFIG_HOME"] = previous_config
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ChromeOS Capture")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--smoke-test", action="store_true", help="실행 환경 자체 검사")
    parser.add_argument("--no-background", action="store_true", help="이번 실행에서는 창을 닫으면 종료")
    parser.add_argument("--autostart", action="store_true", help="Linux 시작 서비스에서 실행")
    parser.add_argument("--diagnose", action="store_true", help="GUI 없이 실행 환경 진단")
    args, qt_args = parser.parse_known_args(argv)
    if args.smoke_test:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    configure_platform()
    if args.autostart and not args.smoke_test and not args.diagnose:
        # 화면 환경 준비 전에 GUI를 실행하지 않습니다.
        if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
            print("자동 실행 실패: Linux 화면 환경이 준비되지 않았습니다.", file=sys.stderr)
            return 1
    if args.diagnose:
        from capture_app.diagnostics import environment_report
        print(environment_report(), flush=True)
        return 0

    from PyQt6.QtGui import QColor, QIcon
    from PyQt6.QtWidgets import QApplication
    from capture_app.window import MainWindow

    app = QApplication([sys.argv[0], *qt_args])
    app.setApplicationName("ChromeOS Capture")
    app.setApplicationVersion(__version__)
    app.setDesktopFileName("chromeos-capture")
    icon = QIcon.fromTheme("chromeos-capture")
    if icon.isNull():
        from capture_app.theme import tool_icon
        icon = tool_icon("capture", QColor("#4285f4"))
    app.setWindowIcon(icon)

    if args.smoke_test:
        return smoke_test(app)
    from capture_app.instance import SingleInstance
    from capture_app.shutdown import SignalShutdown
    from capture_app.eventlog import close_logging, configure_logging, event

    instance = SingleInstance()
    previous_hook = sys.excepthook
    try:
        if not instance.start():
            if args.autostart or instance.notify_existing():
                return 0
            print("기존 실행 중인 프로그램에 연결하지 못했습니다.", file=sys.stderr)
            return 1
        configure_logging()
        event("app.started")

        def handle_exception(kind, value, trace):
            event("app.unhandled_exception")
            previous_hook(kind, value, trace)

        sys.excepthook = handle_exception
        window = MainWindow()
        window.enable_system_integration(allow_background=not args.no_background)
        instance.activated.connect(window.activate_editor)
        if args.autostart and not args.no_background and window.settings.start_in_background:
            window.start_background()
        else:
            window.show()
        with SignalShutdown(window.shutdown_from_signal):
            result = app.exec()
        event("app.exited")
        return result
    except KeyboardInterrupt:
        event("app.exited")
        return 130
    except OSError as exc:
        event("app.start_failed")
        print(f"프로그램 실행 실패: {exc}", file=sys.stderr)
        return 1
    except Exception:
        event("app.unhandled_exception")
        raise
    finally:
        sys.excepthook = previous_hook
        try:
            instance.close()
        finally:
            close_logging()


if __name__ == "__main__":
    raise SystemExit(main())
