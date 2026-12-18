from capture_app.capture import CaptureWatcher, complete_png, PNG_HEADER, PNG_END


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


def test_incomplete_png_does_not_block_other_capture(tmp_path):
    watcher = CaptureWatcher(tmp_path)
    bad = tmp_path / "bad.png"
    bad.write_bytes(PNG_HEADER)
    good = tmp_path / "good.png"
    good.write_bytes(PNG_HEADER + b"data" + PNG_END)
    assert not complete_png(bad)
    assert complete_png(good)
    watcher.ready()
    ready = dict(watcher.ready())
    assert set(ready) == {bad, good}
    for _ in range(3):
        watcher.record_failure(bad, ready[bad])
    assert watcher.skipped_count == 1
    assert [p for p, _ in watcher.ready()] == [good]
    assert bad.exists()
    watcher.retry_failed()
    assert bad in dict(watcher.ready())
    for _ in range(3):
        watcher.record_failure(bad, ready[bad])
    bad.write_bytes(PNG_HEADER + b"new" + PNG_END)
    watcher.ready()
    assert bad in dict(watcher.ready())
    assert watcher.skipped_count == 0
