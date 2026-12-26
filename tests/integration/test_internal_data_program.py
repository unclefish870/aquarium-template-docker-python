"""The program's internal data through the wired program (DAT-01, DAT-14, DAT-15, LOG-09, LOG-14).

The catalog and the texts mirrored at start, the audit log of every changing command, the upkeep of
the worker process, and the line between program data in /config and working data in /data.
"""

import io
import logging
import os
from collections.abc import Callable
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import cast

import pytest

import data_map
from app.bootstrap import Bootstrap
from app.entrypoints.application import Application, StartOptions, Terminal
from app.entrypoints.cli.run import main
from app.entrypoints.web.serve import WebServer
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from app.modules.example import (  # aquarium:block example
    ApprovalMove,  # aquarium:block example
    ApprovalState,  # aquarium:block example
    PendingApproval,  # aquarium:block example
)  # aquarium:block example
from app.modules.example.adapters.django_approvals import (  # aquarium:block example
    DjangoApprovalStore,  # aquarium:block example
)  # aquarium:block example
from app.platform import log as log_module
from app.platform.orm import stored_datetime
from blocks import ROOT
from conftest import Run, logged, program_with
from databases import live

type Cli = Callable[..., Run]


def _start(paths: AppPaths) -> Application:
    return Bootstrap(paths, {}).start(StartOptions(None, None, check_volume=False))


def _rows(paths: AppPaths, query: str) -> list[tuple[object, ...]]:
    with closing(live(paths.core_db)) as connection:
        return connection.execute(query).fetchall()


def _count(paths: AppPaths, query: str) -> int:
    ((count,),) = _rows(paths, query)
    return int(str(count))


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
    with closing(live(paths.core_db)) as connection, connection:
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


def test_the_upkeep_removes_old_entries_and_updates_the_statistics(
    paths: AppPaths, events: pytest.LogCaptureFixture
) -> None:
    app = _start(paths)
    with closing(live(paths.core_db)) as connection, connection:
        connection.execute(
            "INSERT INTO event (at, level, event, fields) VALUES ('2020-01-01T00:00:00+00:00', "
            "'warning', 'old', '{}')"
        )
        connection.execute(
            "INSERT INTO audit (at, way, command, arguments, exit_code) VALUES "
            "('2020-01-01T00:00:00+00:00', 'cli', 'set', '{}', 0)"
        )
        now = datetime.now(UTC)
        for name, days in (("kept", 89), ("gone", 91)):  # log.events_keep_days: 90 (LOG-09)
            connection.execute(
                "INSERT INTO event (at, level, event, fields) VALUES (?, 'warning', ?, '{}')",
                (stored_datetime(now - timedelta(days=days)), name),
            )
        # The newest row of each table always stays, so that its ID is never given again (DAT-11).
        connection.execute(
            "INSERT INTO event (at, level, event, fields) VALUES (?, 'warning', 'now', '{}')",
            (stored_datetime(now),),
        )
        connection.execute(
            "INSERT INTO audit (at, way, command, arguments, exit_code) VALUES "
            "(?, 'cli', 'set', '{}', 0)",
            (stored_datetime(now),),
        )
    parts = cast("WebServer", app.sessions["serve"]).parts
    parts.housekeeping()
    parts.upkeep()  # SQLite's statistics; the engine folds its log itself, no checkpoint
    pruned = logged(events, Event.DATA_PRUNED)
    assert (pruned["events"], pruned["audit"]) == (2, 1)
    assert _rows(paths, "SELECT event FROM event WHERE event IN ('kept', 'gone')") == [("kept",)]
    failed = [r.__dict__.get("detail") for r in events.records if r.msg is Event.UPKEEP_FAILED]
    assert failed == []


# aquarium:begin block example
def _approvals_to_clean() -> dict[str, PendingApproval]:
    """Requests of the example module that the clean-up finds, by what it does with them."""
    store = DjangoApprovalStore()
    now, old = datetime.now(UTC), datetime(2020, 1, 1, tzinfo=UTC)
    approvals = {
        name: PendingApproval.submit("pay", old, timedelta(hours=1))
        for name in ("lapsed", "rejected", "sending")
    }
    approvals["fresh"] = PendingApproval.submit("pay", now, timedelta(days=1))
    approvals["recent"] = PendingApproval.submit(
        "pay", now - timedelta(hours=2), timedelta(hours=1)
    )
    for approval in approvals.values():
        store.add(approval)
    rejected, sending = approvals["rejected"], approvals["sending"]
    rejecting = store.target(rejected.state, ApprovalMove.REJECT)
    assert store.change(rejected.reject(old, rejecting), was=ApprovalState.WAITING)
    approving = store.target(sending.state, ApprovalMove.APPROVE)
    assert store.change(sending.approve(old, approving), was=ApprovalState.WAITING)
    return approvals


def _check_approvals_cleaned(
    approvals: dict[str, PendingApproval], events: pytest.LogCaptureFixture
) -> None:
    """Expired and ended long ago: gone. `sending` stays until a person resolves it."""
    store = DjangoApprovalStore()
    states = {name: store.get(approval.id) for name, approval in approvals.items()}
    assert states["lapsed"] is None
    assert states["rejected"] is None
    assert states["sending"].state is ApprovalState.SENDING  # type: ignore[union-attr]  # the test made it, so it is there
    assert states["fresh"] == approvals["fresh"]
    assert states["recent"].state is ApprovalState.EXPIRED  # type: ignore[union-attr]  # the test made it, so it is there
    assert logged(events, Event.DATA_PRUNED)["approvals"] == 2


# aquarium:end block example
def test_the_clean_up_removes_old_jobs_exports_and_leftovers(
    cli: Cli, paths: AppPaths, events: pytest.LogCaptureFixture
) -> None:
    """DAT-17: the program never collects its own leftovers without bound."""
    assert cli("status").code == ExitCode.SUCCESS
    for _ in range(2):  # with --json each file waits for a download
        assert cli("export", "job", "--json").code == ExitCode.SUCCESS
    exported = sorted((paths.config / "outbox" / "downloads" / "terminal").iterdir())
    assert len(exported) == 2
    os.utime(exported[0], (0, 0))  # nobody fetched it for more than five minutes
    assert cli("backup").code == ExitCode.SUCCESS
    jobs = [int(str(number)) for (number,) in _rows(paths, "SELECT id FROM job ORDER BY id")]
    (paths.locks / f"job-{jobs[0]}.lock").touch()
    (paths.locks / "job-0.lock").touch()  # of a job removed long ago
    with closing(live(paths.core_db)) as connection, connection:
        connection.execute("UPDATE job SET ended = '2020-01-01T00:00:00+00:00'")
        connection.execute("UPDATE job SET status = 'queued' WHERE id = ?", (jobs[1],))
    leftover = paths.config / ".program.version.k3.tmp"
    leftover.write_text("<half", encoding="utf-8")
    os.utime(leftover, (0, 0))
    # On /data only the file gateway's own part files go; a file of the same pattern without the
    # random digits is someone else's and stays, like every working file.
    part = paths.data / "files" / ".report.csv.0a1b2c3d.part"
    foreign = paths.data / "files" / ".report.csv.part"
    work = paths.data / "files" / "report.csv"
    for file in (part, foreign, work):
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(b"half")
        os.utime(file, (0, 0))
    app = _start(paths)
    parts = cast("WebServer", app.sessions["serve"]).parts
    approvals = _approvals_to_clean()  # aquarium:block example
    parts.housekeeping()
    parts.tidy_exports()
    _check_approvals_cleaned(approvals, events)  # aquarium:block example
    assert [path.exists() for path in exported] == [False, True]
    # The waiting job and the newest stay, whatever their age.
    assert _rows(paths, "SELECT id FROM job ORDER BY id") == [(jobs[1],), (jobs[-1],)]
    assert not (paths.locks / f"job-{jobs[0]}.lock").exists()
    assert not (paths.locks / "job-0.lock").exists()
    assert not leftover.exists()
    assert paths.program_version.exists()
    assert [file.exists() for file in (part, foreign, work)] == [False, True, True]
    assert logged(events, Event.DATA_PRUNED)["jobs"] == len(jobs) - 2
    assert logged(events, Event.DATA_PRUNED)["part_files"] == 1
    # The log masks a field whose name holds a word like "token" (LOG-11): a count must not hide.
    counts = logged(events, Event.DATA_PRUNED)
    assert "oauth_rows" in counts  # aquarium:block external-access
    assert not [key for key in counts if any(word in key for word in log_module._SENSITIVE)]


def test_the_clean_up_bounds_events_audit_and_jobs_by_number_and_warns(
    tmp_path: Path, events: pytest.LogCaptureFixture
) -> None:
    """LOG-09, LOG-14, DAT-17: a flood inside the days the tables keep their rows loses its oldest
    ones, with a warning for each table; the audit log's too, as the security trail."""
    paths = program_with(tmp_path, "events_keep_max: 100000", "events_keep_max: 3")
    config = paths.program / "config" / "backend" / "app_config.yaml"
    text = config.read_text(encoding="utf-8")
    for old, new in (
        ("audit_keep_max: 1000000", "audit_keep_max: 2"),
        ("keep_max: 10000 ", "keep_max: 2 "),
    ):
        assert old in text
        text = text.replace(old, new)
    config.write_text(text, encoding="utf-8")
    app = _start(paths)
    now = stored_datetime(datetime.now(UTC))
    with closing(live(paths.core_db)) as connection, connection:
        for number in range(6):
            connection.execute(
                "INSERT INTO event (at, level, event, fields) VALUES (?, 'warning', 'flood', ?)",
                (now, f'{{"n": {number}}}'),
            )
            connection.execute(
                "INSERT INTO audit (at, way, command, arguments, exit_code) VALUES "
                "(?, 'cli', 'set', ?, 0)",
                (now, f'{{"n": {number}}}'),
            )
        connection.execute("UPDATE job SET status = 'finished', ended = ?", (now,))
    for _ in range(4):  # the jobs the program queued itself count as well
        terminal = Terminal(io.StringIO(), io.StringIO(), io.StringIO())
        code = main(["export", "job", "--json"], Bootstrap(paths, {}), terminal)
        assert code == ExitCode.SUCCESS
    parts = cast("WebServer", app.sessions["serve"]).parts
    events.clear()
    parts.housekeeping()
    capped = {r.__dict__["table"]: r.__dict__ for r in events.records if r.msg is Event.DATA_CAPPED}
    assert set(capped) == {"event", "audit", "job"}
    assert capped["audit"]["most"] == 2
    assert capped["audit"]["removed"] >= 4
    assert _count(paths, "SELECT count(*) FROM audit") == 2
    assert _count(paths, "SELECT count(*) FROM event WHERE event = 'flood'") <= 3
    assert _count(paths, "SELECT count(*) FROM job WHERE status = 'finished'") == 2
    events.clear()
    parts.housekeeping()
    assert Event.DATA_CAPPED not in [r.msg for r in events.records]  # nothing beyond it: no warning


def test_warnings_of_any_process_reach_the_event_table(paths: AppPaths) -> None:
    _start(paths)
    logging.getLogger("app.test").warning(Event.SETTINGS_KEY_IGNORED, extra={"key": "x"})
    for handler in logging.getLogger().handlers:
        handler.flush()
    assert ("settings_key_ignored", '{"key": "x"}') in _rows(
        paths, "SELECT event, fields FROM event"
    )


# What the program may leave in /config, from the data map; everything else is working data and
# belongs in /data (DAT-01). Folders end with a slash and hold anything below them.
KNOWN_DATA = data_map.known_files(data_map.load(ROOT))


def _unknown_in_data(paths: AppPaths) -> list[str]:
    found = [p.relative_to(paths.config).as_posix() for p in paths.config.rglob("*") if p.is_file()]
    return [name for name in found if not data_map.is_known(name, KNOWN_DATA)]


def test_data_holds_only_the_known_files(cli: Cli, paths: AppPaths) -> None:
    """QUA-13: a project adds its own commands that write example data to this test."""
    assert cli("set", "log.level", "debug").code == ExitCode.SUCCESS
    assert cli("export", "job", "--json").code == ExitCode.SUCCESS  # waits for its download
    assert cli("backup").code == ExitCode.SUCCESS
    assert _unknown_in_data(paths) == []


# aquarium:begin block example
def test_example_data_goes_to_the_data_volume_and_never_below_config(
    cli: Cli, paths: AppPaths
) -> None:
    assert cli("status").code == ExitCode.SUCCESS  # the first start sets up the empty data volume
    photos = paths.data / "files" / "photos"
    photos.mkdir()
    for name in ("a.jpg", "b.jpg"):
        (photos / name).write_bytes(name.encode())
    assert cli("run", "checksum", str(photos), "--yes").code == ExitCode.SUCCESS
    assert (photos / "a.jpg.sha256").is_file()
    assert _unknown_in_data(paths) == []
    assert _rows(paths, "SELECT command, actor FROM audit") == [("run_checksum", None)]
    inside = paths.config / "photos"
    inside.mkdir()
    (inside / "a.jpg").write_bytes(b"a")
    run = cli("run", "checksum", str(inside), "--yes")  # /config is no working data at all
    assert run.code == ExitCode.INPUT
    assert not (inside / "a.jpg.sha256").exists()
    assert "never in /config" in run.stderr


# aquarium:end block example
