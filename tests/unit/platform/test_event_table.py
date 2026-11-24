"""The event table, the audit log and the mirror of catalog and texts (LOG-09, LOG-14, DAT-15)."""

import logging
import sys
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.kernel.events import Event
from app.platform.audit import AuditLog, Way
from app.platform.database import Database
from app.platform.event_table import (
    TRACEBACK_MAX,
    EventSink,
    EventSpool,
    EventTable,
    EventTableHandler,
    EventWriter,
    StoredEvent,
    shortened,
    take_spool,
)
from app.platform.log import MASK, ErrorIdFilter, SecretFilter
from app.platform.secrets import SecretRegistry
from app.platform.shipped import CommandRow, mirror_catalog, mirror_texts, read_texts
from databases import core_database, written

NOW = datetime(2026, 10, 26, 12, tzinfo=UTC)


@pytest.fixture
def database(tmp_path: Path) -> Database:
    database = core_database(tmp_path / "core.sqlite", tmp_path / "locks")
    return database


def _record(msg: object, level: int = logging.INFO, **extra: object) -> logging.LogRecord:
    record = logging.LogRecord("app.test", level, __file__, 1, msg, (), None)
    record.__dict__.update(extra)
    return record


def _handled(table: EventSink, *records: logging.LogRecord, **options: object) -> None:
    handler = EventTableHandler(table, **options)  # type: ignore[arg-type]
    for record in records:
        handler.handle(record)
    handler.close()


def _stored(number: int, text: str = "") -> StoredEvent:
    fields = {"n": number, "text": text}
    return StoredEvent(0, NOW, "warning", "process_failed", None, fields, None)


def test_a_spool_gives_back_what_was_added_and_is_empty_after(tmp_path: Path) -> None:
    spool = EventSpool(tmp_path / "events.jsonl")
    spool.add([_stored(1), _stored(2)])
    spool.add([_stored(3)])
    assert [entry.fields["n"] for entry in take_spool(tmp_path / "events.jsonl")] == [1, 2, 3]
    assert take_spool(tmp_path / "events.jsonl") == []
    assert not list(tmp_path.iterdir())


def test_a_spool_nobody_takes_stops_growing_and_says_so_once(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """LOG-09: the spool lies in memory (tmpfs); a restore or a locked database must not fill it."""
    path = tmp_path / "events.jsonl"
    spool = EventSpool(path, most=2_000)
    for number in range(100):
        spool.add([_stored(number, "x" * 100)])
    assert path.stat().st_size <= 2_000  # the newest are dropped, the first show how it began
    kept = [entry.fields["n"] for entry in take_spool(path)]
    assert kept == list(range(len(kept))) and 0 < len(kept) < 100
    err = capsys.readouterr().err
    assert err.count("event=event_spool_full") == 1  # once, not once per entry
    assert f"spool={path.name}" in err
    assert "dropped" not in err  # the number comes with the entry, when it can be stored


def test_the_entries_a_full_spool_dropped_are_counted_in_an_entry_of_their_own(
    tmp_path: Path,
) -> None:
    path = tmp_path / "events.jsonl"
    spool = EventSpool(path, most=2_000)
    for number in range(100):
        spool.add([_stored(number, "x" * 100)])
    kept = len(take_spool(path))
    spool.add([_stored(1000)])  # room again: the count goes first, then the entry
    marker, entry = take_spool(path)
    assert (marker.event, marker.level) == ("event_spool_dropped", "warning")
    assert marker.fields == {"spool": path.name, "dropped": 100 - kept}
    assert entry.fields["n"] == 1000
    spool.add([_stored(1001)])  # said once: nothing more is announced
    assert [e.event for e in take_spool(path)] == ["process_failed"]


def test_a_spool_with_room_never_drops_and_never_announces(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "events.jsonl"
    spool = EventSpool(path, most=100_000)
    for number in range(50):
        spool.add([_stored(number)])
        if number % 10 == 0:
            take_spool(path)
    assert capsys.readouterr().err == ""
    assert all(entry.event == "process_failed" for entry in take_spool(path))


@pytest.mark.usefixtures("database")
def test_the_table_keeps_warnings_and_chosen_events() -> None:
    table = EventTable()
    _handled(
        table,
        _record(Event.RUN_STARTED),
        _record(Event.RUN_FINISHED, exit_code=0),
        _record(Event.SETTINGS_KEY_IGNORED, logging.WARNING, key="x"),
        _record(Event.COMMAND_FAILED, logging.ERROR, error_id="E-0001", error="x"),
        events=[Event.RUN_FINISHED],
    )
    entries = table.latest(10)
    assert [(e.event, e.level, e.error_id) for e in entries] == [
        ("command_failed", "error", "E-0001"),
        ("settings_key_ignored", "warning", None),
        ("run_finished", "info", None),
    ]
    assert entries[0].fields == {"error": "x"}
    assert [e.id for e in table.after(entries[1].id, 10)] == [entries[0].id]


@pytest.mark.usefixtures("database")
def test_a_flood_of_warnings_never_pushes_an_error_out() -> None:
    table = EventTable()
    floods = [_record(Event.SETTINGS_KEY_IGNORED, logging.WARNING, key=k) for k in "abcde"]
    _handled(table, _record(Event.COMMAND_FAILED, logging.ERROR, error="first"), *floods)
    assert [e.fields for e in table.latest(2)] == [{"key": "e"}, {"key": "d"}, {"error": "first"}]


@pytest.mark.usefixtures("database")
def test_every_process_sees_the_same_events_and_ids_are_never_reused() -> None:
    first, second = EventTable(), EventTable()
    first.add([StoredEvent(0, NOW - timedelta(days=40), "warning", "old", None, {})])
    second.add([StoredEvent(0, NOW, "warning", "new", None, {"n": 1})])
    assert [e.event for e in first.latest(10)] == ["new", "old"]
    newest = first.latest(1)[0].id
    assert first.prune(NOW - timedelta(days=30)) == 1
    second.add([StoredEvent(0, NOW, "error", "later", "E-0002", {})])
    assert [e.event for e in second.after(0, 10)] == ["new", "later"]
    assert second.latest(1)[0].id > newest  # the newest row stays: an ID is never given twice


@pytest.mark.usefixtures("database")
def test_the_oldest_events_beyond_the_number_go_and_the_newest_stay() -> None:
    """LOG-09: `log.events_keep_max` bounds a flood inside the days the table keeps its entries."""
    table = EventTable()
    table.add([_stored(number) for number in range(5)])
    assert (table.cap(10), table.cap(5)) == (0, 0)
    assert table.cap(2) == 3
    assert [entry.fields["n"] for entry in table.latest(10)] == [4, 3]
    assert table.cap(2) == 0
    assert table.cap(1) == 1
    assert [entry.fields["n"] for entry in table.latest(10)] == [4]  # the newest always stays
    table.add([_stored(5)])
    assert table.latest(1)[0].id > 5  # an ID is never given twice


@pytest.mark.usefixtures("database")
def test_secrets_are_masked_before_they_are_stored() -> None:
    table = EventTable()
    registry = SecretRegistry()
    registry.add("hunter2")
    handler = EventTableHandler(table)
    handler.addFilter(ErrorIdFilter())
    handler.addFilter(SecretFilter(registry))
    handler.handle(
        _record(Event.COMMAND_FAILED, logging.ERROR, password="x", detail="token hunter2")
    )
    handler.close()
    (entry,) = table.latest(1)
    assert entry.fields == {"password": MASK, "detail": f"token {MASK}"}
    assert entry.error_id is not None  # ErrorIdFilter gave it one


@pytest.mark.usefixtures("database")
def test_an_event_left_out_is_never_stored() -> None:
    table = EventTable()
    _handled(
        table,
        _record(Event.WEB_SETUP_CODE, logging.WARNING, code="9CZR-G8TG"),
        _record(Event.SETTINGS_KEY_IGNORED, logging.WARNING, key="x"),
        left_out=[Event.WEB_SETUP_CODE],
    )
    assert [e.event for e in table.latest(10)] == ["settings_key_ignored"]


def test_a_log_call_inside_a_write_transaction_never_waits_for_its_own_lock(
    database: Database,
) -> None:
    table = EventTable()
    handler = EventTableHandler(table)
    logger = logging.getLogger("app.test.event_table")
    logger.addHandler(handler)
    try:
        with written(database) as connection:
            connection.execute("INSERT INTO shipped VALUES ('x', 'y', 'z')")
            logger.warning(Event.SETTINGS_KEY_IGNORED, extra={"key": "inside"})
        handler.flush()
    finally:
        logger.removeHandler(handler)
        handler.close()
    assert [e.fields for e in table.latest(1)] == [{"key": "inside"}]


def test_an_unwritable_table_is_reported_on_stderr_not_through_logging(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    missing = Database(tmp_path / "empty.sqlite", tmp_path)  # no tables
    _handled(EventWriter(missing), _record(Event.COMMAND_FAILED, logging.ERROR))
    assert "event=event_table_failed entries=1" in capsys.readouterr().err


@pytest.mark.usefixtures("database")
def test_flush_waits_for_records_queued_by_other_threads() -> None:
    table = EventTable()
    handler = EventTableHandler(table)
    threads = [
        threading.Thread(
            target=lambda n=n: handler.handle(
                _record(Event.SETTINGS_KEY_IGNORED, logging.WARNING, key=str(n))
            )
        )
        for n in range(20)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    handler.flush()
    assert len(table.after(0, 100)) == 20
    handler.close()


def _rows(*keys: str) -> list[CommandRow]:
    return [
        CommandRow(k, k.replace("_", " "), "admin", True, False, (("x", "text"),)) for k in keys
    ]


def test_the_catalog_is_loaded_only_when_it_changed(database: Database) -> None:
    assert mirror_catalog(database.migration_lock, _rows("set", "restore"), NOW)
    assert not mirror_catalog(database.migration_lock, _rows("set", "restore"), NOW)
    assert mirror_catalog(database.migration_lock, _rows("set"), NOW)
    with database.connect() as connection:
        rows = connection.execute("SELECT key, current FROM command ORDER BY key").fetchall()
        arguments = connection.execute("SELECT command, name FROM command_argument").fetchall()
    assert rows == [("restore", 0), ("set", 1)]  # kept for the references to it
    assert arguments == [("set", "x")]


def test_the_texts_are_read_back_from_the_database(database: Database) -> None:
    texts = {"en": {"a.b": "one", "c": "two"}, "de": {"a.b": "eins", "c": "zwei"}}
    assert mirror_texts(database.migration_lock, texts, NOW)
    assert not mirror_texts(database.migration_lock, texts, NOW)
    assert read_texts() == texts
    assert mirror_texts(database.migration_lock, {"en": {"a.b": "one"}}, NOW)
    assert read_texts() == {"en": {"a.b": "one"}}


def test_the_audit_log_keeps_who_changed_what(database: Database) -> None:
    mirror_catalog(database.migration_lock, _rows("restore"), NOW)
    audit = AuditLog(lambda: NOW)
    audit.record(
        actor="anna", way=Way.WEB, command="restore", arguments={"name": "b1"}, exit_code=0
    )
    audit.record(
        actor=None,
        way=Way.CLI,
        command="restore",
        arguments={},
        exit_code=4,
        error="backup_not_found",
    )
    newest, first = audit.latest(10)
    assert (first.actor, first.way, first.arguments, first.exit_code) == (
        "anna",
        Way.WEB,
        {"name": "b1"},
        0,
    )
    assert (newest.actor, newest.way, newest.error) == (None, Way.CLI, "backup_not_found")
    # The newest entry stays, so that its ID is never given again (DAT-11).
    assert audit.prune(NOW + timedelta(seconds=1)) == 1
    assert [entry.id for entry in audit.latest(10)] == [newest.id]


def test_the_oldest_audit_entries_beyond_the_number_go(database: Database) -> None:
    """LOG-14: `log.audit_keep_max` bounds the audit log; the newest entries stay."""
    mirror_catalog(database.migration_lock, _rows("set"), NOW)
    audit = AuditLog(lambda: NOW)
    for number in range(4):
        audit.record(actor="anna", way=Way.WEB, command="set", arguments={"n": number}, exit_code=0)
    assert audit.cap(4) == 0
    assert audit.cap(2) == 2
    assert [entry.arguments for entry in audit.latest(10)] == [{"n": 3}, {"n": 2}]


@pytest.mark.usefixtures("database")
def test_the_audit_log_refers_only_to_known_commands() -> None:
    audit = AuditLog(lambda: NOW)
    with pytest.raises(Exception, match="FOREIGN KEY"):
        audit.record(actor=None, way=Way.CLI, command="unknown", arguments={}, exit_code=0)


@pytest.mark.usefixtures("database")
def test_during_a_restore_the_records_wait_and_are_stored_afterwards() -> None:
    """BAK-04: the records of the restore itself land in the restored database."""
    restoring = threading.Event()
    restoring.set()
    table = EventTable()
    handler = EventTableHandler(table, paused=restoring.is_set)
    handler.handle(_record(Event.SETTINGS_KEY_IGNORED, logging.WARNING, key="x"))
    time.sleep(0.2)
    assert table.after(0, 10) == []
    restoring.clear()
    handler.flush()
    handler.close()
    assert [entry.event for entry in table.after(0, 10)] == ["settings_key_ignored"]


@pytest.mark.usefixtures("database")
def test_a_flood_during_a_restore_keeps_the_first_entries_and_says_how_many_were_dropped() -> None:
    """DAT-17: the queue of a restore that lasts is bounded; the table tells what it lost."""
    restoring = threading.Event()
    restoring.set()
    table = EventTable()
    handler = EventTableHandler(table, paused=restoring.is_set, most=3)
    for number in range(8):
        handler.handle(_record(Event.SETTINGS_KEY_IGNORED, logging.WARNING, key=str(number)))
    restoring.clear()
    handler.flush()
    handler.close()
    stored = table.after(0, 20)
    assert [(e.event, e.fields) for e in stored] == [
        ("event_spool_dropped", {"spool": "queue", "dropped": 5}),
        ("settings_key_ignored", {"key": "0"}),
        ("settings_key_ignored", {"key": "1"}),
        ("settings_key_ignored", {"key": "2"}),
    ]


def test_the_writer_of_serve_stores_entries_as_the_orm_reads_them(database: Database) -> None:
    """LOG-09: `serve` loads no Django; its entries read back like every other one."""
    at = datetime(2026, 11, 5, 21, 30, 15, 120000, tzinfo=UTC)
    whole = at.replace(microsecond=0)  # Django stores a whole second without its fraction
    fields = {"b": 1, "a": Path("/x")}
    EventWriter(database).add([StoredEvent(0, at, "warning", "child_restarted", None, fields)])
    EventWriter(database).add([StoredEvent(0, whole, "info", "web_started", "E-1", {})])
    EventTable().add([StoredEvent(0, at, "warning", "child_restarted", None, fields)])
    first, second, third = EventTable().after(0, 10)
    assert (first.at, first.fields) == (third.at, third.fields) == (at, {"a": "/x", "b": 1})
    assert (second.at, second.error_id) == (whole, "E-1")
    assert EventTable().prune(at) == 1  # the whole second is older; the same moment is not


def test_the_writer_of_serve_keeps_a_traceback_as_the_orm_does(database: Database) -> None:
    """LOG-05: an error `serve` records shows its traceback like one of any other process."""
    EventWriter(database).add([StoredEvent(0, NOW, "error", "x", "E-1", {"a": 1}, "Trace\nX")])
    EventTable().add([StoredEvent(0, NOW, "error", "x", "E-2", {"a": 1}, "Trace\nX")])
    first, second = EventTable().after(0, 10)
    assert (first.fields, first.traceback) == (second.fields, second.traceback)
    assert (first.fields, first.traceback) == ({"a": 1}, "Trace\nX")


def _failed(message: str) -> logging.LogRecord:
    try:
        raise OSError(message)
    except OSError:
        record = _record(Event.COMMAND_FAILED, logging.ERROR, detail=message)
        record.exc_info = sys.exc_info()
    return record


@pytest.mark.usefixtures("database")
def test_an_error_keeps_its_masked_traceback_apart_from_its_fields() -> None:
    """LOG-05, LOG-11: the traceback of `type error`, never with a secret, never in the fields."""
    table = EventTable()
    registry = SecretRegistry()
    registry.add("hunter2")
    handler = EventTableHandler(table)
    handler.addFilter(ErrorIdFilter())
    handler.addFilter(SecretFilter(registry))
    handler.handle(_failed("disk of hunter2 full"))
    handler.handle(_record(Event.COMMAND_FAILED, logging.ERROR, traceback="not a field"))
    handler.handle(_record(Event.SETTINGS_KEY_IGNORED, logging.WARNING, key="x"))
    handler.close()
    failed, without, plain = table.after(0, 10)
    assert failed.fields == {"detail": f"disk of {MASK} full", "exc_type": "OSError"}
    assert failed.traceback is not None
    assert failed.traceback.endswith(f"OSError: disk of {MASK} full")
    assert "hunter2" not in failed.traceback
    assert (without.fields, without.traceback) == ({}, None)
    assert plain.traceback is None


def test_a_masked_text_a_library_formatted_first_is_masked_again() -> None:
    registry = SecretRegistry()
    registry.add("hunter2")
    record = _failed("hunter2")
    record.exc_text = "Traceback\nOSError: hunter2"  # formatted by a handler without the filter
    SecretFilter(registry).filter(record)
    assert record.exc_text == f"Traceback\nOSError: {MASK}"


def test_a_long_traceback_loses_its_start_and_keeps_its_end() -> None:
    long = "x" * (TRACEBACK_MAX * 2) + "OSError: the end"
    kept = shortened(long)
    assert len(kept) == TRACEBACK_MAX
    assert kept.startswith(f"[{len(long) - TRACEBACK_MAX} characters left out]\n")
    assert kept.endswith("OSError: the end")
    assert shortened("short") == "short"


@pytest.mark.usefixtures("database")
def test_page_filters_newest_first_and_error_finds_any_case() -> None:
    table = EventTable()
    table.add(
        [
            StoredEvent(0, NOW - timedelta(hours=3), "info", "job_started", None, {}),
            StoredEvent(0, NOW - timedelta(hours=2), "warning", "x", None, {}),
            StoredEvent(0, NOW - timedelta(hours=1), "error", "y", "E-00AB", {}, "T"),
            StoredEvent(0, NOW, "error", "y", "E-00CD", {}),
        ]
    )
    ids = [e.id for e in table.page(limit=None)]
    assert ids == sorted(ids, reverse=True)
    assert [e.event for e in table.page(limit=None, levels=("warning", "error"))] == ["y", "y", "x"]
    assert [e.error_id for e in table.page(limit=1, event="y")] == ["E-00CD"]
    assert [e.error_id for e in table.page(limit=None, error_id="e-00ab")] == ["E-00AB"]
    window = table.page(limit=None, since=NOW - timedelta(hours=2), until=NOW)
    assert [e.event for e in window] == ["y", "x"]
    assert [e.event for e in table.page(limit=None, before=ids[1])] == ["x", "job_started"]
    found = table.error("e-00ab")
    assert found is not None
    assert (found.error_id, found.traceback) == ("E-00AB", "T")
    assert table.error("E-FFFF") is None
