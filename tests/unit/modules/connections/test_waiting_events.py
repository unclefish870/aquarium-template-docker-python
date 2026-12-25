"""The events that wait for a webhook, in their table (UI-20, LOG-09)."""

import json
import logging
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.kernel.events import Event
from app.modules.connections.adapters import waiting_events
from app.modules.connections.adapters.waiting_events import EventStore, WaitingEvents
from app.platform.config_files import ConfigFiles
from app.platform.database import Database, DatabaseError
from app.platform.event_table import KEPT_EVENTS, EventTable, EventTableHandler, StoredEvent
from databases import core_database, written

NOW = datetime(2026, 12, 25, 12, tzinfo=UTC)
OFFERED = ("job_finished", "memory_stage", "settings_changed")


@pytest.fixture
def database(tmp_path: Path) -> Database:
    return core_database(tmp_path / "core.sqlite", tmp_path)


@pytest.fixture
def waiting(database: Database) -> WaitingEvents:
    assert database is not None
    return WaitingEvents(lambda: None, OFFERED)


def _entry(event: str, level: str = "info", **fields: object) -> StoredEvent:
    return StoredEvent(0, NOW, level, event, None, fields, None)


def test_only_offered_events_wait_oldest_first_until_they_are_forgotten(
    waiting: WaitingEvents, tmp_path: Path
) -> None:
    waiting.add([_entry("job_finished", job=3, path=tmp_path), _entry("backup_failed", "error")])
    waiting.add([_entry("memory_stage", "warning", stage=2)])
    taken = waiting.take()
    assert [(e.event, e.at, e.fields) for e in taken] == [
        ("job_finished", NOW, {"job": 3, "path": str(tmp_path)}),
        ("memory_stage", NOW, {"stage": 2}),
    ]
    assert waiting.take() == taken  # until its deliveries are stored
    waiting.add([_entry("job_finished", job=4)])  # logged meanwhile
    waiting.forget(taken)
    assert [e.fields for e in waiting.take()] == [{"job": 4}]


def test_an_error_names_its_id_and_not_what_only_the_event_table_adds(
    waiting: WaitingEvents,
) -> None:
    fields = {"job": 3, "exc_type": "OSError"}
    waiting.add([StoredEvent(0, NOW, "error", "job_finished", "ab12", fields, "Traceback")])
    assert waiting.take()[0].fields == {"job": 3, "error_id": "ab12"}


def test_a_full_table_keeps_the_first_events_and_takes_new_ones_once_there_is_room(
    waiting: WaitingEvents, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without a running worker nobody takes them: the database never fills (DAT-17)."""
    monkeypatch.setattr(waiting_events, "MOST", 3)
    waiting.add([_entry("job_finished", job=n) for n in range(2)])
    waiting.add([_entry("job_finished", job=n) for n in range(2, 9)])
    waiting.add([_entry("job_finished", job=9)])
    taken = waiting.take()
    assert [e.fields["job"] for e in taken] == [0, 1, 2]
    waiting.forget(taken)
    waiting.add([_entry("job_finished", job=10)])
    assert [e.fields["job"] for e in waiting.take()] == [10]


def test_the_files_of_an_older_version_are_taken_over_once(
    waiting: WaitingEvents, tmp_path: Path
) -> None:
    spool = tmp_path / waiting_events.OLD_FOLDER / "spool"
    spool.mkdir(parents=True)
    old = {"event": "job_finished", "at": NOW.timestamp(), "fields": {"job": 1}}
    (spool / "2-new.json").write_text(json.dumps({**old, "fields": {"job": 2}}), encoding="utf-8")
    (spool / "1-old.json").write_text(json.dumps(old), encoding="utf-8")
    (spool / "0-broken.json").write_text("{", encoding="utf-8")
    (spool / "3-list.json").write_text("[]", encoding="utf-8")
    files = ConfigFiles(tmp_path)
    assert waiting.take_over(files) == 2
    assert [(e.at, e.fields["job"]) for e in waiting.take()] == [(NOW, 1), (NOW, 2)]
    assert not (tmp_path / waiting_events.OLD_FOLDER).exists()
    assert waiting.take_over(files) == 0


def test_the_event_table_keeps_what_it_kept_and_the_webhooks_get_theirs(
    waiting: WaitingEvents,
) -> None:
    table = EventTable()
    EventStore(table, waiting).add(
        [
            _entry("memory_stage", "warning"),
            _entry("settings_changed"),  # offered, but no event of the event table
            _entry("job_finished"),
            _entry("process_failed", "error"),
        ]
    )
    assert {e.event for e in table.latest(9)} == {"memory_stage", "job_finished", "process_failed"}
    assert [e.event for e in waiting.take()] == [
        "memory_stage",
        "settings_changed",
        "job_finished",
    ]


def test_an_event_is_stored_in_both_places_or_in_none(waiting: WaitingEvents) -> None:
    class Refusing(WaitingEvents):
        def add(self, _entries: Sequence[StoredEvent]) -> None:
            raise DatabaseError("database_failed", detail="database is locked")

    table = EventTable()
    with pytest.raises(DatabaseError):
        EventStore(table, Refusing(lambda: None, OFFERED)).add([_entry("job_finished")])
    assert table.latest(9) == []
    assert waiting.take() == []


def test_logging_never_waits_while_the_database_is_locked_or_away(
    waiting: WaitingEvents, database: Database, capsys: pytest.CaptureFixture[str]
) -> None:
    """LOG-09: the log call only queues; what the database refused is stored once it answers."""

    class Away:
        def __init__(self) -> None:
            self.away = True
            self.store = EventStore(EventTable(), waiting)

        def add(self, entries: Sequence[StoredEvent]) -> None:
            if self.away:
                raise DatabaseError("database_failed", detail="unable to open database file")
            self.store.add(entries)

    sink = Away()
    handler = EventTableHandler(sink, (*KEPT_EVENTS, Event.JOB_FINISHED))
    logger = logging.getLogger("app.test.waiting_events")
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    try:
        logger.info(Event.JOB_FINISHED, extra={"job": 1})  # away
        sink.away = False
        with written(database) as connection:  # a write transaction of this very thread
            connection.execute("INSERT INTO shipped VALUES ('x', 'y', 'z')")
            logger.info(Event.JOB_FINISHED, extra={"job": 2})
    finally:
        logger.removeHandler(handler)
        handler.close()
    assert [e.fields["job"] for e in waiting.take()] == [1, 2]
    assert capsys.readouterr().err.count("event=event_table_failed") <= 1
