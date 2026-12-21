#!/usr/bin/env python3
"""PyInstaller 실행 파일을 ChromeOS Linux용 Debian 패키지로 묶습니다."""

from __future__ import annotations

import argparse
import hashlib
import os
import platform
import runpy
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from collect_licenses import collect_licenses, remove_unused_pdf


ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "chromeos-capture"
ARCHITECTURES = {"x86_64": "amd64", "aarch64": "arm64"}
DEPENDENCIES = (
    "libc6 (>= 2.35)",
    "libegl1", "libgl1", "libopengl0", "libfontconfig1", "libdbus-1-3",
    "libxkbcommon0", "libxkbcommon-x11-0", "libxcb-cursor0",
    "libxcb-icccm4", "libxcb-image0", "libxcb-keysyms1",
    "libxcb-render-util0", "libxcb-xinerama0", "libxcb-xkb1",
)


def version() -> str:
    # 실행 파일, Python 패키지, Debian 패키지의 버전을 하나로 관리합니다.
    return runpy.run_path(str(ROOT / "src/capture_app/__init__.py"))["__version__"]


def build_deb(bundle: Path, output_dir: Path, arch: str,
              toc_dir: Path = ROOT / "build" / PACKAGE, strict: bool = False) -> Path:
    host = ARCHITECTURES.get(platform.machine().lower())
    if host != arch or host is None:
        raise ValueError(f"빌드 환경({host})과 패키지 아키텍처({arch})가 다릅니다.")
    executable = bundle / PACKAGE
    if not executable.is_file() or not os.access(executable, os.X_OK):
        raise ValueError("PyInstaller 실행 파일을 찾을 수 없습니다.")

    output_dir.mkdir(parents=True, exist_ok=True)
    output = output_dir.resolve() / f"{PACKAGE}_{version()}_{arch}.deb"

    with TemporaryDirectory(prefix="capture-deb-") as temp:
        root = Path(temp) / "package"
        binary = root / "opt" / PACKAGE
        binary.parent.mkdir(parents=True)
        shutil.copytree(bundle, binary, symlinks=True)
        remove_unused_pdf(binary)
        sources = collect_licenses(binary, toc_dir, root / "usr/share/doc" / PACKAGE, strict)

        for name, destination, mode in (
            (PACKAGE, f"usr/bin/{PACKAGE}", 0o755),
            (f"{PACKAGE}.service", f"usr/lib/systemd/user/{PACKAGE}.service", 0o644),
            (f"{PACKAGE}.desktop", f"usr/share/applications/{PACKAGE}.desktop", 0o644),
            (f"{PACKAGE}.svg", f"usr/share/icons/hicolor/scalable/apps/{PACKAGE}.svg", 0o644),
        ):
            target = root / destination
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / "packaging" / name, target)
            target.chmod(mode)

        control = root / "DEBIAN/control"
        control.parent.mkdir()
        control.write_text(
            f"Package: {PACKAGE}\n"
            f"Version: {version()}\n"
            "Section: graphics\n"
            "Priority: optional\n"
            f"Architecture: {arch}\n"
            "Maintainer: MiSo-13 <72727535+MiSo-13@users.noreply.github.com>\n"
            "Homepage: https://github.com/MiSo-13/chromeOS-capture\n"
            f"Depends: {', '.join(DEPENDENCIES)}\n"
            "Description: Screenshot annotation editor for ChromeOS Linux\n"
            " Import, annotate, copy and export screenshots.\n",
            encoding="utf-8",
        )
        subprocess.run(
            ["dpkg-deb", "--root-owner-group", "--build", str(root), str(output)],
            check=True,
        )

    output.with_suffix(".sources.txt").write_text(sources, encoding="utf-8")
    with output.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    output.with_suffix(".deb.sha256").write_text(
        f"{digest}  {output.name}\n", encoding="utf-8",
    )
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, default=ROOT / "dist" / PACKAGE)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "dist/deb")
    parser.add_argument("--arch", choices=tuple(ARCHITECTURES.values()),
                        default=ARCHITECTURES.get(platform.machine().lower()))
    parser.add_argument("--toc-dir", type=Path, default=ROOT / "build" / PACKAGE)
    parser.add_argument("--strict-licenses", action="store_true")
    args = parser.parse_args()
    try:
        print(build_deb(args.bundle, args.output_dir, args.arch, args.toc_dir, args.strict_licenses))
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
