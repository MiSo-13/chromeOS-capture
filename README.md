# ChromeOS Capture

ChromeOS의 기본 캡처 기능과 연동하는 PyQt6 이미지 편집기입니다. 스마트폰용 앱이 아니며 ChromeOS Linux 개발 환경을 대상으로 합니다.

## 초기 버전 (0.1.0)

- 이미지 파일 열기 / 클립보드 이미지 붙여넣기
- 펜, 형광펜, 사각형, 타원, 직선, 화살표, 텍스트
- 색상 팔레트, 굵기, 글자 크기, 채우기, 불투명도, 화면 맞춤 및 Ctrl+휠 확대
- 선택 도구로 주석 이동/삭제, 사각형·타원의 오른쪽 아래 핸들로 크기 조정, 텍스트 더블클릭 수정
- 도형 추가/이동/크기/속성/삭제 실행 취소 및 다시 실행, 마지막 도구와 속성 기억
- 원본을 유지하는 영역 자르기, 모자이크, 블러, 불투명 검은색 가리기, 클릭으로 순차 번호 표시
- 원본과 주석을 분리하고 복사/PNG 저장 시 최종 픽셀만 내보내기
- 최초 저장 폴더 선택 후 기억, 다른 이름으로 저장, 파일명 충돌 방지
- 캡처 전용 공유 폴더의 새 PNG 감지 및 클립보드 복사

- 아이콘 중심 도구 모음, 도구별 속성, 빈 화면 안내 및 확대·축소 컨트롤
- 시스템 기본 / 라이트 / 다크 테마, 통합 설정 화면, 캡처 자동 저장 및 자동 복사 옵션

## ChromeOS 설치 파일

[GitHub Releases](https://github.com/MiSo-13/chromeOS-capture/releases)에서 CPU에 맞는 `.deb` 파일을 다운로드합니다. 정식 릴리즈 전에는 [Actions](https://github.com/MiSo-13/chromeOS-capture/actions)의 성공한 설치 패키지 작업에서 artifact를 내려받아 압축을 풀 수 있습니다(로그인 필요).

| CPU | 설치 파일 |
| --- | --- |
| Intel / AMD | `chromeos-capture_0.1.0_amd64.deb` |
| ARM64 | `chromeos-capture_0.1.0_arm64.deb` |

Linux 터미널에서 `dpkg --print-architecture`로 확인한 뒤 파일을 Linux 파일 폴더에 복사하고 설치합니다.

```bash
sudo apt update
sudo apt install ./chromeos-capture_0.1.0_amd64.deb
```

ARM64 환경에서는 파일명의 amd64를 arm64로 바꿉니다. 설치 후 앱 런처의 Linux 앱 → ChromeOS 캡처에서 실행합니다. 제거는 `sudo apt remove chromeos-capture`이며 사용자 설정과 저장된 이미지는 유지됩니다. Shelf에 앱을 고정하면 ChromeOS 기본 앱 활성화 단축키를 사용할 수 있습니다.

## 소스에서 설치 및 실행

ChromeOS 설정에서 Linux 개발 환경을 활성화합니다. Linux 터미널에서 다음 명령을 실행합니다.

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

Python 3.11 이상을 사용합니다. Qt 의존성 및 ARM64 설치 가능 여부는 기기에서 확인해야 합니다.

## ChromeOS 캡처 연동

1. ChromeOS 파일 앱에서 캡처 전용 폴더를 만들고 Linux와 공유합니다.
2. Ctrl+Shift+창 표시 키로 ChromeOS 캡처 모드를 열고 설정에서 해당 폴더를 저장 위치로 지정합니다.
3. 앱의 설정 → 캡처 전용 폴더에서 /mnt/chromeos 아래에 노출된 공유 폴더를 선택합니다.
4. 앱 실행 중 ChromeOS 기본 단축키로 캡처하면 새 PNG를 감지합니다. 폴더 지정 이전의 파일은 자동으로 가져오지 않습니다.
5. 자동 연동이 되지 않는 경우 앱을 활성화하고 Ctrl+V로 이미지 붙여넣기를 시도할 수 있습니다.

캡처 원본은 ChromeOS가 파일로 생성합니다. 기본값은 클립보드 우선이며 앱 자체는 Ctrl+S 또는 다른 이름으로 저장할 때만 최종 PNG를 생성합니다. 설정에서 자동 저장을 활성화하면 새 캡처 원본을 지정된 저장 폴더에 별도 PNG로 생성합니다. 편집 후 이미지는 직접 저장해야 합니다. 자동 저장 실패 시 캡처 원본을 삭제하지 않습니다. 자동 복사와 자동 저장을 모두 끈 경우에도 원본 삭제를 제한합니다. 원본 삭제는 기본 비활성화되어 있으며 전용 폴더의 '가져온 캡처 전용 폴더의 원본 삭제'를 명시적으로 활성화한 경우에만 가져온 PNG를 삭제합니다. 저장 폴더와 캡처 폴더는 서로 다르게 지정하세요.

편집 중인 주석이 있으면 새 캡처 자동 가져오기는 현재 작업을 저장할 때까지 대기합니다. 저장하지 않고 넘어가려면 복사 후 '다음 캡처' 버튼을 선택하고 편집 내용 폐기에 동의하세요. 앱은 실행 중에만 폴더를 감지하므로 창을 최소화하여 사용하세요.

## 자르기 및 민감 정보 가리기

- 자르기: 남길 영역을 드래그하면 즉시 적용됩니다. Ctrl+Z/Ctrl+Y로 이전 영역을 복원하거나 다시 적용할 수 있습니다. 원본과 기존 주석 좌표는 유지됩니다.
- 모자이크/블러: 영역을 드래그하고 효과 강도를 조절합니다. 효과는 앞서 그린 주석에도 적용되며 드래그를 놓을 때 합성됩니다. 블러는 축소·확대 기반의 부드러운 효과입니다.
- 검은색 가리기: 영역을 불투명한 검은색으로 덮습니다. 색상 및 불투명도 설정과 무관하게 동작합니다. 계정, 토큰 등 민감 정보에는 모자이크나 블러가 아닌 검은색 가리기를 사용하세요. 가려진 픽셀만 복사/저장되지만 편집 중 원본, ChromeOS의 기존 캡처 파일 및 이전 클립보드 기록은 남아 있을 수 있습니다. 드래그가 진행 중인 상태에서는 복사 및 저장을 제한합니다.
- 번호: 클릭할 때마다 현재 문서의 가장 큰 번호 다음 값을 표시합니다. 기존 번호는 삭제 후에도 자동 재정렬되지 않습니다.

## 단축키

| 단축키 | 기능 |
| --- | --- |
| Ctrl+Shift+창 표시 | ChromeOS 캡처 |
| Ctrl+N | 캡처 방법 안내 |
| Ctrl+O / Ctrl+V | 이미지 열기 / 붙여넣기 |
| Ctrl+C | 편집 이미지 복사 |
| Ctrl+S / Ctrl+Shift+S | 저장 / 다른 이름으로 저장 |
| Ctrl+Z / Ctrl+Y | 실행 취소 / 다시 실행 |
| Delete | 선택된 주석 삭제 |
| Esc | 진행 중인 드래그 취소 |
| Ctrl+- / Ctrl+= | 축소 / 확대 |
| Ctrl+0 / Ctrl+1 | 화면 맞춤 / 실제 크기 |
| Ctrl+, | 환경 설정 |

## 설정 및 데이터

설정 화면에서 캡처 및 저장 폴더, 자동 복사(기본 켜짐), 자동 저장(기본 꺼짐), 원본 정리(기본 꺼짐)와 테마를 변경할 수 있습니다. 시스템 테마는 앱 시작 시 Qt 기본 팔레트를 따릅니다. 자동 저장은 원본을 기록하므로 민감 정보가 있다면 사용하지 않거나 저장된 원본을 별도로 관리하세요.

설정은 XDG_CONFIG_HOME 또는 ~/.config 아래 chromeos-capture/settings.json에 저장됩니다. 앱은 서버에 이미지를 전송하지 않습니다.

## 테스트

```bash
pip install -e '.[test]'
QT_QPA_PLATFORM=offscreen python -m pytest
```

## 제한 사항 및 후속 작업

현재는 ChromeOS 실제 기기에서 검증하기 위한 초기 버전입니다. 호스트 화면 직접 캡처, 임의의 전역 단축키, 창 자동 활성화 보장, 앱 종료 뒤 클립보드 유지, 한글 IME, 멀티 모니터 및 ARM64는 검증되지 않았습니다. 앱에서 ChromeOS 캡처 기능을 직접 호출하지는 않습니다. 단일 인스턴스 및 모든 도형의 개별 크기 조정은 후속 개발 범위입니다. .deb 패키징은 구성했지만 실제 ChromeOS에서 설치 검증이 필요합니다.

패키지 빌드 및 릴리즈 절차는 [배포 문서](docs/release.md)를 참고하세요.

기기 검증은 [PoC 체크리스트](docs/poc.md)를 참고하세요.
