"""What version 1.4.0 kept as files comes along into the databases (DAT-04, DAT-15).

The tests put the data back into the form 1.4.0 left it in: without the tables that came later,
and with its files. The next start is the update, or the restore brings such a backup.
"""

import json
import logging
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from app import bootstrap
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from app.modules.backup import CreateBackup
from app.modules.backup.adapters.local_data import LocalData
from app.modules.backup.adapters.tar_archives import TarArchiveStore
from app.modules.transfer.adapters.config_uploads import FOLDER as UPLOADS
from app.platform.config_files import ConfigFiles
from app.platform.django_setup import close_connections
from app.platform.event_table import EventTableHandler
from app.platform.gateways.file_gateway import LocalArea
from app.platform.outbox import Outbox
from app.platform.results import FILE as RESULTS
from app.platform.signing import SigningKey
from app.platform.system import read_program_info
from conftest import Run
from databases import live

type Cli = Callable[..., Run]
NOW = datetime(2026, 12, 1, 8, tzinfo=UTC)
UPLOAD = "a" * 32
SPOOL = Path("program/connections/spool")


def _as_1_4_0(paths: AppPaths) -> None:
    """The data as 1.4.0 leaves it, with two waiting events, a running upload and a file cache."""
    # The program of before has ended; its event writer would try the missing table for 30 seconds.
    for handler in [
        one for one in logging.getLogger().handlers if isinstance(one, EventTableHandler)
    ]:
        logging.getLogger().removeHandler(handler)
        handler.close()
    close_connections()
    with closing(live(paths.core_db)) as core, core:
        core.execute("DROP TABLE webhook_event")
        core.execute("DROP TABLE upload")
        core.execute("DELETE FROM django_migrations WHERE app = 'transfer'")
        core.execute(
            "DELETE FROM django_migrations WHERE app = 'connections' AND name LIKE '0005%'"
        )
    (paths.config / RESULTS).unlink(missing_ok=True)
    spool = paths.config / SPOOL
    spool.mkdir(parents=True)
    for number in (1, 2):
        event = {"event": "job_finished", "at": NOW.timestamp(), "fields": {"job": number}}
        (spool / f"{number:020d}-7-ab.json").write_text(json.dumps(event), encoding="utf-8")
    uploads = paths.config / UPLOADS
    uploads.mkdir(parents=True)
    record = {
        "purpose": "backup",
        "name": "b.tar.gz",
        "length": 10,
        "owner": "ann",
        "created": NOW.isoformat(),
    }
    (uploads / f"{UPLOAD}.json").write_text(json.dumps(record), encoding="utf-8")
    (uploads / f"{UPLOAD}.part").write_bytes(b"01234")
    cache = paths.config / "cache" / "ab"
    cache.mkdir(parents=True)
    (cache / "abcd.json").write_text('{"key": "x", "value": 1}', encoding="utf-8")


def _waiting(paths: AppPaths) -> list[object]:
    with closing(live(paths.core_db)) as core:
        rows = core.execute(
            "SELECT fields FROM webhook_event WHERE event = 'job_finished' ORDER BY id"
        )
        return [json.loads(row[0]).get("job") for row in rows]


def test_an_update_takes_over_waiting_events_and_running_uploads(cli: Cli, paths: AppPaths) -> None:
    assert cli("status").code == ExitCode.SUCCESS
    _as_1_4_0(paths)
    run = cli("status")
    assert run.code == ExitCode.SUCCESS, run.stderr
    assert _waiting(paths) == [1, 2]
    with closing(live(paths.core_db)) as core:
        uploads = core.execute("SELECT id, purpose, name, length, owner, result FROM upload")
        assert uploads.fetchall() == [(UPLOAD, "backup", "b.tar.gz", 10, "ann", None)]
    assert [p.name for p in (paths.config / UPLOADS).iterdir()] == [f"{UPLOAD}.part"]
    assert not (paths.config / SPOOL.parent).exists()
    assert not (paths.config / "cache").exists()
    assert cli("status").code == ExitCode.SUCCESS
    assert _waiting(paths) == [1, 2]  # once


def test_starts_side_by_side_take_over_one_after_the_other(tmp_path: Path) -> None:
    """The worker and the web workers of `serve` start at once: an event goes out once."""
    running: list[int] = []
    together: list[int] = []

    def step() -> None:
        running.append(1)
        time.sleep(0.05)
        together.append(len(running))
        running.pop()

    wired = bootstrap._Wired(take_overs=[step])
    lock = tmp_path / "core.migrate.lock"
    with ThreadPoolExecutor(3) as starts:
        for start in [starts.submit(bootstrap._take_over, wired, lock) for _ in range(3)]:
            start.result()
    assert together == [1, 1, 1]


def test_a_restored_backup_of_1_4_0_brings_its_waiting_events(cli: Cli, paths: AppPaths) -> None:
    assert cli("status").code == ExitCode.SUCCESS
    _as_1_4_0(paths)
    files = ConfigFiles(paths.config)
    shelf = LocalArea("data", paths.data, own=True, writable=True).below("backups")
    program = read_program_info(
        paths.program / "pyproject.toml", paths.program / "config" / "build" / "targets.toml"
    )
    archives = TarArchiveStore(
        Outbox(files, "backups", shelf, keep_sent=1),
        files,
        program.name,
        signer=SigningKey(lambda: None, files),
        shown=paths.backups,
    )
    data = LocalData(files, paths.config / "outbox", ("logs", "cache"), paths.locks)
    name = CreateBackup(data, archives, program, 5, lambda: NOW)().name
    assert cli("status").code == ExitCode.SUCCESS  # updated meanwhile, and the events are gone
    with closing(live(paths.core_db)) as core, core:
        core.execute("DELETE FROM webhook_event")
    run = cli("restore", name, "--yes")
    assert run.code == ExitCode.SUCCESS, run.stderr
    waiting = _waiting(paths)  # at once: the processes of `serve` start side by side afterward
    assert [job for job in waiting if job in (1, 2)][:2] == [1, 2]
    assert not (paths.config / SPOOL.parent).exists()
