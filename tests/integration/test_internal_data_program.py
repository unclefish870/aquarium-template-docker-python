"""The program's internal data through the wired program (DAT-01, DAT-14, DAT-15, LOG-09, LOG-14).

The catalog and the texts mirrored at start, the audit log of every changing command, the upkeep of
the worker process, and the line between program data in /data and working data in /storage.
"""

import logging
import os
import re
import sqlite3
from collections.abc import Callable
from contextlib import closing
from typing import cast

import pytest

from app.bootstrap import Bootstrap
from app.entrypoints.application import Application, StartOptions
from app.entrypoints.web.serve import WebServer
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from conftest import Run, logged
from documents import parts, section

type Cli = Callable[..., Run]


def _start(paths: AppPaths) -> Application:
    return Bootstrap(paths, {}).start(StartOptions(None, None, check_volume=False))


def _rows(paths: AppPaths, query: str) -> list[tuple[object, ...]]:
    with closing(sqlite3.connect(paths.program_db)) as connection:
        return connection.execute(query).fetchall()


def test_the_catalog_and_the_texts_are_loaded_once(
    paths: AppPaths, events: pytest.LogCaptureFixture
) -> None:
    app = _start(paths)
    assert logged(events, Event.SHIPPED_LOADED) == {"loaded": "catalog,texts"}
    events.clear()
    _start(paths)
    assert Event.SHIPPED_LOADED not in [r.msg for r in events.records]
    keys = {str(row[0]) for row in _rows(paths, "SELECT key FROM command WHERE current = 1")}
    assert keys == {command.key for command in app.commands}
    ((count,),) = _rows(paths, "SELECT count(*) FROM text WHERE language = 'en'")
    assert isinstance(count, int)
    assert count > 100


def test_the_code_reads_the_texts_from_the_database(paths: AppPaths) -> None:
    _start(paths)
    with closing(sqlite3.connect(paths.program_db)) as connection, connection:
        connection.execute("UPDATE text SET value = 'from the database' WHERE key = 'cli.dry_run'")
    assert _start(paths).translator.text("cli.dry_run") == "from the database"


def _set_arguments(value: str) -> str:
    """The arguments of `set log.level <value>` as the audit log keeps them."""
    return f'{{"key": "log.level", "reset": false, "role": null, "user": null, "value": "{value}"}}'


def test_a_changing_command_is_audited_and_a_reading_one_is_not(cli: Cli, paths: AppPaths) -> None:
    assert cli("status").code == ExitCode.SUCCESS
    assert cli("set", "log.level").code == ExitCode.SUCCESS  # reads only: no write lock
    assert cli("set").code == ExitCode.SUCCESS
    assert cli("set", "log.level", "debug").code == ExitCode.SUCCESS
    refused = cli("set", "log.level", "loud")
    assert refused.code == ExitCode.CONFIGURATION
    rows = _rows(paths, "SELECT actor, way, command, arguments, exit_code, error FROM audit")
    assert rows == [
        (None, "cli", "set", _set_arguments("debug"), 0, None),
        (
            None,
            "cli",
            "set",
            _set_arguments("loud"),
            int(refused.code),
            "setting_invalid",
        ),
    ]


def test_a_dry_run_is_not_audited(cli: Cli, paths: AppPaths) -> None:
    assert cli("set", "log.level", "debug", "--dry-run").code == ExitCode.SUCCESS
    assert _rows(paths, "SELECT command FROM audit") == []


def test_the_upkeep_removes_old_entries_and_checkpoints(
    paths: AppPaths, events: pytest.LogCaptureFixture
) -> None:
    app = _start(paths)
    with closing(sqlite3.connect(paths.program_db)) as connection, connection:
        connection.execute(
            "INSERT INTO event (at, level, event, fields) VALUES ('2020-01-01T00:00:00+00:00', "
            "'warning', 'old', '{}')"
        )
        connection.execute(
            "INSERT INTO audit (at, way, command, arguments, exit_code) VALUES "
            "('2020-01-01T00:00:00+00:00', 'cli', 'set', '{}', 0)"
        )
    parts = cast("WebServer", app.sessions["serve"]).parts
    parts.housekeeping()
    parts.upkeep()
    pruned = logged(events, Event.DATA_PRUNED)
    assert (pruned["events"], pruned["audit"]) == (1, 1)
    wal = paths.program_db.with_name(paths.program_db.name + "-wal")
    assert not wal.exists() or wal.stat().st_size == 0


def test_the_clean_up_removes_old_jobs_dumps_and_leftovers(
    cli: Cli, paths: AppPaths, events: pytest.LogCaptureFixture
) -> None:
    """DAT-17: the program never collects its own leftovers without bound."""
    assert cli("status").code == ExitCode.SUCCESS
    for _ in range(7):
        assert cli("dump").code == ExitCode.SUCCESS
    assert len(list(paths.dumps.iterdir())) == 5  # `dump.keep`, after each dump
    assert cli("backup").code == ExitCode.SUCCESS
    jobs = [int(str(number)) for (number,) in _rows(paths, "SELECT id FROM job ORDER BY id")]
    (paths.locks / f"job-{jobs[0]}.lock").touch()
    (paths.locks / "job-0.lock").touch()  # of a job removed long ago
    with closing(sqlite3.connect(paths.program_db)) as connection, connection:
        connection.execute("UPDATE job SET ended = '2020-01-01T00:00:00+00:00'")
        connection.execute("UPDATE job SET status = 'queued' WHERE id = ?", (jobs[1],))
    leftover = paths.data / ".program.version.k3.tmp"
    leftover.write_text("<half", encoding="utf-8")
    os.utime(leftover, (0, 0))
    app = _start(paths)
    cast("WebServer", app.sessions["serve"]).parts.housekeeping()
    # The waiting job and the newest stay, whatever their age.
    assert _rows(paths, "SELECT id FROM job ORDER BY id") == [(jobs[1],), (jobs[-1],)]
    assert not (paths.locks / f"job-{jobs[0]}.lock").exists()
    assert not (paths.locks / "job-0.lock").exists()
    assert not leftover.exists()
    assert paths.program_version.exists()
    assert logged(events, Event.DATA_PRUNED)["jobs"] == len(jobs) - 2


def test_warnings_of_any_process_reach_the_event_table(paths: AppPaths) -> None:
    _start(paths)
    logging.getLogger("app.test").warning(Event.SETTINGS_KEY_IGNORED, extra={"key": "x"})
    for handler in logging.getLogger().handlers:
        handler.flush()
    assert ("settings_key_ignored", '{"key": "x"}') in _rows(
        paths, "SELECT event, fields FROM event"
    )


# What the program may leave in /data; everything else is working data and belongs in /storage
# (DAT-01). Folders end with a slash and hold anything below them.
KNOWN_DATA = (
    "program.sqlite",
    "program.sqlite-wal",
    "program.sqlite-shm",
    "program.tinydb",  # aquarium:block tinydb
    ".instance.lock",
    "storage.id",
    "program.version",
    "update/",
    "web/",
    "locks/",
    "dumps/",
    "logs/",
    "cache/",
)


# A row of "What /data holds": entry and retention; a block's row ends with its marker.
ROW = r"^\| `([^`]+)` \| [^|]+ \| ([^|]*) \|(?: <!-- aquarium:block [\w-]+ -->)?$"


def test_everything_the_program_keeps_in_data_says_how_long(paths: AppPaths) -> None:
    """DAT-17: an entry added to KNOWN_DATA needs its row in docs/data.md, with its retention."""
    for language, part in parts(paths.program / "docs" / "data.md").items():
        held = section(part, "What /data holds", language)
        rows = {match.group(1): match.group(2).strip() for match in re.finditer(ROW, held, re.M)}
        for name in KNOWN_DATA:
            entry = name.split("/", 1)[0] + "/" if "/" in name else name
            entry = entry.removesuffix("-wal").removesuffix("-shm")
            assert rows.get(entry), f"{entry} lacks its retention in docs/data.md ({language})"


def _unknown_in_data(paths: AppPaths) -> list[str]:
    found = [p.relative_to(paths.data).as_posix() for p in paths.data.rglob("*") if p.is_file()]
    folders = [folder for folder in KNOWN_DATA if folder.endswith("/")]
    return [
        name
        for name in found
        if name not in KNOWN_DATA and not any(name.startswith(folder) for folder in folders)
    ]


def test_data_holds_only_the_known_files(cli: Cli, paths: AppPaths) -> None:
    """QUA-13: a project adds its own commands that write example data to this test."""
    assert cli("set", "log.level", "debug").code == ExitCode.SUCCESS
    assert cli("dump").code == ExitCode.SUCCESS
    assert cli("backup").code == ExitCode.SUCCESS
    assert _unknown_in_data(paths) == []


# aquarium:begin block example
def test_example_data_goes_to_storage_and_never_below_data(cli: Cli, paths: AppPaths) -> None:
    assert cli("status").code == ExitCode.SUCCESS  # the first start sets up the empty storage
    photos = paths.storage / "files" / "photos"
    photos.mkdir()
    for name in ("a.jpg", "b.jpg"):
        (photos / name).write_bytes(name.encode())
    assert cli("run", "checksum", str(photos), "--yes").code == ExitCode.SUCCESS
    assert (photos / "a.jpg.sha256").is_file()
    assert _unknown_in_data(paths) == []
    assert _rows(paths, "SELECT command, actor FROM audit") == [("run_checksum", None)]
    inside = paths.data / "photos"
    inside.mkdir()
    (inside / "a.jpg").write_bytes(b"a")
    run = cli("run", "checksum", str(inside), "--yes")
    assert run.code == ExitCode.INPUT
    assert not (inside / "a.jpg.sha256").exists()
    assert "/storage" in run.stdout


# aquarium:end block example
