from capture_app.capture import CaptureWatcher


def test_existing_and_stable_files(tmp_path):
    (tmp_path / "old.png").write_bytes(b"old")
    watcher = CaptureWatcher(tmp_path)
    path = tmp_path / "new.png"
    path.write_bytes(b"first")
    assert watcher.ready() == []
    path.write_bytes(b"second")
    assert watcher.ready() == []
    [(found, value)] = watcher.ready()
    assert found == path
    watcher.acknowledge(found, value)
    assert watcher.ready() == []
    assert watcher.cleanup(found, value)
    assert not path.exists()


def test_cleanup_refuses_unacknowledged_or_changed_file(tmp_path):
    watcher = CaptureWatcher(tmp_path)
    path = tmp_path / "new.png"
    path.write_bytes(b"first")
    watcher.ready()
    [(found, value)] = watcher.ready()
    assert not watcher.cleanup(found, value)
    watcher.acknowledge(found, value)
    path.write_bytes(b"changed content")
    assert not watcher.cleanup(found, value)
    assert path.exists()
