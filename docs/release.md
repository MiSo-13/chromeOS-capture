# ChromeOS 설치 및 배포

## 빌드

Ubuntu 22.04 기반 AMD64/ARM64 네이티브 빌드를 사용합니다. 서로 다른 아키텍처를 교차 빌드하지 않습니다. PyQt6/Qt 버전은 Debian 12 환경을 고려해 빌드 의존성 파일에 고정합니다.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-build.txt
pip install --no-deps .
python -m PyInstaller --clean --noconfirm --onedir --name chromeos-capture --paths src src/capture_app/main.py
python scripts/build_deb.py
```

결과는 dist/deb 아래의 .deb 및 SHA-256 파일입니다. Qt 시스템 라이브러리는 README 및 GitHub Actions의 설치 명령을 참고합니다.

## GitHub Actions

- 일반 단위 테스트는 기존 CI에서 실행합니다.
- 코드 및 패키징 변경 PR/main에서는 AMD64/ARM64 설치 파일을 빌드하고 설치 후 버전과 실행 여부를 확인합니다.
- 매번 동일한 대규모 테스트를 반복하지 않고 설치 검사만 추가합니다.
- Actions에서 수동 실행할 수 있으며 성공한 작업의 artifact를 다운로드할 수 있습니다.

## 릴리즈

src/capture_app/__init__.py의 버전이 기준입니다. 소스 버전과 Git 태그가 일치해야 합니다. 변경 내용을 main에 병합한 뒤 해당 버전 태그를 생성하면 두 아키텍처 패키지를 포함한 GitHub Release 초안이 만들어집니다. 실제 ChromeOS 설치 검증 및 라이선스 고지/배포 조건 확인 후 공개합니다.

```bash
git tag v0.1.0
git push origin v0.1.0
```

패키지에는 Python과 Qt 실행 파일이 포함되며 사용자 설정은 시스템 설치 경로가 아닌 XDG_CONFIG_HOME 또는 ~/.config에 보존합니다.

## 실기기 검증

```bash
chromeos-capture --version
chromeos-capture --smoke-test
```

자체 검사는 Qt 창 초기화, 기본 렌더링 및 PNG/JPG/WebP 저장·읽기를 확인합니다. 실제 화면 캡처, 클립보드, 한글 입력, 전역 단축키와 자동 창 활성화는 [PoC 체크리스트](poc.md)대로 별도 검증합니다.
