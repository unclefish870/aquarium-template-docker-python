"""The event table, the audit log and the mirror of catalog and texts (LOG-09, LOG-14, DAT-15)."""

import logging
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.kernel.events import Event
from app.platform.audit import AuditLog, Way
from app.platform.database import Database
from app.platform.event_table import EventTable, EventTableHandler, StoredEvent
from app.platform.log import MASK, ErrorIdFilter, SecretFilter
from app.platform.secrets import SecretRegistry
from app.platform.shipped import CommandRow, mirror_catalog, mirror_texts, read_texts
from conftest import ROOT

NOW = datetime(2026, 10, 26, 12, tzinfo=UTC)


@pytest.fixture
def database(tmp_path: Path) -> Database:
    database = Database(
        tmp_path / "program.sqlite", ROOT / "data" / "migrations" / "program", tmp_path / "locks"
    )
    database.migrate()
    return database


def _record(msg: object, level: int = logging.INFO, **extra: object) -> logging.LogRecord:
    record = logging.LogRecord("app.test", level, __file__, 1, msg, (), None)
    record.__dict__.update(extra)
    return record


def _handled(table: EventTable, *records: logging.LogRecord, **options: object) -> None:
    handler = EventTableHandler(table, **options)  # type: ignore[arg-type]
    for record in records:
        handler.handle(record)
    handler.close()


def test_the_table_keeps_warnings_and_chosen_events(database: Database) -> None:
    table = EventTable(database)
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


def test_a_flood_of_warnings_never_pushes_an_error_out(database: Database) -> None:
    table = EventTable(database)
    floods = [_record(Event.SETTINGS_KEY_IGNORED, logging.WARNING, key=k) for k in "abcde"]
    _handled(table, _record(Event.COMMAND_FAILED, logging.ERROR, error="first"), *floods)
    assert [e.fields for e in table.latest(2)] == [{"key": "e"}, {"key": "d"}, {"error": "first"}]


def test_every_process_sees_the_same_events_and_ids_are_never_reused(database: Database) -> None:
    first, second = EventTable(database), EventTable(database)
    first.add([StoredEvent(0, NOW - timedelta(days=40), "warning", "old", None, {})])
    second.add([StoredEvent(0, NOW, "warning", "new", None, {"n": 1})])
    assert [e.event for e in first.latest(10)] == ["new", "old"]
    newest = first.latest(1)[0].id
    assert first.prune(NOW - timedelta(days=30)) == 1
    second.add([StoredEvent(0, NOW, "error", "later", "E-0002", {})])
    assert [e.event for e in second.after(0, 10)] == ["new", "later"]
    assert second.latest(1)[0].id > newest  # AUTOINCREMENT: an ID is never given twice


def test_secrets_are_masked_before_they_are_stored(database: Database) -> None:
    table = EventTable(database)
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


def test_an_event_left_out_is_never_stored(database: Database) -> None:
    table = EventTable(database)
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
    table = EventTable(database)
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
    missing = Database(tmp_path / "empty.sqlite", tmp_path / "none", tmp_path)  # no tables
    _handled(EventTable(missing), _record(Event.COMMAND_FAILED, logging.ERROR))
    assert "event=event_table_failed entries=1" in capsys.readouterr().err


def test_flush_waits_for_records_queued_by_other_threads(database: Database) -> None:
    table = EventTable(database)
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
    assert mirror_catalog(database, _rows("set", "restore"), NOW)
    assert not mirror_catalog(database, _rows("set", "restore"), NOW)
    assert mirror_catalog(database, _rows("set"), NOW)
    with database.connect() as connection:
        rows = connection.execute("SELECT key, current FROM command ORDER BY key").fetchall()
        arguments = connection.execute("SELECT command, name FROM command_argument").fetchall()
    assert rows == [("restore", 0), ("set", 1)]  # kept for the references to it
    assert arguments == [("set", "x")]


def test_the_texts_are_read_back_from_the_database(database: Database) -> None:
    texts = {"en": {"a.b": "one", "c": "two"}, "de": {"a.b": "eins", "c": "zwei"}}
    assert mirror_texts(database, texts, NOW)
    assert not mirror_texts(database, texts, NOW)
    assert read_texts(database) == texts
    assert mirror_texts(database, {"en": {"a.b": "one"}}, NOW)
    assert read_texts(database) == {"en": {"a.b": "one"}}


def test_the_audit_log_keeps_who_changed_what(database: Database) -> None:
    mirror_catalog(database, _rows("restore"), NOW)
    audit = AuditLog(database, lambda: NOW)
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


def test_the_audit_log_refers_only_to_known_commands(database: Database) -> None:
    audit = AuditLog(database, lambda: NOW)
    with pytest.raises(Exception, match="FOREIGN KEY"):
        audit.record(actor=None, way=Way.CLI, command="unknown", arguments={}, exit_code=0)
