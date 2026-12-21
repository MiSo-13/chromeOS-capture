from capture_app.settings import Settings, load_settings, save_settings


def test_settings_round_trip(tmp_path):
    path = tmp_path / "config" / "settings.json"
    expected = Settings("/mnt/chromeos/captures", "/tmp/output", True,
                        theme="dark", auto_copy=False, auto_save=True, keep_running=True,
                        save_format="webp", jpg_quality=65, webp_quality=83, filename_pattern="capture_{date}")
    save_settings(expected, path)
    assert load_settings(path) == expected


def test_invalid_settings(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text('{"watch_directory": 42, "cleanup_imported": "true"}')
    assert load_settings(path) == Settings()
    path.write_text("{")
    assert load_settings(path) == Settings()

def test_legacy_and_invalid_export_settings(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text('{"save_directory": "/tmp/output", "auto_save": true}')
    expected = Settings(save_directory="/tmp/output", auto_save=True)
    assert load_settings(path) == expected
    path.write_text('{"save_format": "bmp", "jpg_quality": -1, "webp_quality": 999, "filename_pattern": "../outside"}')
    settings = load_settings(path)
    assert settings.save_format == "png"
    assert settings.jpg_quality == 1
    assert settings.webp_quality == 100
    assert settings.filename_pattern == "Screenshot_{date}_{time}"
