"""Application snapshots share the Framework's private atomic commit contract."""

import json
import os
import stat
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from the_framework.utils import persistence
from the_harness.runtime_paths import configure_data_root
from the_harness.turn_timing import TurnTiming
from the_harness.plugins.desktop_notifications.service import DesktopNotificationService


@pytest.fixture(params=["bootstrap", "timing", "notifications"])
def snapshot(request, tmp_path):
    if request.param == "bootstrap":
        path = tmp_path / "machine/config.json"
        save = lambda: configure_data_root(tmp_path / "data", bootstrap=path.parent)
        state = lambda: json.loads(path.read_text())
    elif request.param == "timing":
        path = tmp_path / "timing.json"
        timing = TurnTiming(path, now=lambda: datetime(2026, 10, 28, tzinfo=timezone.utc))
        timing.begin()
        save = timing.finish
        state = lambda: timing._active_started_at
    else:
        path = tmp_path / "notifications.json"
        service = DesktopNotificationService(path, SimpleNamespace(), sender=object())
        save = lambda: service.update(False)
        state = lambda: service.enabled
    return path, save, state


@pytest.mark.parametrize("operation", ["fsync", "replace"])
def test_failed_snapshot_preserves_file_and_owner_state(snapshot, monkeypatch, operation):
    path, save, state = snapshot
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('{"previous":true}')
    before = state()

    def fail(*args):
        raise OSError("before commit")

    monkeypatch.setattr(persistence.os, operation, fail)
    with pytest.raises(OSError, match="before commit"):
        save()
    assert path.read_text() == '{"previous":true}'
    assert state() == before
    assert list(path.parent.iterdir()) == [path]


def test_directory_sync_failure_does_not_undo_committed_state(snapshot, monkeypatch, caplog):
    path, save, state = snapshot
    sync = os.fsync

    def fail_directory(fd):
        if stat.S_ISDIR(os.fstat(fd).st_mode):
            raise OSError("directory sync")
        return sync(fd)

    monkeypatch.setattr(persistence.os, "fsync", fail_directory)
    save()
    assert json.loads(path.read_text())
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert list(path.parent.iterdir()) == [path]
    if path.name == "timing.json":
        assert state() is None
        assert TurnTiming(path).begin()["previous_turn"] is not None
    elif path.name == "notifications.json":
        assert state() is False
        assert json.loads(path.read_text())["enabled"] is False
    assert "crash durability is uncertain" in caplog.text
