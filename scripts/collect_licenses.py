#!/usr/bin/env python3
"""패키지에 포함된 라이브러리의 라이선스와 소스 위치를 기록합니다."""

from __future__ import annotations

import ast
import importlib.metadata as metadata
import platform
import re
import shutil
import subprocess
import sys
import sysconfig
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
REPOSITORY = "https://github.com/MiSo-13/chromeOS-capture"
QT_VERSION = "6.7.3"


def command(*args: str) -> str:
    result = subprocess.run(args, capture_output=True, text=True, check=False)
    return result.stdout.strip() if result.returncode == 0 else ""


def system_package(path: Path) -> str:
    # usrmerge 환경에서는 실제 경로와 패키지 DB 경로가 다를 수 있습니다.
    for candidate in (str(path), str(path.resolve())):
        alternate = candidate[4:] if candidate.startswith("/usr/lib/") else "/usr" + candidate
        for name in (candidate, alternate):
            owner = command("dpkg-query", "-S", name)
            if owner:
                return owner.splitlines()[0].split(": ", 1)[0]
    return ""


def normalize(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def notice_files(distribution: metadata.Distribution):
    for path in distribution.files or ():
        if any(part.endswith(".dist-info") for part in path.parts):
            if re.match(r"^(license|copying|copyright|notice)", path.name, re.I):
                yield path


def remove_unused_pdf(bundle: Path) -> None:
    # 앱은 PDF를 열지 않으므로 자동 수집된 PDF 이미지 플러그인은 제외합니다.
    internal = bundle / "_internal"
    for path in internal.rglob("*"):
        if path.name == "libqpdf.so" or path.name.startswith("libQt6Pdf.so"):
            path.unlink()


def collect_licenses(bundle: Path, toc_dir: Path, destination: Path, strict: bool = False) -> str:
    destination.mkdir(parents=True, exist_ok=True)
    for name in ("copyright", "THIRD_PARTY_NOTICES.md"):
        shutil.copyfile(ROOT / "packaging" / name, destination / name)
    shutil.copyfile(ROOT / "LICENSE", destination / "LICENSE")
    licenses = destination / "licenses"
    shutil.copytree(ROOT / "packaging/licenses", licenses)

    revision = command("git", "-C", str(ROOT), "rev-parse", "HEAD")
    dirty = command("git", "-C", str(ROOT), "status", "--porcelain", "--untracked-files=no")
    sources = ["ChromeOS Capture — GPL-3.0-only",
               f"Source and build scripts: {REPOSITORY}/tree/{revision}" if revision else REPOSITORY,
               "Local working tree differs from this revision." if dirty else "",
               "", "Bundled Python distributions:"]
    missing = []
    distributions = {d.metadata["Name"]: d for d in metadata.distributions()}
    files = {}
    for name, dist in distributions.items():
        for path in dist.files or ():
            files[dist.locate_file(path).resolve()] = name
    used = {"PyQt6", "PyQt6-Qt6", "PyQt6_sip", "pillow", "pyinstaller"}
    # 이름 표기의 대소문자 및 하이픈 차이를 정규화합니다.
    required = {normalize(name) for name in used}
    used = {name for name in distributions if normalize(name) in required}
    if len(used) != 5:
        raise ValueError("필수 배포 라이브러리의 버전 정보를 찾을 수 없습니다.")
    qt = next(distributions[n] for n in used if normalize(n) == "pyqt6-qt6")
    if qt.version != QT_VERSION:
        raise ValueError(f"Qt {qt.version}: 라이선스 고지 파일을 갱신해야 합니다.")

    packages = set()
    stdlib = Path(sysconfig.get_path("stdlib")).resolve()
    for toc in ("COLLECT-00.toc", "PYZ-00.toc"):
        entries = ast.literal_eval((toc_dir / toc).read_text())[-1]
        for name, source, kind in entries:
            if kind == "SYMLINK" or (kind != "PYMODULE" and not (
                (bundle / "_internal" / name).exists() or (bundle / name).exists()
            )):
                continue
            path = Path(source).resolve()
            if path in files:
                used.add(files[path])
            elif kind in {"BINARY", "EXTENSION"} and not (
                path.is_relative_to(stdlib / "lib-dynload") or path.name.startswith("libpython")
            ):
                owner = system_package(Path(source))
                if owner:
                    packages.add(owner)
                else:
                    missing.append(name)
            elif kind == "PYMODULE" and not (
                path.is_relative_to(ROOT / "src") or
                (path.is_relative_to(stdlib) and "site-packages" not in path.parts)
            ):
                missing.append(name)

    for name in sorted(used, key=str.lower):
        if normalize(name) == "chromeos-capture":
            continue
        dist = distributions[name]
        sources.append(f"{name} {dist.version} — https://pypi.org/project/{name}/{dist.version}/#files")
        notices = list(notice_files(dist))
        if normalize(name) == "pillow":
            sources.append(f"  Wheel dependencies and build recipes: https://github.com/python-pillow/Pillow/tree/{dist.version}/.ci")
        if normalize(name) == "pyqt6":
            # GPL 휠에는 라이선스 원문이 없으므로 루트 LICENSE를 사용합니다.
            continue
        if not notices:
            missing.append(f"{name}: license")
        for path in notices:
            # dist-info 아래 상대 경로를 유지해 동일한 이름의 문서를 구분합니다.
            index = next(i for i, part in enumerate(path.parts) if part.endswith(".dist-info"))
            target = licenses / name / Path(*path.parts[index + 1:])
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(dist.locate_file(path), target)

    python_version = platform.python_version()
    sources.extend(["", f"Python {python_version} — https://www.python.org/ftp/python/{python_version}/Python-{python_version}.tar.xz",
                    "Hosted Python build recipes: https://github.com/actions/python-versions",
                    f"Qt {QT_VERSION} — https://download.qt.io/archive/qt/6.7/{QT_VERSION}/",
                    "ICU 73.2 — https://github.com/unicode-org/icu/releases/tag/release-73-2",
                    "", "Bundled Linux packages (binary version; source version):"])
    python_license = next((p for p in (stdlib / "LICENSE.txt", Path(sys.base_prefix) / "LICENSE",
                                      stdlib / "LICENSE") if p.is_file()), None)
    if python_license:
        (licenses / "Python").mkdir()
        shutil.copyfile(python_license, licenses / "Python/LICENSE.txt")
    else:
        missing.append("Python: license")

    os_id = platform.freedesktop_os_release().get("ID")
    for package in sorted(packages):
        info = command("dpkg-query", "-W", "-f=${binary:Package}\t${Version}\t${source:Package}\t${source:Version}", package)
        if not info:
            missing.append(package)
            continue
        binary, version, source_name, source_version = info.split("\t")
        if os_id == "ubuntu":
            url = f"https://launchpad.net/ubuntu/+source/{source_name}/{quote(source_version, safe='')}"
        else:
            url = f"https://sources.debian.org/src/{source_name}/{quote(source_version, safe='')}/"
        sources.append(f"{binary} {version}; {source_name} {source_version} — {url}")
        copyright_file = Path("/usr/share/doc") / binary.split(":")[0] / "copyright"
        if copyright_file.is_file():
            target = licenses / "system" / binary.replace(":", "-")
            target.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(copyright_file, target / "copyright")
        else:
            missing.append(f"{package}: copyright")

    common = Path("/usr/share/common-licenses")
    if common.is_dir():
        shutil.copytree(common, licenses / "system/common-licenses", symlinks=False)

    if missing:
        sources.extend(["", "Unresolved notices or source packages:", *sorted(set(missing))])
        message = "라이선스 확인 필요: " + ", ".join(sorted(set(missing)))
        if strict:
            raise ValueError(message)
        print(message, file=sys.stderr)
    if strict and (dirty or not revision):
        raise ValueError("릴리즈는 변경 사항이 없는 Git 소스에서 빌드해야 합니다.")
    result = "\n".join(sources) + "\n"
    (destination / "SOURCES.txt").write_text(result, encoding="utf-8")
    return result
