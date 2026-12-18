from capture_app.settings import Settings, load_settings, save_settings


def test_settings_round_trip(tmp_path):
    path = tmp_path / "config" / "settings.json"
    expected = Settings("/mnt/chromeos/captures", "/tmp/output", True,
                        theme="dark", auto_copy=False, auto_save=True, keep_running=True)
    save_settings(expected, path)
    assert load_settings(path) == expected


def test_invalid_settings(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text('{"watch_directory": 42, "cleanup_imported": "true"}')
    assert load_settings(path) == Settings()
    path.write_text("{")
    assert load_settings(path) == Settings()
