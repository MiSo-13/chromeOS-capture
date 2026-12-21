# 개발 및 배포

## 소스에서 실행

Python 3.11 이상이 필요합니다. ChromeOS Linux 터미널에서 실행합니다.

```bash
sudo apt update
sudo apt install -y python3 python3-venv libegl1 libgl1 libxkbcommon-x11-0 libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-render-util0 libxcb-xinerama0 libxcb-xkb1
git clone https://github.com/MiSo-13/chromeOS-capture.git
cd chromeOS-capture
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
chromeos-capture
```

PyCharm Stop, 터미널 Ctrl+C로 종료할 수 있습니다. 창 닫기 시에도 종료하려면 실행 인자에 `--no-background`를 추가하세요.
자동 실행은 .deb 설치 앱에서만 설정할 수 있습니다.
설정은 `~/.config/chromeos-capture/settings.json`, 로그는 `~/.local/state/chromeos-capture/logs/capture.log`에 저장됩니다. (XDG 경로 지정 시 해당 위치 사용)

## 테스트

```bash
pip install -e '.[test]'
QT_QPA_PLATFORM=offscreen python -m pytest
chromeos-capture --smoke-test
```

## 패키지 빌드

GitHub Actions에서 AMD64/ARM64용 설치 파일을 빌드합니다. 로컬 빌드는 Ubuntu 22.04 기준이며, Qt 시스템 의존성은 워크플로의 설치 명령을 참고하세요.

```bash
pip install -r requirements-build.txt
pip install --no-deps .
python -m PyInstaller --clean --noconfirm --onedir --name chromeos-capture --paths src src/capture_app/main.py
python scripts/build_deb.py
```

결과: `dist/deb/`의 설치 파일, 소스 목록 및 SHA-256 파일. 라이선스 원문은 설치 파일의 `/usr/share/doc/chromeos-capture/`에 포함됩니다.

자동 실행이 안 되면 `systemctl --user status chromeos-capture.service`를 확인하세요.

## 릴리즈

1. `src/capture_app/__init__.py`의 버전과 Git 태그 버전을 맞춥니다.
2. main에 병합하고 태그를 푸시합니다. (예: `git tag v0.1.1 && git push origin v0.1.1`)
3. 생성된 Release 초안의 설치 파일을 [실기기 점검](poc.md)하고 함께 생성된 소스 목록의 정확한 버전 및 소스 제공 여부를 확인한 뒤 공개합니다. GPLv3 소스 제공 조건에 따라 링크를 유지하고, 원본을 구할 수 없으면 직접 제공해야 합니다.

Qt 버전을 변경할 때는 `packaging/licenses/qt-6.7.3/`의 고지도 갱신하세요.
