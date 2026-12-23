# 소스 실행 및 배포

## 소스에서 실행

Python 3.11 이상과 ChromeOS Linux 환경이 필요합니다.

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

창 닫기 시 완전히 종료하려면 `chromeos-capture --no-background`로 실행하세요. 자동 실행 설정은 .deb 설치 앱에서 지원합니다.

설정: `~/.config/chromeos-capture/settings.json`

로그: `~/.local/state/chromeos-capture/logs/capture.log`

## 배포

1. `src/capture_app/__init__.py`의 버전과 Git 태그 버전을 맞추세요.
2. 변경 사항을 main에 병합하고 태그를 푸시하면 GitHub Actions에서 AMD64/ARM64용 .deb와 Release 초안을 생성합니다.
3. 설치 파일과 소스 목록, SHA-256 파일을 확인한 뒤 Release를 공개하세요.

GPLv3 소스 제공 조건에 따라 배포한 바이너리에 해당하는 소스 링크를 유지하고, 링크에서 구할 수 없는 경우 직접 제공해야 합니다. Qt 버전을 변경할 때는 `packaging/licenses/`의 관련 고지도 갱신하세요.

로컬 빌드 설정은 [배포 워크플로](../.github/workflows/chromeos-release.yml)를 참고하세요.
