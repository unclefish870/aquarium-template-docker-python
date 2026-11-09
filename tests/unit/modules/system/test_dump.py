"""`dump` against a fake dumper (system module, building block `program-db`)."""

from pathlib import Path

import pytest

from app.kernel.errors import BlockedError
from app.kernel.events import Event
from app.modules.system import DumpData, DumpedTable, DumpReport
from conftest import logged

TABLES = (DumpedTable("core", "job", 3, Path("/config/dumps/x/core/job.csv")),)


class FakeDumper:
    """Records what it was asked to write."""

    def __init__(self, *, development: bool) -> None:
        self.development = development
        self.written: list[bool] = []

    def plan(self, *, reference: bool) -> DumpReport:  # noqa: ARG002 - the port's signature
        return DumpReport(Path("/config/dumps/x"), TABLES, written=False)

    def write(self, *, reference: bool) -> DumpReport:
        self.written.append(reference)
        return DumpReport(Path("/config/dumps/x"), TABLES, written=True)


def test_a_dump_is_written_and_logged(events: pytest.LogCaptureFixture) -> None:
    dumper = FakeDumper(development=False)
    report = DumpData(dumper)()
    assert report.written
    assert dumper.written == [False]
    assert logged(events, Event.DUMP_WRITTEN) == {
        "folder": "/config/dumps/x",
        "tables": 1,
        "rows": 3,
    }


def test_a_dry_run_writes_nothing() -> None:
    dumper = FakeDumper(development=True)
    assert not DumpData(dumper)(dry_run=True).written
    assert dumper.written == []


def test_the_reference_data_is_written_back_only_in_development() -> None:
    with pytest.raises(BlockedError) as raised:
        DumpData(FakeDumper(development=False))(reference=True)
    assert raised.value.message_key == "dump_reference_development_only"
    dumper = FakeDumper(development=True)
    DumpData(dumper)(reference=True)
    assert dumper.written == [True]
