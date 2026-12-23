# ChromeOS Capture

Chromebook용 무료 오픈소스 캡처 이미지 편집기입니다. ChromeOS 기본 캡처를 가져와 바로 편집하고 복사할 수 있습니다.

Free, open-source screenshot editor for ChromeOS / Chromebook (Linux development environment, Crostini).

[다운로드 (Releases)](https://github.com/MiSo-13/chromeOS-capture/releases) · [English](README.en.md)

![형광펜, 도형, 화살표, 번호, 체크 표시로 편집한 화면](docs/images/editor.png)

## 설치 및 업데이트

1. ChromeOS 설정에서 Linux 개발 환경을 켜세요.
2. Linux 터미널에서 `dpkg --print-architecture`를 실행해 AMD64 또는 ARM64를 확인하세요.
3. [Releases](https://github.com/MiSo-13/chromeOS-capture/releases)에서 해당 CPU용 `.deb` 파일을 받아 Linux 파일 폴더로 옮기세요.
4. 설치 파일이 있는 폴더에서 다음 명령을 실행하세요. 파일명은 내려받은 파일에 맞춰 변경하면 됩니다.

```bash
sudo apt update
sudo apt install ./chromeos-capture_0.1.1_amd64.deb
```

앱 런처 → Linux 앱 → ChromeOS 캡처에서 실행하세요. 업데이트도 같은 방법으로 진행하면 설정이 유지됩니다.

## 처음 사용하기

1. ChromeOS 파일 앱에서 캡처 전용 폴더를 만들고 우클릭 → Linux와 공유를 선택하세요.
2. Ctrl+Shift+창 표시 키로 ChromeOS 캡처 도구를 열고, 저장 위치를 해당 폴더로 지정하세요.
3. 앱 환경 설정 → 일반 → 캡처 전용 폴더에서 같은 폴더를 선택하세요.

앱이 실행 중이면 새 캡처를 가져와 클립보드에 자동 복사합니다. 폴더를 연결하지 않고 이미지 열기나 붙여넣기로도 사용할 수 있습니다.

## 편집 및 저장

- 펜, 형광펜, 도형, 화살표, 텍스트, 번호, 체크, 자르기, 회전, 반전, 모자이크, 블러, 검은색 가리기를 지원합니다.
- 사진을 붙여넣거나 이미지 파일을 끌어 놓아 추가할 수 있습니다. 선택한 요소는 이동, 크기 조절, 복제, 순서 변경이 가능합니다.
- 도구별 색상, 굵기, 크기, 불투명도 등은 자동 저장됩니다.
- 환경 설정 → 저장에서 기본 폴더, PNG/JPG/WebP, 품질, 자동 파일명을 지정할 수 있습니다.

캡처 폴더와 저장 폴더는 따로 지정하세요. 자동 저장은 편집 전 캡처를 저장하며, 편집한 이미지는 Ctrl+C로 복사하거나 Ctrl+S로 저장하세요. 원본 캡처는 기본적으로 삭제하지 않습니다.

민감한 정보는 모자이크 대신 검은색 가리기를 사용하고, 원본 파일과 기존 클립보드 기록도 확인하세요.

## 주요 단축키

| 단축키 | 기능 |
| --- | --- |
| Ctrl+창 표시 / Ctrl+Shift+창 표시 | 전체 / 영역·창 캡처 |
| Ctrl+O | 이미지 열기 |
| Ctrl+V / Ctrl+Shift+V | 사진 붙여넣기 / 새 이미지로 붙여넣기 |
| Ctrl+C | 복사 |
| Ctrl+S / Ctrl+Shift+S | 저장 / 다른 이름으로 저장 |
| Ctrl+Z / Ctrl+Y | 실행 취소 / 다시 실행 |
| Ctrl+D / Delete | 선택한 요소 복제 / 삭제 |
| 방향키 / Shift+방향키 | 요소 1px / 10px 이동 |
| Shift+드래그 | 형광펜 직선 그리기 |
| Ctrl+W / Ctrl+Q | 이미지 닫기 / 프로그램 종료 |

## 자동 실행 및 종료

환경 설정 → 일반에서 Linux 환경 시작 시 자동 실행과 창을 닫아도 캡처 감지를 설정할 수 있습니다. ChromeOS 부팅만으로는 실행되지 않으며 Linux 환경이 시작되어야 합니다.

작은 실행 창이나 트레이의 종료 버튼, Ctrl+Q로 완전히 종료할 수 있습니다. 종료하면 이미지 목록은 사라집니다.

## 문제 해결 및 제거

- 캡처가 감지되지 않으면 폴더가 Linux와 공유되어 있는지 확인하세요.
- 드래그 앤 드롭은 Linux에서 열 수 있는 파일을 지원합니다.
- 도움말 → 실행 환경 진단 또는 터미널에서 `chromeos-capture --diagnose`를 실행하세요.
- 앱은 ChromeOS 기본 캡처와 연동하며, 별도의 화면 캡처 단축키를 제공하지 않습니다.
- 제거하려면 자동 실행을 끄고 앱을 종료한 뒤 `sudo apt remove chromeos-capture`를 실행하세요. 설정과 저장한 이미지는 유지됩니다.

이미지는 외부로 전송하지 않습니다.

[문의 및 오류 제보](https://github.com/MiSo-13/chromeOS-capture/issues) · [소스 실행 및 배포](docs/release.md)

라이선스: [GPL-3.0](LICENSE)
