"""Django in every process with the core database, and in no other (DAT-03, CTR-15)."""

import contextlib
import json
import os
import subprocess
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from app import processes
from app.bootstrap import Bootstrap
from app.entrypoints.application import Application, StartOptions
from app.entrypoints.web.serve import prepare_run_folders
from app.entrypoints.web.steward_state import watcher_spool
from app.kernel.errors import ConfigError
from app.kernel.paths import PATHS_VARIABLE, AppPaths, paths_variable
from app.platform import django_setup
from app.platform.event_table import EventSpool, StoredEvent
from conftest import ROOT
from databases import live

# Starts the program as `serve` (PID 1), `--help`, `--version` and `health` do, then tells which
# modules of Django were loaded; a process of its own, as the tests' process has Django already.
_LOADED = """
import json, sys
from pathlib import Path
from app.bootstrap import Bootstrap
from app.entrypoints.application import StartOptions, Terminal
from app.entrypoints.cli.run import main
from app.kernel.errors import ConfigError
from app.kernel.paths import AppPaths
paths = AppPaths(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]))
argv = json.loads(sys.argv[5])
if argv == ["serve"]:  # the start of `serve`, without its children
    Bootstrap(paths, {}).start(StartOptions(None, None, finish_update=False, django=False))
else:
    import io
    main(argv, Bootstrap(paths, {}), Terminal(io.StringIO(), io.StringIO(), io.StringIO()))
print(json.dumps(sorted(name for name in sys.modules if name.split(".")[0] == "django")))
"""


def _loaded(paths: AppPaths, argv: list[str]) -> list[str]:
    folders = [str(p) for p in (paths.program, paths.config, paths.data, paths.secrets)]
    done = subprocess.run(  # noqa: S603 - this interpreter with the test's own script
        [sys.executable, "-c", _LOADED, *folders, json.dumps(argv)],
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
    )
    assert done.returncode == 0, done.stderr
    loaded: list[str] = json.loads(done.stdout.splitlines()[-1])
    return loaded


@pytest.mark.parametrize("argv", [["serve"], ["--help"], ["--version"], ["health"]])
def test_serve_and_the_quick_answers_load_no_django(paths: AppPaths, argv: list[str]) -> None:
    assert _loaded(paths, argv) == []


def test_the_counter_check_finds_django_in_a_command(paths: AppPaths) -> None:
    assert "django.db" in _loaded(paths, ["status"])


@pytest.mark.parametrize(
    "start",
    [
        processes._program,  # the preparing child and the worker process
        lambda: processes._program(web=True),  # a web worker
        lambda: processes._program(None, 1),  # a job process
    ],
    ids=["prepare-and-worker", "web-worker", "job"],
)
def test_every_child_of_serve_sets_django_up_for_the_programs_database(
    paths: AppPaths, monkeypatch: pytest.MonkeyPatch, start: Callable[[], Application]
) -> None:
    monkeypatch.setenv(PATHS_VARIABLE, paths_variable(paths))
    monkeypatch.setattr(os, "umask", lambda _mask: 0)
    assert not django_setup.is_set_up(paths.core_db)
    app = start()
    assert django_setup.is_set_up(app.paths.core_db)


def test_every_process_checks_the_config_volume_also_the_children_of_serve(
    paths: AppPaths,
) -> None:
    """CTR-13, DAT-18: like the shared cache, also where the data volume is left to `serve`."""
    paths.config.mkdir(parents=True, exist_ok=True)
    paths.config.chmod(0o500)
    try:
        with pytest.raises(ConfigError) as refused:
            Bootstrap(paths, {}).start(StartOptions(None, None, check_volume=False))
    finally:
        paths.config.chmod(0o700)
    assert refused.value.message_key == "config_volume_not_writable"


def _stored(event: str) -> StoredEvent:
    at = datetime.now(UTC)
    return StoredEvent(0, at, "warning", event, None, {"child": "worker"}, None)


def test_the_worker_stores_the_events_the_processes_without_a_database_spooled(
    paths: AppPaths, monkeypatch: pytest.MonkeyPatch
) -> None:
    """LOG-09: what the watcher and the stewards wrote into their spools reaches the table."""
    monkeypatch.setenv(PATHS_VARIABLE, paths_variable(paths))
    monkeypatch.setattr(os, "umask", lambda _mask: 0)
    app = processes._program(preparing=True)
    prepare_run_folders(paths)
    EventSpool(watcher_spool(paths)).add([_stored("watcher_frozen"), _stored("watcher_recovered")])
    processes.store_spools(app)()
    with contextlib.closing(live(paths.core_db)) as core:
        stored = [row[0] for row in core.execute("SELECT event FROM event ORDER BY id")]
    assert stored[-2:] == ["watcher_frozen", "watcher_recovered"]
    assert not watcher_spool(paths).exists()


def test_events_the_table_cannot_take_go_back_into_a_spool_that_stays_within_its_limit(
    paths: AppPaths, monkeypatch: pytest.MonkeyPatch
) -> None:
    """LOG-09: a locked database must neither lose the events nor fill the memory with them."""
    monkeypatch.setenv(PATHS_VARIABLE, paths_variable(paths))
    monkeypatch.setattr(os, "umask", lambda _mask: 0)
    app = processes._program(preparing=True)
    prepare_run_folders(paths)
    spool = watcher_spool(paths)
    EventSpool(spool).add([_stored("watcher_frozen")])

    def locked(_entries: object) -> None:
        raise OSError("database is locked")

    locked_table = SimpleNamespace(maintenance=lambda: False, store_events=locked)
    monkeypatch.setattr(processes, "_serve", lambda _app: SimpleNamespace(parts=locked_table))
    store = processes.store_spools(app)
    store()
    assert [json.loads(line)["event"] for line in spool.read_text().splitlines()] == [
        "watcher_frozen"
    ]
    # the process that writes the spool goes on while the table stays locked, up to the limit
    writer = EventSpool(spool, most=3_000)
    for _ in range(100):
        writer.add([_stored("watcher_probe_failed")])
        store()
    assert spool.stat().st_size <= 3_000 + 400  # the limit of the writer, and its one notice
