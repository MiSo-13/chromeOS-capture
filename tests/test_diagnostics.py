from capture_app.diagnostics import environment_report
from capture_app.eventlog import close_logging, configure_logging, event, recent_events
from capture_app.settings import Settings


def test_diagnostic_report_and_logs_exclude_private_values(tmp_path, monkeypatch):
    secret = "private-username-secret"
    directory = tmp_path / secret
    directory.mkdir()
    monkeypatch.setenv("QT_IM_MODULE", secret)
    settings = Settings(watch_directory=str(directory), save_directory=str(directory))
    report = environment_report(settings)
    assert secret not in report
    assert "캡처 폴더: 접근 가능" in report
    logs = tmp_path / "logs"
    try:
        assert configure_logging(logs)
        event("capture.imported")
        event(secret)
        assert len(recent_events(logs)) == 1
        assert "capture.imported" in recent_events(logs)[0]
        assert secret not in (logs / "capture.log").read_text(encoding="utf-8")
    finally:
        close_logging()
