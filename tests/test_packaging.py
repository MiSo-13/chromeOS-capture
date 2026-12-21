from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import collect_licenses


def test_system_package_usrmerge(monkeypatch, tmp_path):
    calls = []

    def query(*args):
        calls.append(args[-1])
        return "libexample1:amd64: /usr/lib/libexample.so" if args[-1] == "/usr/lib/libexample.so" else ""

    monkeypatch.setattr(collect_licenses, "command", query)
    assert collect_licenses.system_package(Path("/lib/libexample.so")) == "libexample1:amd64"
    assert calls == ["/lib/libexample.so", "/usr/lib/libexample.so"]


def test_remove_unused_pdf(tmp_path):
    qt = tmp_path / "_internal/PyQt6/Qt6"
    plugins = qt / "plugins/imageformats"
    plugins.mkdir(parents=True)
    lib = qt / "lib"
    lib.mkdir()
    for path in (plugins / "libqpdf.so", lib / "libQt6Pdf.so.6", plugins / "libqwebp.so"):
        path.touch()
    (tmp_path / "_internal/libQt6Pdf.so.6").symlink_to("PyQt6/Qt6/lib/libQt6Pdf.so.6")
    collect_licenses.remove_unused_pdf(tmp_path)
    assert list(qt.rglob("libqpdf.so")) == []
    assert list(tmp_path.rglob("libQt6Pdf.so*")) == []
    assert (plugins / "libqwebp.so").is_file()
