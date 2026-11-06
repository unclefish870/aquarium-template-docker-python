"""The event table, the audit log and the mirror of catalog and texts (LOG-09, LOG-14, DAT-15)."""

import logging
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.kernel.events import Event
from app.platform.audit import AuditLog, Way
from app.platform.database import Database
from app.platform.event_table import (
    EventSink,
    EventTable,
    EventTableHandler,
    EventWriter,
    StoredEvent,
)
from app.platform.log import MASK, ErrorIdFilter, SecretFilter
from app.platform.secrets import SecretRegistry
from app.platform.shipped import CommandRow, mirror_catalog, mirror_texts, read_texts
from databases import program_database

NOW = datetime(2026, 10, 26, 12, tzinfo=UTC)


@pytest.fixture
def database(tmp_path: Path) -> Database:
    database = program_database(tmp_path / "program.sqlite", tmp_path / "locks")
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
    assert second.latest(1)[0].id > newest  # AUTOINCREMENT: an ID is never given twice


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
        with database.transaction() as connection:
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
    assert audit.prune(NOW + timedelta(seconds=1)) == 2
    assert audit.latest(10) == []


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
