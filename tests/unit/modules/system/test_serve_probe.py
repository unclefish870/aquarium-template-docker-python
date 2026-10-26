"""`health` checks the children of `serve` through its state file (CTR-10, CTR-15)."""

import json
import os
import subprocess
import sys
from pathlib import Path

from app.modules.system.adapters.machine import ServeProbe


def _state(path: Path, **state: object) -> ServeProbe:
    path.write_text(json.dumps(state), encoding="utf-8")
    return ServeProbe(path)


def test_without_serve_the_check_passes(tmp_path: Path) -> None:
    assert ServeProbe(tmp_path / "none.json").healthy()


def test_both_children_alive_is_healthy(tmp_path: Path) -> None:
    pid = os.getpid()
    assert _state(tmp_path / "s.json", pids={"web": pid, "worker": pid}, failed=False).healthy()


def test_a_missing_or_ended_child_or_a_failed_serve_is_unhealthy(tmp_path: Path) -> None:
    ended = subprocess.Popen([sys.executable, "-c", "pass"])
    ended.wait()
    pid = os.getpid()
    path = tmp_path / "s.json"
    assert not _state(path, pids={"web": pid}, failed=False).healthy()
    assert not _state(path, pids={"web": pid, "worker": ended.pid}, failed=False).healthy()
    assert not _state(path, pids={"web": pid, "worker": pid}, failed=True).healthy()
    path.write_text("not json", encoding="utf-8")
    assert not ServeProbe(path).healthy()
