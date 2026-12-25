"""The tool directory with the system profile (DAT-07): its record, its file and the job check."""

import json
import logging
from dataclasses import replace
from pathlib import Path

import pytest

from app.kernel.errors import AppError, ToolNotFoundError
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.kernel.program import ProgramInfo
from app.modules.system import (
    RecordToolDirectory,
    RequireTools,
    SystemProfile,
    ToolDirectory,
    ToolEntry,
    ToolState,
    ToolUnusableError,
)
from app.modules.system.adapters.document_tool_directory import GROUP, TABLE, DocumentToolDirectory
from app.modules.system.adapters.measured_tool_directory import MeasuredToolDirectory
from app.modules.system.domain.tool_directory import require
from app.platform.config_files import ConfigFiles
from app.platform.document_record import Changeset, Put
from app.platform.document_writer import DocumentFiles
from app.platform.documents import Documents, DocumentsError, group_file
from app.platform.tools import ToolFacts
from fakes.system import FakeDirectoryProbe, InMemoryToolDirectory

SYSTEM = SystemProfile("aarch64", 4, None, 2_000_000_000, "3.14.8", "6.0", "2.5", "")
DIGEST = "ab" * 32
OK = ToolEntry("exiftool", Path("/opt/tools/exiftool/exiftool"), ToolState.OK, "13.25", DIGEST)
MISSING = ToolEntry("ffmpeg", Path("/usr/bin/ffmpeg"), ToolState.MISSING)
FAILED = ToolEntry("magick", Path("/usr/bin/magick"), ToolState.FAILED, None, DIGEST)
UNFIT = ToolEntry("jq", Path("/usr/bin/jq"), ToolState.UNFIT, "1.5", DIGEST)
DIRECTORY = ToolDirectory(SYSTEM, (OK, MISSING, FAILED, UNFIT))


def test_a_tool_that_is_there_and_fits_passes() -> None:
    require(DIRECTORY, ["exiftool"])
    require(DIRECTORY, [])
    require(None, [])
    assert DIRECTORY.tool("exiftool") is OK
    assert DIRECTORY.tool("sox") is None


@pytest.mark.parametrize(
    ("tool", "error", "key", "params"),
    [
        ("ffmpeg", ToolNotFoundError, "tool_not_found", {"tool": "/usr/bin/ffmpeg"}),
        ("magick", ToolUnusableError, "tool_unusable", {"tool": "magick"}),
        ("jq", ToolUnusableError, "tool_unfit", {"tool": "jq", "version": "1.5"}),
        ("sox", ToolUnusableError, "tool_not_recorded", {"tool": "sox"}),
    ],
)
def test_a_tool_that_cannot_be_used_stops_the_job_with_its_reason(
    tool: str, error: type[AppError], key: str, params: dict[str, object]
) -> None:
    with pytest.raises(error) as raised:
        require(DIRECTORY, ["exiftool", tool])
    assert (raised.value.message_key, raised.value.params) == (key, params)
    assert raised.value.exit_code is ExitCode.TOOL


def test_without_a_record_no_tool_is_there() -> None:
    with pytest.raises(ToolUnusableError) as raised:
        require(None, ["exiftool"])
    assert raised.value.message_key == "tool_not_recorded"


def test_the_start_records_what_it_found(events: pytest.LogCaptureFixture) -> None:
    store = InMemoryToolDirectory()
    found = RecordToolDirectory(FakeDirectoryProbe(DIRECTORY), store)()
    assert found == store.recorded() == DIRECTORY
    recorded = next(r for r in events.records if r.msg is Event.TOOLS_RECORDED)
    assert (recorded.levelno, vars(recorded)["tools"]) == (logging.INFO, 4)
    unusable = [
        (r.levelno, vars(r)["tool"], vars(r)["path"], vars(r)["state"])
        for r in events.records
        if r.msg is Event.TOOL_UNUSABLE
    ]
    assert unusable == [
        (logging.WARNING, "ffmpeg", "/usr/bin/ffmpeg", "missing"),
        (logging.WARNING, "magick", "/usr/bin/magick", "failed"),
        (logging.WARNING, "jq", "/usr/bin/jq", "unfit"),
    ]


def test_a_start_that_finds_the_same_writes_and_logs_nothing(
    events: pytest.LogCaptureFixture,
) -> None:
    store, probe = InMemoryToolDirectory(), FakeDirectoryProbe(DIRECTORY)
    record = RecordToolDirectory(probe, store)
    record()
    events.clear()
    assert record() == DIRECTORY
    assert (store.writes, events.records) == (1, [])
    probe.found = replace(DIRECTORY, system=replace(SYSTEM, cores=2))
    record()
    assert store.writes == 2
    recorded = store.recorded()
    assert recorded is not None
    assert recorded.system.cores == 2


def test_a_record_that_cannot_be_read_is_replaced() -> None:
    class Unreadable(InMemoryToolDirectory):
        def recorded(self) -> ToolDirectory | None:
            if self.writes == 0:
                raise DocumentsError("documents_damaged", file="system.json")
            return super().recorded()

    store = Unreadable()
    RecordToolDirectory(FakeDirectoryProbe(DIRECTORY), store)()
    assert store.recorded() == DIRECTORY


def test_the_check_before_a_job_reads_the_record_each_time() -> None:
    store = InMemoryToolDirectory()
    check = RequireTools(store, ["exiftool"])
    with pytest.raises(ToolUnusableError):
        check()
    store.record(DIRECTORY)
    check()
    store.record(ToolDirectory(SYSTEM, (replace(OK, state=ToolState.MISSING),)))
    with pytest.raises(ToolNotFoundError):
        check()


def _store(tmp_path: Path) -> tuple[DocumentToolDirectory, Path, DocumentFiles]:
    """The store as a process on its own has it: it writes itself, under the file's lock."""
    Documents.forget_all()
    files = DocumentFiles(tmp_path / "documents", ConfigFiles(tmp_path), tmp_path / "locks")
    path = group_file(tmp_path / "documents", GROUP)
    return DocumentToolDirectory(tmp_path / "documents", files.write_one), path, files


def test_the_record_is_one_document_beside_the_program_s_other_documents(tmp_path: Path) -> None:
    store, path, files = _store(tmp_path)
    files.write_one(GROUP, Changeset([Put("notes", 1, {"text": "kept"})]))
    store.record(DIRECTORY)
    store.record(ToolDirectory(SYSTEM, (OK,)))
    stored = json.loads(path.read_text(encoding="utf-8"))
    assert stored["notes"] == {"1": {"text": "kept"}}
    assert list(stored[TABLE]) == ["1"]
    assert stored[TABLE]["1"]["tools"] == [
        {
            "name": "exiftool",
            "path": "/opt/tools/exiftool/exiftool",
            "state": "ok",
            "version": "13.25",
            "sha256": DIGEST,
            "capabilities": [],
        }
    ]
    assert stored[TABLE]["1"]["system"]["memory_limit"] == 2_000_000_000


@pytest.mark.parametrize(
    "change",
    [
        lambda record: record.pop("system"),
        lambda record: record["system"].pop("granian"),
        lambda record: record["system"].update(cores=True),
        lambda record: record["system"].update(cores="4"),
        lambda record: record.update(tools={}),
        lambda record: record["tools"][0].update(state="broken"),
        lambda record: record["tools"][0].update(capabilities="png"),
        lambda record: record["tools"][0].update(version=13),
        lambda record: record["tools"].append("exiftool"),
    ],
)
def test_a_record_of_another_form_counts_as_none(tmp_path: Path, change: object) -> None:
    store, path, _ = _store(tmp_path)
    store.record(DIRECTORY)
    stored = json.loads(path.read_text(encoding="utf-8"))
    assert callable(change)
    change(stored[TABLE]["1"])
    replaced = path.with_name("replaced")
    replaced.write_text(json.dumps(stored), encoding="utf-8")
    replaced.replace(path)  # a new version, as every write makes one
    assert store.recorded() is None
    store.record(DIRECTORY)  # the next start replaces it
    assert store.recorded() == DIRECTORY


def test_a_damaged_file_is_an_error_of_the_documents(tmp_path: Path) -> None:
    store, path, _ = _store(tmp_path)
    path.parent.mkdir()
    path.write_text("{", encoding="utf-8")
    with pytest.raises(DocumentsError):
        store.recorded()
    with pytest.raises(DocumentsError):
        store.record(DIRECTORY)


class FixedTool:
    """A wrapper whose tool is the image's shell; it answers what the test says."""

    def __init__(self, name: str, path: Path = Path("/bin/sh"), version: str = "1.0") -> None:
        self.name = name
        self.path = path
        self._version = version

    def facts(self) -> ToolFacts:
        return ToolFacts(self._version, ("b", "a"))


PROGRAM = ProgramInfo("myprog", "1.2.3", "3.14.8", "aarch64")
TARGETS = Path(__file__).resolve().parents[4] / "config" / "build" / "targets.toml"
MEMORY = 4_000_000_000


def _measured(wrappers: list[FixedTool], memory: int | None = MEMORY) -> MeasuredToolDirectory:
    return MeasuredToolDirectory(
        wrappers,
        None,
        PROGRAM,
        TARGETS,
        cores=lambda: (3, "250000 100000"),
        memory=lambda: memory,
        version={"django": "6.0", "granian": "2.5"}.__getitem__,
    )


def test_the_system_profile_names_the_limits_the_versions_and_the_base_image() -> None:
    system = _measured([]).measure().system
    assert system == SystemProfile(
        "aarch64", 3, "250000 100000", 4_000_000_000, "3.14.8", "6.0", "2.5", system.base_image
    )
    assert system.base_image.startswith("debian:13-slim@sha256:")
    without = _measured([], memory=None).measure().system
    assert without.memory_limit is None


def test_the_tools_are_listed_by_name_as_the_wrappers_describe_them() -> None:
    wrappers = [FixedTool("zip"), FixedTool("awk", Path("/nonexistent/awk"))]
    probe = _measured(wrappers)
    wrappers.append(FixedTool("sed", version="4.9"))  # wired after the probe was built
    tools = probe.measure().tools
    assert [(tool.name, tool.state, tool.version) for tool in tools] == [
        ("awk", ToolState.MISSING, None),
        ("sed", ToolState.OK, "4.9"),
        ("zip", ToolState.OK, "1.0"),
    ]
    assert tools[1].capabilities == ("a", "b")
    assert tools[1].sha256 == tools[2].sha256
    assert tools[1].sha256 is not None
    assert len(tools[1].sha256) == 64


def test_two_wrappers_for_one_tool_are_a_wiring_error() -> None:
    with pytest.raises(ValueError, match="two wrappers"):
        _measured([FixedTool("zip"), FixedTool("zip")]).measure()
