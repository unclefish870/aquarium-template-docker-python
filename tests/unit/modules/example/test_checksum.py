"""The example task `checksum`: the sha256sum format, the tool adapter and the task (example)."""

import hashlib
import subprocess
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.kernel.errors import AdapterError, ToolNotFoundError
from app.kernel.files import LocalFile
from app.modules.example import ChecksumFiles, ExampleSettings, Exclusion, FileEntry
from app.modules.example.adapters.sha256sum import (
    SHA256SUM,
    Sha256sumTool,
    parse_digest,
    parse_version,
)
from app.modules.example.domain.checksum import checksum_line, is_sidecar, sidecar_of
from app.platform.tools import ToolRunner, measure
from fakes.exclusions import InMemoryExclusionStore
from fakes.files import InMemoryFileStore

MOMENT = datetime(2026, 10, 22, tzinfo=UTC)
DATA = Path("/data")
names = st.text(st.characters(codec="utf-8", exclude_characters="/\x00"), min_size=1, max_size=20)


@given(names)
def test_a_checksum_line_is_what_sha256sum_writes(name: str) -> None:
    """The tool is the oracle. uutils 0.10.0 cannot `--check` its own escaped lines, GNU can."""
    with tempfile.TemporaryDirectory() as folder:
        try:
            (Path(folder) / name).write_bytes(b"content")
        except OSError:  # a name the file system refuses, for example "."
            return
        written = subprocess.run(  # noqa: S603 - the image's tool, a list without shell
            ["/usr/bin/sha256sum", "--", f"./{name}"],  # a bare `-` would be stdin
            cwd=folder,
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        assert checksum_line(hashlib.sha256(b"content").hexdigest(), f"./{name}") == written
        if not written.startswith("\\"):
            (Path(folder) / "check.sha256").write_text(written, encoding="utf-8")
            checked = subprocess.run(
                ["/usr/bin/sha256sum", "--check", "--status", "check.sha256"],
                cwd=folder,
                check=False,
            )
            assert checked.returncode == 0, repr(name)


def test_a_name_with_a_backslash_or_line_break_is_escaped() -> None:
    assert checksum_line("ab", "a\\b\nc") == "\\ab  a\\\\b\\nc\n"
    assert checksum_line("ab", "plain.txt") == "ab  plain.txt\n"


def test_sidecars_are_named_after_their_file() -> None:
    assert sidecar_of(Path("/data/a.jpg")) == Path("/data/a.jpg.sha256")
    assert is_sidecar(Path("/data/a.jpg.sha256"))
    assert not is_sidecar(Path("/data/a.jpg"))


DIGEST = "a" * 64


@given(st.sampled_from(["  ", " *"]), names.filter(lambda n: "\n" not in n), st.booleans())
def test_the_digest_is_read_from_any_sha256sum_line(sep: str, name: str, escaped: bool) -> None:
    line = ("\\" if escaped else "") + DIGEST + sep + name + "\n"
    assert parse_digest(line) == DIGEST


@pytest.mark.parametrize(
    "output", ["", "abc  file\n", "A" * 64 + "  f\n", "g" * 64 + "  f\n", "a" * 64 + "-f\n"]
)
def test_unexpected_output_is_an_adapter_error(output: str) -> None:
    with pytest.raises(AdapterError) as raised:
        parse_digest(output)
    assert raised.value.message_key == "tool_output_invalid"


@pytest.mark.texts
def test_the_real_tool_computes_the_checksum(tmp_path: Path) -> None:
    file = LocalFile(tmp_path / "-")  # what sha256sum would read as stdin, also after --
    file.write_bytes(b"abc")
    tool = Sha256sumTool(ToolRunner(10))
    assert tool.digest(file) == hashlib.sha256(b"abc").hexdigest()
    with pytest.raises(ToolNotFoundError):
        Sha256sumTool(ToolRunner(10), Path("/nonexistent/sha256sum")).digest(file)


@pytest.mark.parametrize(
    ("output", "version"),
    [
        (
            "sha256sum (GNU coreutils) 9.7\nCopyright (C) 2025 Free Software Foundation, Inc.\n",
            "9.7",
        ),
        ("sha256sum (uutils coreutils) 0.10.0\n", "0.10.0"),
        ("sha256sum 9.1", "9.1"),
    ],
)
def test_the_version_is_the_last_word_of_the_first_line(output: str, version: str) -> None:
    assert parse_version(output) == version


@pytest.mark.parametrize(
    "output", ["", "\n9.7", "sha256sum", "md5sum (GNU coreutils) 9.7", "sha256sum (GNU coreutils)"]
)
def test_another_answer_to_the_version_is_an_adapter_error(output: str) -> None:
    with pytest.raises(AdapterError) as raised:
        parse_version(output)
    assert raised.value.message_key == "tool_output_invalid"


@given(st.text(max_size=80))
def test_any_answer_gives_a_version_or_an_adapter_error(output: str) -> None:
    try:
        version = parse_version(output)
    except AdapterError:
        return
    assert version[:1].isdigit()
    assert " " not in version


@pytest.mark.texts
def test_the_real_tool_describes_itself_for_the_tool_directory() -> None:
    """DAT-07: the wrapper names its tool, its path and the version the tool tells."""
    tool = Sha256sumTool(ToolRunner(10))
    assert (tool.name, tool.path) == ("sha256sum", SHA256SUM)
    assert tool.facts().version[:1].isdigit()
    found = measure(tool)
    assert (found.state, found.version) == ("ok", tool.facts().version)
    assert found.sha256 == hashlib.sha256(SHA256SUM.read_bytes()).hexdigest()
    assert measure(Sha256sumTool(ToolRunner(10), Path("/nonexistent/sha256sum"))).state == "missing"


@dataclass(frozen=True)
class Context:
    job: int | None
    arguments: Mapping[str, object] = field(default_factory=lambda: {"folder": "/data"})
    dry_run: bool = False


class FakeChecksummer:
    def digest(self, path: LocalFile) -> str:
        return hashlib.sha256(str(path).encode()).hexdigest()


class FakeGuard:
    def __init__(self) -> None:
        self.kept: list[tuple[Path, int]] = []
        self.recorded: list[tuple[Path, int]] = []

    def before_change(self, path: Path, *, job: int) -> None:
        self.kept.append((path, job))

    def after_change(self, path: Path, *, job: int) -> None:
        self.recorded.append((path, job))


EVERY_FILE = ExampleSettings(skip_hidden=False, extensions=())


def _task(
    *patterns: str,
    more: tuple[str, ...] = (),
    settings: ExampleSettings = EVERY_FILE,
) -> tuple[ChecksumFiles, InMemoryFileStore, FakeGuard]:
    folders = {DATA, *(parent for name in more for parent in (DATA / name).parents)} - {Path("/")}
    store = InMemoryFileStore(
        [DATA],
        [
            *(FileEntry(folder, 0, MOMENT, folder=True) for folder in folders),
            FileEntry(DATA / "b.jpg", 1, MOMENT, folder=False),
            FileEntry(DATA / "a.jpg", 1, MOMENT, folder=False),
            FileEntry(DATA / "a.jpg.sha256", 1, MOMENT, folder=False),
            *(FileEntry(DATA / name, 1, MOMENT, folder=False) for name in more),
        ],
    )
    guard = FakeGuard()
    exclusions = InMemoryExclusionStore()
    for number, pattern in enumerate(patterns):
        exclusions.add(Exclusion(f"e{number}", pattern, None, MOMENT))
    task = ChecksumFiles(store, FakeChecksummer(), guard, exclusions, lambda: settings)
    return task, store, guard


def test_the_items_are_the_files_without_checksum_files() -> None:
    task, _, _ = _task()
    assert list(task.items({"folder": "/data"})) == ["/data/a.jpg", "/data/b.jpg"]


def test_the_exclusions_leave_files_out_by_name_or_path_below_the_folder() -> None:
    more = ("raw/c.jpg", "raw/deep/d.jpg", "photos/raw/e.jpg", "photos/b.jpg")
    task, _, _ = _task("b.*", "raw/**", more=more)
    assert list(task.items({"folder": "/data/"})) == ["/data/a.jpg", "/data/photos/raw/e.jpg"]
    # Below another folder, the path patterns start there.
    assert list(task.items({"folder": "/data/photos/../photos"})) == []


def test_the_settings_leave_out_hidden_files_and_other_extensions() -> None:
    more = (".hidden.jpg", ".cache/f.jpg", "notes.TXT", "g.png")
    hidden = ExampleSettings(skip_hidden=True, extensions=())
    task, _, _ = _task(more=more, settings=hidden)
    assert list(task.items({"folder": "/data"})) == [
        "/data/a.jpg",
        "/data/b.jpg",
        "/data/g.png",
        "/data/notes.TXT",
    ]
    some = ExampleSettings(skip_hidden=False, extensions=("txt", "PNG"))  # ignoring case
    task, _, _ = _task(more=more, settings=some)
    assert list(task.items({"folder": "/data"})) == ["/data/g.png", "/data/notes.TXT"]


def test_a_missing_checksum_file_is_written_without_a_kept_original() -> None:
    task, store, guard = _task()
    assert task.process("/data/b.jpg", Context(job=1)) == "done"
    digest = FakeChecksummer().digest(LocalFile(DATA / "b.jpg"))
    assert store.texts[DATA / "b.jpg.sha256"] == f"{digest}  b.jpg\n"
    assert guard.kept == guard.recorded == [(DATA / "b.jpg.sha256", 1)]


def test_an_up_to_date_checksum_file_is_skipped() -> None:
    task, _, guard = _task()
    task.process("/data/b.jpg", Context(job=1))
    assert task.process("/data/b.jpg", Context(job=2)) == "skipped"
    assert guard.kept == [(DATA / "b.jpg.sha256", 1)]


def test_a_dry_run_changes_nothing() -> None:
    task, store, guard = _task()
    assert task.process("/data/b.jpg", Context(job=None, dry_run=True)) == "done"
    assert (store.texts, guard.kept) == ({}, [])
