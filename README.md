# ChromeOS Capture

ChromeOS 기본 캡처로 찍은 이미지를 바로 편집하고 복사할 수 있는 Linux 앱입니다.

- 펜, 도형, 텍스트, 번호, 체크, 자르기, 모자이크 등 이미지 편집
- PNG / JPG / WebP 저장, JPG·WebP 품질 설정
- 캡처 자동 복사 및 저장

## 설치

ChromeOS 설정에서 Linux 개발 환경을 켜고, [Releases](https://github.com/MiSo-13/chromeOS-capture/releases)에서 CPU에 맞는 `.deb` 파일을 받으세요.
릴리즈 파일이 없다면 [Actions](https://github.com/MiSo-13/chromeOS-capture/actions)의 성공한 설치 패키지에서 artifact를 받아 압축을 푸세요. (로그인 필요)

Linux 터미널에서 CPU 종류를 확인합니다.

```bash
dpkg --print-architecture
```

받은 파일을 Linux 파일 폴더에 옮긴 후 설치합니다. (AMD64 기준, ARM64는 파일명 변경)

```bash
sudo apt update
sudo apt install ./chromeos-capture_0.1.1_amd64.deb
```

설치 후 앱 런처 → Linux 앱 → ChromeOS 캡처에서 실행하세요.

## 캡처 사용법

처음 한 번만 설정하면 됩니다.

1. ChromeOS 파일 앱에서 캡처 전용 폴더를 만들고 우클릭 → Linux와 공유를 선택합니다.
2. Ctrl+Shift+창 표시 키를 누르고, ChromeOS 캡처 도구의 저장 위치를 해당 폴더로 변경합니다.
3. 앱의 환경 설정 → 일반 → 캡처 전용 폴더에서 같은 폴더를 선택합니다.

앱이 켜져 있으면 새 캡처를 가져와 클립보드에 자동 복사합니다. (기본 설정)
폴더를 연결하지 않고 이미지 열기나 Ctrl+V로도 사용할 수 있습니다.

## 저장

환경 설정 → 저장에서 기본 저장 폴더, 파일 형식, JPG/WebP 품질, 자동 파일명을 지정할 수 있습니다.

- 기본값은 PNG이며, Ctrl+S로 저장합니다. 첫 저장 시 선택한 폴더를 기억합니다.
- Ctrl+Shift+S로 이름과 형식을 직접 바꿔 저장할 수 있습니다.
- 자동 파일명 예: `Screenshot_{date}_{time}` → `Screenshot_20261221_101500.png`
- 자동 저장을 켜면 편집하기 전 이미지를 저장합니다. 편집 후에는 직접 저장하세요.

캡처 폴더와 저장 폴더는 따로 지정하세요. ChromeOS가 만든 원본 PNG는 기본적으로 남아 있습니다.
'가져온 원본 삭제'를 켜면 가져온 파일이 삭제될 수 있습니다. JPG/WebP는 저장 시 화질이 달라질 수 있습니다. JPG로 저장하면 투명 영역은 흰색으로 바뀝니다.

비밀번호 등 민감한 정보는 모자이크 대신 검은색 가리기를 사용하고, 원본 파일과 기존 클립보드 기록도 확인하세요.

## 실행 및 종료

환경 설정 → 일반에서 'Linux 환경 시작 시 자동 실행'을 켜면 다음 Linux 환경 시작 때 앱이 실행됩니다. ChromeOS 부팅만으로는 실행되지 않습니다. '자동 실행 시 백그라운드에서 시작'을 켜면 작은 실행 창에서 열거나 종료할 수 있습니다. 기본값은 자동 실행 꺼짐입니다.

환경 설정 → 일반에서 '창을 닫아도 캡처 감지'를 켜면 창을 닫아도 캡처를 감지합니다.
작은 실행 창 또는 트레이의 종료 버튼, Ctrl+Q로 완전히 종료할 수 있습니다. 이미지 목록은 종료하면 사라집니다.

## 주요 단축키

| 단축키 | 기능 |
| --- | --- |
| Ctrl+창 표시 | 전체 화면 캡처 |
| Ctrl+Shift+창 표시 | 영역/창 캡처 |
| Ctrl+O / Ctrl+V | 이미지 열기 / 붙여넣기 |
| Ctrl+C | 복사 |
| Ctrl+S / Ctrl+Shift+S | 저장 / 다른 이름으로 저장 |
| Ctrl+Z / Ctrl+Y | 실행 취소 / 다시 실행 |
| Shift+드래그 | 형광펜 직선 그리기 |
| Ctrl+W / Ctrl+Q | 이미지 닫기 / 종료 |
| Ctrl+, / F1 | 환경 설정 / 캡처 사용법 |

## 기타

- 캡처가 안 되면 도움말 → 실행 환경 진단을 확인하세요. 앱이 열리지 않으면 터미널에서 `chromeos-capture --diagnose`를 실행하세요.
- 앱은 ChromeOS 기본 캡처와 연동하며, 화면 직접 캡처나 별도 전역 단축키는 지원하지 않습니다. 실제 기기의 창 활성화, 클립보드, 한글 입력은 환경에 따라 다를 수 있습니다.
- 이미지는 외부로 전송하지 않습니다.
- 제거: 자동 실행을 끄고 앱을 종료한 뒤 `sudo apt remove chromeos-capture` (설정 및 이미지 유지)

[소스 실행 및 배포](docs/release.md) · [실기기 점검](docs/poc.md)

라이선스: [GPL-3.0](LICENSE)
